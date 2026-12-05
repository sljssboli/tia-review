"""Loopback-only local web UI for the offline tia-review workflow."""

from __future__ import annotations

import argparse
import base64
import json
import os
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import frameworks, profile, projectinfo, projectinfo_derive, projectinfo_tables, xlsx
from .rules import categories, registry


def _app_root() -> Path:
    """相对路径与子进程工作目录：源码模式用仓库根，打包后用 exe 所在目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


ROOT = _app_root()
WEB_ROOT = Path(__file__).with_name("web_ui")
MAX_BODY_SIZE = 8 * 1024 * 1024
MAX_IMPORT_BYTES = 5 * 1024 * 1024
ACCEPTED_CHECK_CODES = {0, 1, 4}
WORKBOOK_NAME = "project-info.xlsx"


def _framework_data() -> list[dict]:
    rules = registry.discover()
    result = []
    for framework_id in frameworks.ids():
        framework_rules = [rule for rule in rules if rule.framework == framework_id]
        category_data = []
        for definition in categories.definitions(framework_id):
            name = definition["name"]
            category_rules = [rule for rule in framework_rules if rule.category == name]
            category_data.append({
                "name": name,
                "alias": definition.get("alias", ""),
                "description": definition.get("description", ""),
                "count": len(category_rules),
            })
        result.append({
            "id": framework_id,
            "label": frameworks.get(framework_id)["label"],
            "rule_count": len(framework_rules),
            "enabled_count": sum(rule.status == "enabled" for rule in framework_rules),
            "categories": category_data,
            "profiles": profile.list_profiles(framework_id),
        })
    return result


def _rule_data(framework_id: str, category: str = "") -> list[dict]:
    frameworks.get(framework_id)
    rules = registry.filter_rules(
        registry.discover(), framework=framework_id, status="enabled")
    if category:
        canonical = categories.resolve(category, framework_id)
        if canonical is None:
            raise ValueError(f"标准 {framework_id} 中没有分类：{category}")
        rules = [rule for rule in rules if rule.category == canonical]
    return [
        {
            "id": rule.id,
            "title": rule.title,
            "category": rule.category,
            "level": rule.level,
            "checkpoints": rule.checkpoints,
            "status": rule.status,
            "basis": rule.basis,
            "requires": list(rule.requires),
        }
        for rule in rules
    ]


def _input_path(value: object, field: str, *, must_exist: bool) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"请填写{field}")
    path = Path(value.strip()).expanduser()
    if not path.is_absolute():
        path = ROOT / path
    path = path.resolve()
    if must_exist and not path.is_dir():
        raise ValueError(f"{field}目录不存在：{path}")
    if path.exists() and not path.is_dir():
        raise ValueError(f"{field}不是目录：{path}")
    return str(path)


def _input_file(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"请填写{field}文件路径")
    path = Path(value.strip()).expanduser()
    if not path.is_absolute():
        path = ROOT / path
    path = path.resolve()
    if not path.is_file():
        raise ValueError(f"{field}文件不存在：{path}")
    return str(path)


def _project_info_path(value: object) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("请指定项目信息 JSON 的保存路径")
    path = Path(value.strip()).expanduser()
    if not path.is_absolute():
        path = ROOT / path
    path = path.resolve()
    if path.suffix.lower() != ".json":
        raise ValueError("项目信息文件必须使用 .json 扩展名")
    if path.exists() and not path.is_file():
        raise ValueError(f"项目信息路径不是文件：{path}")
    return path


def _load_export(root: Path) -> tuple[list, list, list[dict]]:
    from .parse import blocks as blocks_mod
    from .parse import dbview, tags as tags_mod

    blocks = []
    for ref in blocks_mod.iter_code_blocks(root):
        block = blocks_mod.parse_block(ref)
        if block is not None:
            blocks.append(block)
    dbs = list(dbview.iter_dbs(root))
    tags = tags_mod.parse_tags(root)
    return blocks, dbs, tags


def _project_info_findings(info: dict, export_dir: object) -> list[dict[str, str]]:
    root = Path(_input_path(export_dir, "导出", must_exist=True))
    blocks, dbs, tags = _load_export(root)
    findings = projectinfo.reconcile(info, blocks, dbs, tags)
    findings.extend(projectinfo.reconcile_manifest(
        info, projectinfo.load_export_manifest(root)))
    return findings


def _prepare_project_info(value: object) -> dict:
    if not isinstance(value, dict):
        raise ValueError("project_info 必须是 JSON 对象")
    info = projectinfo.normalize(dict(value))
    info["confirmed_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    info["draft"] = False
    errors = projectinfo.validate(info)
    if errors:
        raise ValueError("项目信息未通过校验：\n- " + "\n- ".join(errors))
    return info


def _require_project_confirmation(payload: dict) -> None:
    if payload.get("project_confirmed") is not True:
        raise ValueError("请勾选确认，确认项目信息完整且与工程实际一致")


def _validate_project_info(payload: dict) -> tuple[int, dict]:
    _require_project_confirmation(payload)
    info = _prepare_project_info(payload.get("project_info"))
    findings = _project_info_findings(info, payload.get("export_dir"))
    errors = [item for item in findings if item["level"] == "error"]
    return (400 if errors else 200), {
        "valid": not errors,
        "project_info": info,
        "findings": findings,
        "errors": [item["message"] for item in errors],
    }


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _save_project_info(payload: dict) -> tuple[int, dict]:
    _require_project_confirmation(payload)
    info = _prepare_project_info(payload.get("project_info"))
    path = _project_info_path(payload.get("path"))
    root = Path(_input_path(payload.get("export_dir"), "导出", must_exist=True))
    if path == root or path.is_relative_to(root):
        raise ValueError("项目信息不能写入 SimaticML 导出目录")
    if path.exists():
        previous = projectinfo.load(path)
        if previous["plc"]["number"] != info["plc"]["number"]:
            raise ValueError("目标文件属于另一套 PLC，拒绝覆盖")
        info["revision"] = previous["revision"] + 1
    info["confirmed_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
    errors = projectinfo.validate(info)
    if errors:
        raise ValueError("项目信息未通过校验：\n- " + "\n- ".join(errors))
    findings = _project_info_findings(info, str(root))
    errors = [item for item in findings if item["level"] == "error"]
    if errors:
        return 400, {
            "saved": False,
            "errors": [item["message"] for item in errors],
            "findings": findings,
        }
    history = path.parent / (path.stem + ".history") / f"revision-{info['revision']:04d}.json"
    _write_json(history, info)
    _write_json(path, info)
    return 200, {
        "saved": True,
        "path": str(path),
        "history_path": str(history),
        "revision": info["revision"],
        "findings": findings,
    }


def _load_project_info(payload: dict) -> tuple[int, dict]:
    path = _input_file(payload.get("path"), "项目信息")
    info = projectinfo.load(path)
    return 200, {"path": str(path), "project_info": info}


def _workbook_from_payload(payload: dict) -> bytes:
    value = payload.get("project_info")
    if not isinstance(value, dict):
        raise ValueError("project_info 必须是 JSON 对象")
    base = projectinfo.empty_info()
    base.update(value)
    return projectinfo_tables.workbook_bytes(projectinfo.normalize(base))


def _template_workbook() -> bytes:
    return projectinfo_tables.workbook_bytes(projectinfo.empty_info())


def _import_workbook(payload: dict) -> tuple[int, dict]:
    raw = payload.get("content_base64")
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError("请上传 .xlsx 表格文件")
    try:
        data = base64.b64decode("".join(raw.split()), validate=True)
    except (ValueError, TypeError) as exc:
        raise ValueError("表格文件内容不是有效的 base64") from exc
    if len(data) > MAX_IMPORT_BYTES:
        raise ValueError("表格文件过大，请只导入项目信息模板")
    if not data.startswith(b"PK"):
        raise ValueError("请上传由本工具导出的 .xlsx 表格")
    try:
        tables = xlsx.read_workbook(data)
    except (ValueError, KeyError) as exc:
        raise ValueError(f"表格读取失败：{exc}") from exc
    if not any(name.strip() in tables for name in (
            projectinfo_tables.DEVICE_SHEET, projectinfo_tables.PROJECT_SHEET)):
        raise ValueError("表格中缺少“工程信息”或“设备”工作表")
    info, notes = projectinfo_tables.info_from_tables(tables)
    return 200, {"project_info": info, "notes": notes}


def _derive_project_info(payload: dict) -> tuple[int, dict]:
    root = Path(_input_path(payload.get("export_dir"), "导出", must_exist=True))
    blocks, dbs, tags = _load_export(root)
    if not blocks:
        raise ValueError("导出目录中没有解析到代码块，无法反向生成项目信息")
    info, notes, gaps = projectinfo_derive.derive(
        blocks, dbs, tags, projectinfo.load_export_manifest(root))
    return 200, {"project_info": info, "notes": notes, "gaps": gaps}


def _cli_command(arguments: list[str]) -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--cli", *arguments]
    return [sys.executable, "-m", "tia_review", *arguments]


def _run_cli(arguments: list[str]) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    if not getattr(sys, "frozen", False):
        source_path = str(ROOT / "src")
        existing = env.get("PYTHONPATH")
        env["PYTHONPATH"] = source_path + (os.pathsep + existing if existing else "")
    return subprocess.run(
        _cli_command(arguments),
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def _command_text(result: subprocess.CompletedProcess) -> str:
    return "\n".join(part for part in (result.stdout.strip(), result.stderr.strip()) if part)


def _report_result(
    result: subprocess.CompletedProcess,
    report_path: Path,
    report_label: str,
    *,
    accepted_codes: set[int],
) -> tuple[int, dict]:
    if result.returncode not in accepted_codes:
        return 422, {
            "completed": False,
            "exit_code": result.returncode,
            "output": _command_text(result),
            "error": f"{report_label}失败，CLI 退出码 {result.returncode}",
        }
    if not report_path.is_file():
        return 500, {
            "completed": False,
            "exit_code": result.returncode,
            "output": _command_text(result),
            "error": f"命令结束但没有生成报告：{report_path}",
        }
    return 200, {
        "completed": True,
        "exit_code": result.returncode,
        "output": _command_text(result),
        "report_path": str(report_path),
        "report": report_path.read_text(encoding="utf-8"),
    }


def _run_parse_report(payload: dict) -> tuple[int, dict]:
    export_dir = _input_path(payload.get("export_dir"), "导出", must_exist=True)
    model_dir = _input_path(payload.get("model_dir"), "模型输出", must_exist=False)
    report_dir = _input_path(payload.get("coverage_dir"), "覆盖率报告输出", must_exist=False)

    parsed = _run_cli(["parse", "--in", export_dir, "--out", model_dir])
    if parsed.returncode not in (0, 1):
        return 422, {
            "completed": False,
            "exit_code": parsed.returncode,
            "output": _command_text(parsed),
            "error": f"解析失败，CLI 退出码 {parsed.returncode}",
        }
    reported = _run_cli(["report", "--model", model_dir, "--out", report_dir])
    status, result = _report_result(
        reported, Path(report_dir) / "coverage.md", "覆盖率报告", accepted_codes={0})
    result["parse_exit_code"] = parsed.returncode
    result["output"] = "\n".join(
        part for part in (_command_text(parsed), _command_text(reported)) if part)
    return status, result


def _run_check(payload: dict) -> tuple[int, dict]:
    if payload.get("standard_confirmed") is not True:
        raise ValueError("请先确认本次工程采用所选标准，再运行静态检查")
    framework_id = payload.get("standard")
    if not isinstance(framework_id, str):
        raise ValueError("standard 参数必须是标准 ID 字符串")
    framework = frameworks.get(framework_id)
    export_dir = _input_path(payload.get("export_dir"), "导出", must_exist=True)
    report_dir = _input_path(payload.get("check_dir"), "检查报告输出", must_exist=False)
    arguments = [
        "check",
        "--standard", framework_id,
        "--in", export_dir,
        "--out", report_dir,
    ]
    if framework_id == "sicar":
        project_info_path = _input_file(payload.get("project_info"), "已确认的项目信息")
        arguments.extend(["--project-info", project_info_path])
    requested_profile = payload.get("profile", "auto")
    if not isinstance(requested_profile, str):
        raise ValueError("profile 参数必须是字符串")
    valid_profiles = {"auto", "none"}
    valid_profiles.update(item["id"] for item in profile.list_profiles(framework_id))
    if requested_profile not in valid_profiles:
        raise ValueError(f"{framework['label']} 不支持 profile：{requested_profile}")
    arguments.extend(["--profile", requested_profile])

    category = payload.get("category", "")
    if not isinstance(category, str):
        raise ValueError("category 参数必须是字符串")
    if category:
        canonical = categories.resolve(category, framework_id)
        if canonical is None:
            raise ValueError(f"标准 {framework_id} 中没有分类：{category}")
        arguments.extend(["--category", canonical])

    result = _run_cli(arguments)
    return _report_result(
        result,
        Path(report_dir) / "check-report.md",
        "静态检查",
        accepted_codes=ACCEPTED_CHECK_CODES,
    )


def _dispatch_post(path: str, payload: dict) -> tuple[int, dict]:
    if path == "/api/parse-report":
        return _run_parse_report(payload)
    if path == "/api/check":
        return _run_check(payload)
    if path == "/api/project-info/validate":
        return _validate_project_info(payload)
    if path == "/api/project-info/save":
        return _save_project_info(payload)
    if path == "/api/project-info/load":
        return _load_project_info(payload)
    if path == "/api/project-info/import":
        return _import_workbook(payload)
    if path == "/api/project-info/derive":
        return _derive_project_info(payload)
    return 404, {"error": "未找到该 API"}


class RequestHandler(BaseHTTPRequestHandler):
    server_version = "tia-review-local"

    def log_message(self, format: str, *args) -> None:
        print(f"[tia-review-ui] {self.address_string()} {format % args}")

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "connect-src 'self'; img-src 'self' data:; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'",
        )
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _send_download(self, body: bytes, content_type: str, filename: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Disposition",
            f'attachment; filename="{filename}"; '
            f"filename*=UTF-8''{filename}")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/":
            self._send_file("index.html", "text/html; charset=utf-8")
            return
        if parsed.path in ("/app.css", "/app.js"):
            filename = parsed.path.lstrip("/")
            content_type = "text/css; charset=utf-8" if filename.endswith(".css") \
                else "text/javascript; charset=utf-8"
            self._send_file(filename, content_type)
            return
        if parsed.path == "/api/project-info/template":
            try:
                body = _template_workbook()
            except Exception as exc:  # 模板生成失败也要返回可读错误
                self._send_json(500, {"error": f"生成模板失败：{exc}"})
                return
            self._send_download(body, xlsx.XLSX_MIME, WORKBOOK_NAME)
            return
        if parsed.path == "/api/frameworks":
            self._send_json(200, {"frameworks": _framework_data()})
            return
        if parsed.path == "/api/rules":
            query = parse_qs(parsed.query)
            framework_id = (query.get("standard") or [""])[0]
            category = (query.get("category") or [""])[0]
            try:
                payload = {"rules": _rule_data(framework_id, category)}
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            self._send_json(200, payload)
            return
        self._send_json(404, {"error": "未找到页面"})

    def _same_origin(self) -> bool:
        port = self.server.server_address[1]
        expected_host = f"127.0.0.1:{port}"
        return (
            self.headers.get("Host") == expected_host
            and self.headers.get("Origin") == f"http://{expected_host}"
        )

    def do_POST(self) -> None:
        if not self._same_origin():
            self._send_json(403, {"error": "只接受本地同源请求"})
            return
        content_type = self.headers.get_content_type()
        if content_type != "application/json":
            self._send_json(415, {"error": "请求必须使用 application/json"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._send_json(400, {"error": "Content-Length 无效"})
            return
        if length < 0 or length > MAX_BODY_SIZE:
            self._send_json(413, {"error": "请求内容过大"})
            return
        try:
            payload = json.loads(self.rfile.read(length))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._send_json(400, {"error": "JSON 格式无效"})
            return
        if not isinstance(payload, dict):
            self._send_json(400, {"error": "请求内容必须是 JSON 对象"})
            return
        request_path = urlparse(self.path).path
        if request_path == "/api/project-info/export":
            try:
                body = _workbook_from_payload(payload)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
                return
            except OSError as exc:
                self._send_json(500, {"error": f"生成本地表格失败：{exc}"})
                return
            self._send_download(body, xlsx.XLSX_MIME, WORKBOOK_NAME)
            return
        try:
            status, result = _dispatch_post(request_path, payload)
        except ValueError as exc:
            status, result = 400, {"error": str(exc)}
        except OSError as exc:
            status, result = 500, {"error": f"本地操作失败：{exc}"}
        except Exception as exc:  # 本地工具优先返回错误，不中断连接
            status, result = 500, {
                "error": f"本地操作异常（{type(exc).__name__}）：{exc}"}
        self._send_json(status, result)

    def _send_file(self, name: str, content_type: str) -> None:
        path = WEB_ROOT / name
        try:
            body = path.read_bytes()
        except OSError:
            self._send_json(404, {"error": "前端静态文件缺失"})
            return
        self._send(200, body, content_type)


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True


def create_server(port: int = 8765) -> LocalServer:
    if not 0 <= port <= 65535:
        raise ValueError("端口必须在 0 到 65535 之间")
    return LocalServer(("127.0.0.1", port), RequestHandler)


def _open_browser(url: str) -> None:
    time.sleep(0.5)
    try:
        webbrowser.open(url)
    except Exception:  # 打不开浏览器不影响本地服务
        pass


def _start_server(port: int) -> LocalServer:
    try:
        return create_server(port)
    except OSError:
        if port == 0:
            raise
        return create_server(0)  # 默认端口被占用时改用系统分配的端口


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="启动本机 tia-review 前端")
    parser.add_argument("--port", type=int, default=8765, help="本地端口（默认 8765，占用时自动改用空闲端口）")
    parser.add_argument("--no-browser", action="store_true", help="不自动打开浏览器")
    args = parser.parse_args(argv)
    try:
        server = _start_server(args.port)
    except OSError as exc:
        parser.error(f"无法监听本地端口：{exc}")
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"tia-review UI: {url}")
    print("仅监听本机；按 Ctrl+C 停止。")
    if not args.no_browser:
        threading.Thread(target=_open_browser, args=(url,), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止 tia-review UI")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
