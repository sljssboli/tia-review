# -*- coding: utf-8 -*-
# 本地 Web 工作台的 Excel 模板下载、导出、导入端点。

import base64
import json
import sys
import threading
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.web import _derive_project_info, _import_workbook, create_server


ROOT = Path(__file__).resolve().parents[1]


def _example():
    return json.loads(
        (ROOT / "standards" / "project_info.example.json").read_text(encoding="utf-8"))


def _request(url, *, method="GET", body=None, headers=None):
    request = Request(url, data=body, headers=headers or {}, method=method)
    try:
        with urlopen(request, timeout=5) as response:
            return response.status, response.headers, response.read()
    except HTTPError as exc:
        return exc.code, exc.headers, exc.read()


def test_template_export_and_import_roundtrip():
    server = create_server(0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        status, headers, template = _request(origin + "/api/project-info/template")
        assert status == 200 and template.startswith(b"PK")
        assert headers.get_content_type() == (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

        payload = json.dumps({"project_info": _example()}).encode("utf-8")
        status, _headers, exported = _request(
            origin + "/api/project-info/export",
            method="POST",
            body=payload,
            headers={"Content-Type": "application/json", "Origin": origin},
        )
        assert status == 200 and exported.startswith(b"PK")

        status, _headers, response = _request(
            origin + "/api/project-info/import",
            method="POST",
            body=json.dumps({
                "filename": "project-info.xlsx",
                "content_base64": base64.b64encode(exported).decode("ascii"),
            }).encode("utf-8"),
            headers={"Content-Type": "application/json", "Origin": origin},
        )
        assert status == 200
        data = json.loads(response.decode("utf-8"))
        assert {device["id"] for device in data["project_info"]["devices"]} == {
            "RF010_R01", "VU01", "LS01", "VP01", "CY01"}
        assert data["notes"] == []
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


def test_import_rejects_invalid_base64_and_non_xlsx():
    for payload in (
        {"content_base64": "!!!not-base64!!!"},
        {"content_base64": base64.b64encode(b"not a zip").decode("ascii")},
        {"content_base64": ""},
    ):
        try:
            _import_workbook(payload)
        except ValueError as exc:
            message = str(exc)
            assert "base64" in message or "xlsx" in message or "请上传" in message
        else:
            raise AssertionError(f"invalid import must fail: {payload}")


def test_derive_rejects_export_without_blocks(tmp_path):
    try:
        _derive_project_info({"export_dir": str(tmp_path)})
    except ValueError as exc:
        assert "没有解析到代码块" in str(exc)
    else:
        raise AssertionError("empty export must not produce a derived project")


if __name__ == "__main__":
    import tempfile

    for name, value in sorted(globals().items()):
        if name == "test_derive_rejects_export_without_blocks":
            with tempfile.TemporaryDirectory() as directory:
                value(Path(directory))
        elif name.startswith("test_") and callable(value):
            value()
    print("WEB WORKBOOK OK")
