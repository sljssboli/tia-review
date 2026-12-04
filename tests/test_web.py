# -*- coding: utf-8 -*-
# 本地 Web 工作台：框架隔离、确认门禁与 loopback HTTP 行为。

import json
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.web import (
    _framework_data,
    _rule_data,
    _run_check,
    _save_project_info,
    create_server,
    MAX_BODY_SIZE,
)


def test_framework_data_is_isolated():
    data = {item["id"]: item for item in _framework_data()}
    assert data["sicar"]["rule_count"] == 45
    assert data["eddi"]["rule_count"] == 0
    assert len(data["sicar"]["categories"]) == 16
    assert data["eddi"]["categories"] == []


def test_rule_api_data_does_not_fall_back_to_sicar():
    assert _rule_data("eddi") == []
    assert len(_rule_data("sicar")) == 45


def test_check_requires_explicit_confirmation_and_string_standard():
    try:
        _run_check({"standard": "sicar", "standard_confirmed": False})
    except ValueError as exc:
        assert "确认" in str(exc)
    else:
        raise AssertionError("check must require standard confirmation")

    try:
        _run_check({"standard": ["sicar"], "standard_confirmed": True})
    except ValueError as exc:
        assert "字符串" in str(exc)
    else:
        raise AssertionError("check must reject non-string standard IDs")


def test_sicar_project_info_is_validated_and_forwarded():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        export_dir = root / "export"
        export_dir.mkdir()
        payload = {
            "standard": "sicar",
            "standard_confirmed": True,
            "export_dir": str(export_dir),
            "check_dir": str(root / "report"),
            "profile": "none",
            "project_info": str(
                Path(__file__).resolve().parents[1]
                / "standards" / "project_info.example.json"),
        }
        with patch("tia_review.web._run_cli") as run_cli, patch(
            "tia_review.web._report_result", return_value=(200, {})
        ):
            _run_check(payload)
        arguments = run_cli.call_args.args[0]
        assert arguments[arguments.index("--project-info") + 1] == payload["project_info"]

        payload["standard"] = "eddi"
        payload.pop("project_info")
        with patch("tia_review.web._run_cli") as run_cli, patch(
            "tia_review.web._report_result", return_value=(200, {})
        ):
            _run_check(payload)
        assert "--project-info" not in run_cli.call_args.args[0]


def test_project_info_save_versions_and_refuses_export_directory():
    source = (
        Path(__file__).resolve().parents[1]
        / "standards" / "project_info.example.json"
    )
    info = json.loads(source.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as temp_dir:
        tmp_path = Path(temp_dir)
        export_dir = tmp_path / "export"
        export_dir.mkdir()
        payload = {
            "project_confirmed": True,
            "project_info": info,
            "export_dir": str(export_dir),
            "path": str(tmp_path / "project-info.json"),
        }
        with patch("tia_review.web._project_info_findings", return_value=[]):
            status, first = _save_project_info(payload)
            assert status == 200 and first["revision"] == 1
            status, second = _save_project_info(payload)
            assert status == 200 and second["revision"] == 2
        assert json.loads(
            Path(first["history_path"]).read_text(encoding="utf-8"))["revision"] == 1
        assert json.loads(
            Path(second["history_path"]).read_text(encoding="utf-8"))["revision"] == 2

        payload["path"] = str(export_dir / "project-info.json")
        try:
            _save_project_info(payload)
        except ValueError as exc:
            assert "不能写入 SimaticML 导出目录" in str(exc)
        else:
            raise AssertionError("project info must not be stored in the export directory")


def test_project_info_reconciliation_errors_block_save():
    info = json.loads(
        (Path(__file__).resolve().parents[1]
         / "standards" / "project_info.example.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as temp_dir:
        tmp_path = Path(temp_dir)
        export_dir = tmp_path / "export"
        export_dir.mkdir()
        payload = {
            "project_confirmed": True,
            "project_info": info,
            "export_dir": str(export_dir),
            "path": str(tmp_path / "project-info.json"),
        }
        findings = [{"level": "error", "target": "RF010", "message": "missing"}]
        with patch("tia_review.web._project_info_findings", return_value=findings):
            status, result = _save_project_info(payload)
        assert status == 400 and not result["saved"]
        assert not Path(payload["path"]).exists()


def _request(url, *, method="GET", body=None, headers=None):
    request = Request(url, data=body, headers=headers or {}, method=method)
    try:
        with urlopen(request, timeout=3) as response:
            return response.status, response.read()
    except HTTPError as exc:
        return exc.code, exc.read()


def test_loopback_server_assets_api_and_post_origin_guard():
    server = create_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        status, html = _request(origin + "/")
        assert status == 200 and b"tia-review" in html

        status, script = _request(origin + "/app.js")
        assert status == 200 and b"standardConfirmed" in script

        status, payload = _request(origin + "/api/frameworks")
        assert status == 200
        data = json.loads(payload.decode("utf-8"))
        assert next(item for item in data["frameworks"] if item["id"] == "eddi")["rule_count"] == 0

        post_body = json.dumps({"standard": "sicar"}).encode("utf-8")
        content_headers = {"Content-Type": "application/json"}
        status, _ = _request(
            origin + "/api/check",
            method="POST",
            body=post_body,
            headers={**content_headers, "Origin": "http://example.invalid"},
        )
        assert status == 403

        status, payload = _request(
            origin + "/api/check",
            method="POST",
            body=post_body,
            headers={**content_headers, "Origin": origin},
        )
        assert status == 400
        assert "确认" in json.loads(payload.decode("utf-8"))["error"]

        status, _ = _request(
            origin + "/api/check",
            method="POST",
            body=b"{}",
            headers={"Content-Type": "text/plain", "Origin": origin},
        )
        assert status == 415

        status, _ = _request(
            origin + "/api/check",
            method="POST",
            body=b"",
            headers={
                **content_headers,
                "Origin": origin,
                "Content-Length": str(MAX_BODY_SIZE + 1),
            },
        )
        assert status == 413
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


if __name__ == "__main__":
    for name, value in sorted(globals().items()):
        if name.startswith("test_") and callable(value):
            value()
