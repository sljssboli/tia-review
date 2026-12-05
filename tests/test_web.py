# -*- coding: utf-8 -*-
# 本地 Web 工作台：框架隔离、确认门禁与 loopback HTTP 行为。

import json
import os
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.web import (
    _export_command,
    _export_manifest,
    _framework_data,
    _rule_data,
    _run_check,
    _run_newrule,
    _run_rules_markdown,
    _run_verify,
    _run_version_check,
    _resolve_project_payload,
    _save_project_info,
    _tia_environments,
    _validate_export_request,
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

        status, payload = _request(origin + "/api/tia/environments")
        assert status == 200
        env = json.loads(payload.decode("utf-8"))
        assert env["export_script"].endswith("export_all.ps1")
        assert isinstance(env["versions"], list)

        status, payload = _request(origin + "/api/tia/export/status?job_id=not-a-job")
        assert status == 400
        assert "无效" in json.loads(payload.decode("utf-8"))["error"]
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_tia_environments_reports_local_capabilities():
    env = _tia_environments()
    assert env["python_bits"] in (32, 64)
    assert env["export_script"].endswith("export_all.ps1")
    assert isinstance(env["powershell_exists"], bool)
    assert isinstance(env["versions"], list)
    if os.name == "nt":
        assert "System32" in env["powershell"] or "Sysnative" in env["powershell"]


def test_export_request_requires_confirmation_and_safe_paths():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        project_dir = root / "project"
        project_dir.mkdir()
        project = project_dir / "demo.ap19"
        project.write_text("<Engineering/>", encoding="utf-8")
        dll = root / "Siemens.Engineering.dll"
        dll.write_text("stub", encoding="utf-8")
        out_dir = root / "export"
        script = root / "export_all.ps1"
        script.write_text("# stub", encoding="utf-8")
        powershell = root / "powershell.exe"
        powershell.write_text("stub", encoding="utf-8")
        base = {
            "readonly_confirmed": True,
            "project_path": str(project),
            "out_dir": str(out_dir),
            "dll": str(dll),
        }
        with patch("tia_review.web.EXPORT_SCRIPT", script), patch(
            "tia_review.web._powershell_path", return_value=powershell
        ):
            request = _validate_export_request(base)
            assert request["project_path"] == str(project.resolve())
            assert request["out_dir"] == str(out_dir.resolve())

            try:
                _validate_export_request({**base, "readonly_confirmed": False})
            except ValueError as exc:
                assert "只读" in str(exc)
            else:
                raise AssertionError("导出必须要求只读确认")

            bad_suffix = project_dir / "demo.ap20"
            bad_suffix.write_text("<Engineering/>", encoding="utf-8")
            try:
                _validate_export_request({**base, "project_path": str(bad_suffix)})
            except ValueError as exc:
                assert ".ap" in str(exc)
            else:
                raise AssertionError("必须拒绝非博途工程文件")

            try:
                _validate_export_request({**base, "out_dir": str(project_dir / "export")})
            except ValueError as exc:
                assert "工程目录" in str(exc)
            else:
                raise AssertionError("导出目录不得位于工程目录内")

            other_dll = root / "Other.dll"
            other_dll.write_text("stub", encoding="utf-8")
            try:
                _validate_export_request({**base, "dll": str(other_dll)})
            except ValueError as exc:
                assert "Siemens.Engineering.dll" in str(exc)
            else:
                raise AssertionError("必须校验 Openness 程序集文件名")

            missing_dll = root / "missing" / "Siemens.Engineering.dll"
            try:
                _validate_export_request({**base, "dll": str(missing_dll)})
            except ValueError as exc:
                assert "不存在" in str(exc)
            else:
                raise AssertionError("必须拒绝不存在的 Openness 程序集")


def test_export_command_quotes_paths():
    command = _export_command(
        r"D:\proj\a.ap19", r"C:\tx\run1", r"C:\TIA\Siemens.Engineering.dll", "powershell.exe")
    assert command[-2] == "-Command"
    assert r"'D:\proj\a.ap19'" in command[-1]
    assert r"'C:\tx\run1'" in command[-1]
    assert "export_all.ps1" in command[-1]


def test_export_manifest_is_summarized(tmp_path):
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    (out_dir / "manifest.json").write_text(json.dumps({
        "project": "Demo",
        "mode": "headless",
        "plcs": ["PLC1"],
        "total": 3,
        "failed": 1,
        "elapsed_seconds": 12.5,
        "counts": [{"kind": "FunctionBlock", "total": 3, "failed": 1}],
    }), encoding="utf-8")
    manifest = _export_manifest(out_dir)
    assert manifest["total"] == 3
    assert manifest["failed"] == 1
    assert manifest["plcs"] == ["PLC1"]
    assert manifest["elapsed_seconds"] == 12.5
    assert _export_manifest(tmp_path / "missing") is None


def test_rule_data_supports_status_author_and_only_filters():
    assert len(_rule_data("sicar")) == 45
    assert len(_rule_data("sicar", status="all")) == 45
    assert all(rule["status"] == "draft" for rule in _rule_data("sicar", status="draft"))
    only = _rule_data("sicar", only="R01")
    assert [rule["id"] for rule in only] == ["R01"]
    author = _rule_data("sicar")[0]["author"]
    assert all(rule["author"] == author for rule in _rule_data("sicar", author=author))
    assert _rule_data("sicar", exclude_category="安全程序")
    assert all(rule["category"] != "安全程序" for rule in _rule_data("sicar", exclude_category="安全程序"))


def test_check_forwards_rule_filters():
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
            "only": "R01",
            "status": "draft",
            "author": "张三",
            "exclude_category": "调试与屏蔽",
        }
        with patch("tia_review.web._run_cli") as run_cli, patch(
            "tia_review.web._report_result", return_value=(200, {})
        ):
            _run_check(payload)
        arguments = run_cli.call_args.args[0]
        assert arguments[arguments.index("--only") + 1] == "R01"
        assert arguments[arguments.index("--status") + 1] == "draft"
        assert arguments[arguments.index("--author") + 1] == "张三"
        assert "--exclude-category" in arguments


def test_verify_uses_bundled_default_golden(tmp_path):
    (tmp_path / "goldens").mkdir()
    (tmp_path / "goldens" / "parse_baseline.json").write_text("{}", encoding="utf-8")
    model_dir = tmp_path / "model"
    model_dir.mkdir()
    fake = SimpleNamespace(returncode=0, stdout="ok", stderr="")
    with patch("tia_review.web.ROOT", tmp_path), patch(
        "tia_review.web._run_cli", return_value=fake
    ) as run_cli:
        status, _ = _run_verify({
            "model_dir": str(model_dir), "golden": "goldens/parse_baseline.json"})
    assert status == 200
    arguments = run_cli.call_args.args[0]
    assert arguments[arguments.index("--golden") + 1] == str(
        (tmp_path / "goldens" / "parse_baseline.json").resolve())


def test_version_check_and_verify_wrap_cli_output():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        export_dir = root / "export"
        export_dir.mkdir()
        model_dir = root / "model"
        model_dir.mkdir()
        golden = root / "baseline.json"
        golden.write_text("{}", encoding="utf-8")
        fake = SimpleNamespace(returncode=1, stdout="warn", stderr="")
        with patch("tia_review.web._run_cli", return_value=fake) as run_cli:
            status, body = _run_version_check({"export_dir": str(export_dir)})
            assert status == 200 and body["exit_code"] == 1
            assert run_cli.call_args.args[0][0] == "version-check"
            status, body = _run_verify({
                "model_dir": str(model_dir), "golden": str(golden)})
            assert status == 200 and body["output"] == "warn"
            assert run_cli.call_args.args[0][0] == "verify"


def test_rules_markdown_writes_and_returns_content():
    with tempfile.TemporaryDirectory() as temp_dir:
        out = Path(temp_dir) / "rules.md"

        def fake_cli(arguments):
            Path(arguments[arguments.index("--out") + 1]).write_text(
                "# 规则清单\n", encoding="utf-8")
            return SimpleNamespace(returncode=0, stdout="已写入", stderr="")

        with patch("tia_review.web._run_cli", side_effect=fake_cli):
            status, body = _run_rules_markdown({
                "standard": "sicar", "out": str(out),
                "status": "enabled", "only": "R01", "author": "",
                "category": "", "exclude_category": "",
            })
        assert status == 200
        assert body["markdown"] == "# 规则清单\n"
        assert body["path"] == str(out.resolve())


def test_newrule_requires_confirmation_and_builds_arguments():
    try:
        _run_newrule({"confirmed": False})
    except ValueError as exc:
        assert "确认" in str(exc)
    else:
        raise AssertionError("newrule 必须要求写操作确认")

    with patch("tia_review.web._run_cli") as run_cli:
        run_cli.return_value = SimpleNamespace(returncode=0, stdout="ok", stderr="")
        status, _ = _run_newrule({
            "confirmed": True,
            "id": "R18",
            "standard": "sicar",
            "title": "示例规则",
            "author": "张三",
            "category": "命名与结构",
            "checkpoints": "18, 26",
            "level": "warn",
            "basis": "标准条款",
            "status": "draft",
            "slug": "demo",
        })
    assert status == 200
    arguments = run_cli.call_args.args[0]
    assert arguments[0] == "newrule"
    assert "--checkpoint" in arguments
    assert arguments[arguments.index("--checkpoint") + 1] == "18"
    assert arguments[arguments.index("--checkpoint") + 2] == "26"


def test_export_attach_and_advanced_switches():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        dll = root / "Siemens.Engineering.dll"
        dll.write_text("stub", encoding="utf-8")
        out_dir = root / "export"
        script = root / "export_all.ps1"
        script.write_text("# stub", encoding="utf-8")
        powershell = root / "powershell.exe"
        powershell.write_text("stub", encoding="utf-8")
        base = {
            "readonly_confirmed": True,
            "mode": "attach",
            "project_name_like": "*PLC19*",
            "out_dir": str(out_dir),
            "dll": str(dll),
        }
        with patch("tia_review.web.EXPORT_SCRIPT", script), patch(
            "tia_review.web._powershell_path", return_value=powershell
        ):
            request = _validate_export_request(base)
            assert request["project_path"] == ""
            assert request["project_name_like"] == "*PLC19*"

            try:
                _validate_export_request({
                    "readonly_confirmed": True,
                    "mode": "headless",
                    "project_path": str(root / "missing.ap19"),
                    "out_dir": str(out_dir),
                    "dll": str(dll),
                })
            except ValueError as exc:
                assert "不存在" in str(exc)
            else:
                raise AssertionError("必须拒绝不存在的工程文件")

            try:
                _validate_export_request({
                    "readonly_confirmed": True,
                    "mode": "attach",
                    "out_dir": str(out_dir),
                    "dll": str(dll),
                    "compile": True,
                    "compile_authorized": True,
                })
            except ValueError as exc:
                assert "编译" in str(exc)
            else:
                raise AssertionError("编译只能用于无界面工程模式")

        command = _export_command(
            "", str(out_dir), str(dll), str(powershell),
            options={
                "project_name_like": "*PLC19*",
                "plc": "*PLC28*",
                "with_db_snapshot": True,
                "with_aml": True,
                "compile": True,
            },
        )
        script_text = command[-1]
        for token in ("-ProjectNameLike", "-Plc", "-WithDbSnapshot", "-WithAml", "-Compile"):
            assert token in script_text
        assert "-Project " not in script_text


def test_resolve_project_accepts_directory(tmp_path):
    project_dir = tmp_path / "RF-PLC19"
    project_dir.mkdir()
    ap19 = project_dir / "RF-PLC19.ap19"
    ap19.write_text("<Engineering/>", encoding="utf-8")
    status, body = _resolve_project_payload({"path": str(project_dir)})
    assert status == 200
    assert body["project_path"] == str(ap19.resolve())
    assert body["version"] == "V19"

    nested_root = tmp_path / "nested"
    nested = nested_root / "inner"
    nested.mkdir(parents=True)
    ap17 = nested / "line.ap17"
    ap17.write_text("<Engineering/>", encoding="utf-8")
    status, body = _resolve_project_payload({"path": str(nested_root)})
    assert body["project_path"] == str(ap17.resolve())
    assert body["version"] == "V17"

    multi = tmp_path / "multi"
    multi.mkdir()
    (multi / "A.ap19").write_text("<Engineering/>", encoding="utf-8")
    (multi / "B.ap19").write_text("<Engineering/>", encoding="utf-8")
    try:
        _resolve_project_payload({"path": str(multi)})
    except ValueError as exc:
        assert "多个" in str(exc)
    else:
        raise AssertionError("多个工程文件时必须要求明确指定")


def test_export_accepts_project_directory_and_bundled_script_path():
    with tempfile.TemporaryDirectory() as temp_dir:
        root = Path(temp_dir)
        project_dir = root / "proj"
        project_dir.mkdir()
        ap19 = project_dir / "demo.ap19"
        ap19.write_text("<Engineering/>", encoding="utf-8")
        dll = root / "Siemens.Engineering.dll"
        dll.write_text("stub", encoding="utf-8")
        script = root / "export_all.ps1"
        script.write_text("# stub", encoding="utf-8")
        powershell = root / "powershell.exe"
        powershell.write_text("stub", encoding="utf-8")
        with patch("tia_review.web.EXPORT_SCRIPT", script), patch(
            "tia_review.web._powershell_path", return_value=powershell
        ):
            request = _validate_export_request({
                "readonly_confirmed": True,
                "mode": "headless",
                "project_path": str(project_dir),
                "out_dir": str(root / "export"),
                "dll": str(dll),
            })
        assert request["project_path"] == str(ap19.resolve())


if __name__ == "__main__":
    for name, value in sorted(globals().items()):
        if name.startswith("test_") and callable(value):
            value()
