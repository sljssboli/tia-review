"""Loopback-only local web UI for the offline tia-review workflow."""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import secrets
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
PROJECT_SUFFIXES = {".ap16", ".ap17", ".ap19"}
MAX_EXPORT_JOBS = 8
EXPORT_LOG_LINES = 400


def _find_export_script() -> Path:
    candidates = [ROOT / "tools" / "export_all.ps1"]
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        candidates.append(Path(bundle) / "tools" / "export_all.ps1")
    candidates.append(Path(__file__).resolve().parents[2] / "tools" / "export_all.ps1")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return candidates[-1]


EXPORT_SCRIPT = _find_export_script()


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


def _rule_data(
    framework_id: str,
    category: str = "",
    *,
    status: str = "",
    author: str = "",
    only: str = "",
    exclude_category: str = "",
) -> list[dict]:
    frameworks.get(framework_id)
    include = set()
    if category:
        canonical = categories.resolve(category, framework_id)
        if canonical is None:
            raise ValueError(f"标准 {framework_id} 中没有分类：{category}")
        include.add(canonical)
    exclude = set()
    if exclude_category:
        canonical = categories.resolve(exclude_category, framework_id)
        if canonical is None:
            raise ValueError(f"标准 {framework_id} 中没有分类：{exclude_category}")
        exclude.add(canonical)
    rules = []
    for rule in registry.discover():
        if rule.framework != framework_id:
            continue
        if include and rule.category not in include:
            continue
        if exclude and rule.category in exclude:
            continue
        if only and rule.id != only:
            continue
        if author and rule.author != author:
            continue
        if status and status != "all" and rule.status != status:
            continue
        if not status and rule.status != "enabled":
            continue
        rules.append(rule)
    return [
        {
            "id": rule.id,
            "title": rule.title,
            "category": rule.category,
            "level": rule.level,
            "checkpoints": rule.checkpoints,
            "status": rule.status,
            "author": rule.author,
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


def _output_file(value: object, field: str, default_name: str) -> Path:
    raw = value if isinstance(value, str) and value.strip() else default_name
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = ROOT / path
    path = path.resolve()
    if path.exists() and not path.is_file():
        raise ValueError(f"{field}不是文件：{path}")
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


def _powershell_path() -> Path:
    base = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    base = base / ("Sysnative" if sys.maxsize <= 2 ** 32 else "System32")
    return base / "WindowsPowerShell" / "v1.0" / "powershell.exe"


def _tia_environments() -> dict:
    versions = []
    automation = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Siemens" / "Automation"
    if automation.is_dir():
        for portal in sorted(automation.glob("Portal V*"), reverse=True):
            match = re.fullmatch(r"Portal V(\d+)", portal.name)
            if not match:
                continue
            number = match.group(1)
            dll = portal / "PublicAPI" / f"V{number}" / "Siemens.Engineering.dll"
            versions.append({
                "id": f"V{number}",
                "label": f"TIA Portal V{number}",
                "dll": str(dll),
                "exists": dll.is_file(),
            })
    powershell = _powershell_path()
    return {
        "powershell": str(powershell),
        "powershell_exists": powershell.is_file(),
        "export_script": str(EXPORT_SCRIPT),
        "export_script_exists": EXPORT_SCRIPT.is_file(),
        "python_bits": 64 if sys.maxsize > 2 ** 32 else 32,
        "frozen": bool(getattr(sys, "frozen", False)),
        "versions": versions,
    }


def _input_project_file(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("请填写博途工程文件或工程目录")
    path = Path(value.strip()).expanduser()
    if not path.is_absolute():
        path = ROOT / path
    path = path.resolve()
    if path.is_file():
        if path.suffix.lower() not in PROJECT_SUFFIXES:
            raise ValueError("博途工程文件必须是 .ap16/.ap17/.ap19")
        return str(path)
    if not path.is_dir():
        raise ValueError(f"博途工程路径不存在：{path}")
    candidates: list[Path] = []
    for entry in sorted(path.iterdir()):
        if entry.is_file() and entry.suffix.lower() in PROJECT_SUFFIXES:
            candidates.append(entry)
    if not candidates:
        for child in sorted(path.iterdir()):
            if not child.is_dir():
                continue
            for entry in sorted(child.iterdir()):
                if entry.is_file() and entry.suffix.lower() in PROJECT_SUFFIXES:
                    candidates.append(entry)
    if not candidates:
        raise ValueError(f"目录下未找到 .ap16/.ap17/.ap19 工程文件：{path}")
    if len(candidates) == 1:
        return str(candidates[0])
    matched = [item for item in candidates if item.stem.lower() == path.name.lower()]
    if len(matched) == 1:
        return str(matched[0])
    listing = "、".join(item.name for item in candidates[:6])
    raise ValueError(f"目录下找到多个工程文件，请直接填写其中一个：{listing}")


def _resolve_project_payload(payload: dict) -> tuple[int, dict]:
    resolved = _input_project_file(payload.get("path"))
    match = re.search(r"\.ap(\d+)$", resolved, re.I)
    version = f"V{match.group(1)}" if match else ""
    return 200, {
        "project_path": resolved,
        "name": Path(resolved).stem,
        "version": version,
    }


def _resolve_openness_dll(payload: dict) -> str:
    explicit = payload.get("dll")
    if isinstance(explicit, str) and explicit.strip():
        dll = Path(_input_file(explicit, "Openness 程序集"))
        if dll.name.lower() != "siemens.engineering.dll":
            raise ValueError("Openness 程序集必须是 Siemens.Engineering.dll")
        return str(dll)
    version = payload.get("version")
    if not isinstance(version, str) or not version.strip():
        raise ValueError("请选择 Openness 版本或填写 Siemens.Engineering.dll 路径")
    for item in _tia_environments()["versions"]:
        if item["id"].lower() == version.strip().lower():
            if not item["exists"]:
                raise ValueError(f"{item['label']} 的 Openness 程序集不存在：{item['dll']}")
            return item["dll"]
    raise ValueError(f"未检测到 {version} 的 Openness 程序集")


def _export_out_dir(value: object, project: str) -> str:
    out = Path(_input_path(value, "导出输出", must_exist=False))
    project_dir = Path(project).parent
    if out == project_dir or project_dir in out.parents:
        raise ValueError("导出目录不能位于博途工程目录内，请选择工程目录之外的短路径")
    if len(str(out)) > 200:
        raise ValueError(r"导出目录过长，请使用较短路径（例如 C:\tx\run1）")
    return str(out)


def _validate_export_request(payload: dict) -> dict:
    if payload.get("readonly_confirmed") is not True:
        raise ValueError("请先确认仅执行只读导出，不修改博途工程")
    mode = payload.get("mode") or "headless"
    if mode not in ("headless", "attach"):
        raise ValueError("导出模式只能是 headless 或 attach")
    compile_enabled = payload.get("compile") is True
    if compile_enabled and payload.get("compile_authorized") is not True:
        raise ValueError("勾选编译时必须单独确认编译授权")
    if compile_enabled and mode != "headless":
        raise ValueError("编译只支持无界面直开工程模式")

    project = ""
    project_name_like = ""
    if mode == "headless":
        project = _input_project_file(payload.get("project_path"))
    else:
        project_name_like = payload.get("project_name_like") or ""
        if not isinstance(project_name_like, str):
            raise ValueError("project_name_like 必须是字符串")

    dll = _resolve_openness_dll(payload)
    if mode == "headless":
        out_dir = _export_out_dir(payload.get("out_dir"), project)
    else:
        out_dir = str(Path(_input_path(payload.get("out_dir"), "导出输出", must_exist=False)))
        if len(out_dir) > 200:
            raise ValueError(r"导出目录过长，请使用较短路径（例如 C:\tx\run1）")

    plc = payload.get("plc") or ""
    if not isinstance(plc, str):
        raise ValueError("plc 参数必须是字符串")
    if not EXPORT_SCRIPT.is_file():
        raise ValueError(f"找不到导出脚本：{EXPORT_SCRIPT}")
    powershell = _powershell_path()
    if not powershell.is_file():
        raise ValueError(f"找不到 PowerShell 5.1 x64：{powershell}")
    return {
        "mode": mode,
        "project_path": project,
        "project_name_like": project_name_like.strip(),
        "out_dir": out_dir,
        "dll": dll,
        "plc": plc.strip(),
        "with_db_snapshot": payload.get("with_db_snapshot") is True,
        "with_aml": payload.get("with_aml") is True,
        "compile": compile_enabled,
        "powershell": str(powershell),
    }


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _export_command(
    project: str,
    out_dir: str,
    dll: str,
    powershell: str,
    options: dict | None = None,
) -> list[str]:
    options = options or {}
    parts = [f"& {_ps_quote(str(EXPORT_SCRIPT))}", "-Out", _ps_quote(out_dir),
             "-Dll", _ps_quote(dll)]
    if project:
        parts.extend(["-Project", _ps_quote(project)])
    project_name_like = options.get("project_name_like") or ""
    if project_name_like:
        parts.extend(["-ProjectNameLike", _ps_quote(project_name_like)])
    plc = options.get("plc") or ""
    if plc:
        parts.extend(["-Plc", _ps_quote(plc)])
    if options.get("with_db_snapshot"):
        parts.append("-WithDbSnapshot")
    if options.get("with_aml"):
        parts.append("-WithAml")
    if options.get("compile"):
        parts.append("-Compile")
    script = "[Console]::OutputEncoding=[System.Text.Encoding]::UTF8; " + " ".join(parts)
    return [powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script]


_EXPORT_JOBS: dict[str, dict] = {}
_EXPORT_LOCK = threading.Lock()


def _prune_export_jobs() -> None:
    while len(_EXPORT_JOBS) > MAX_EXPORT_JOBS:
        finished = [job for job in _EXPORT_JOBS.values() if job["status"] != "running"]
        if not finished:
            return
        oldest = min(finished, key=lambda job: job["started_at"])
        _EXPORT_JOBS.pop(oldest["id"], None)


def _export_manifest(out_dir: Path) -> dict | None:
    path = out_dir / "manifest.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    return {
        "project": data.get("project"),
        "mode": data.get("mode"),
        "plcs": data.get("plcs") or [],
        "total": data.get("total"),
        "failed": data.get("failed"),
        "elapsed_seconds": data.get("elapsed_seconds"),
        "counts": data.get("counts") or [],
    }


def _export_progress(out_dir: Path) -> dict:
    path = out_dir / ".export-progress.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _run_export_job(job: dict) -> None:
    command = _export_command(
        job["project_path"], job["out_dir"], job["dll"], job["powershell"],
        options=job["options"])
    try:
        process = subprocess.Popen(
            command,
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
    except OSError as exc:
        with _EXPORT_LOCK:
            job["status"] = "failed"
            job["error"] = f"无法启动 PowerShell：{exc}"
            job["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        return
    for line in process.stdout:
        line = line.rstrip()
        if not line:
            continue
        with _EXPORT_LOCK:
            job["log"].append(line)
            del job["log"][:-EXPORT_LOG_LINES]
            if "Opened in" in line:
                job["progress"] = "工程已打开，正在导出"
            elif line.startswith("PLC: "):
                job["progress"] = f"正在导出 {line[5:]}"
            elif line.startswith("DONE"):
                job["progress"] = "收尾中"
    code = process.wait()
    manifest = _export_manifest(Path(job["out_dir"]))
    with _EXPORT_LOCK:
        job["exit_code"] = code
        job["finished_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
        job["manifest"] = manifest
        if code != 0:
            job["status"] = "failed"
            job["error"] = f"导出脚本退出码 {code}"
        elif manifest is None:
            job["status"] = "failed"
            job["error"] = "导出未生成 manifest.json，请查看日志"
        elif not manifest.get("total"):
            job["status"] = "failed"
            job["error"] = "导出未产生任何对象，请确认工程已在 TIA 中编译并保存"
        else:
            job["status"] = "completed"
            job["progress"] = "完成"


def _start_export(payload: dict) -> tuple[int, dict]:
    request = _validate_export_request(payload)
    with _EXPORT_LOCK:
        running = next(
            (job for job in _EXPORT_JOBS.values() if job["status"] == "running"), None)
        if running is not None:
            return 409, {"error": "已有导出任务正在运行，请等待其结束", "job_id": running["id"]}
        job_id = secrets.token_hex(8)
        job = {
            "id": job_id,
            "status": "running",
            "progress": "启动导出",
            "mode": request["mode"],
            "project_path": request["project_path"],
            "project_name_like": request["project_name_like"],
            "out_dir": request["out_dir"],
            "dll": request["dll"],
            "powershell": request["powershell"],
            "options": {
                "project_name_like": request["project_name_like"],
                "plc": request["plc"],
                "with_db_snapshot": request["with_db_snapshot"],
                "with_aml": request["with_aml"],
                "compile": request["compile"],
            },
            "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "finished_at": None,
            "exit_code": None,
            "error": "",
            "log": [],
            "manifest": None,
        }
        _EXPORT_JOBS[job_id] = job
        _prune_export_jobs()
    threading.Thread(target=_run_export_job, args=(job,), daemon=True).start()
    return 202, {
        "job_id": job_id,
        "project_path": request["project_path"],
        "out_dir": request["out_dir"],
        "status": "running",
    }


def _export_status(job_id: str) -> tuple[int, dict]:
    if not re.fullmatch(r"[0-9a-f]{16}", job_id or ""):
        raise ValueError("导出任务 ID 无效")
    with _EXPORT_LOCK:
        job = _EXPORT_JOBS.get(job_id)
        if job is None:
            return 404, {"error": "未找到导出任务"}
        progress = _export_progress(Path(job["out_dir"]))
        return 200, {
            "job_id": job["id"],
            "status": job["status"],
            "progress": job["progress"],
            "percent": progress.get("percent"),
            "done": progress.get("done"),
            "total": progress.get("total"),
            "phase": progress.get("phase"),
            "current": progress.get("current"),
            "elapsed_seconds": progress.get(
                "elapsed_seconds", job.get("elapsed_seconds")),
            "mode": job["mode"],
            "project_path": job["project_path"],
            "project_name_like": job["project_name_like"],
            "options": job["options"],
            "out_dir": job["out_dir"],
            "started_at": job["started_at"],
            "finished_at": job["finished_at"],
            "exit_code": job["exit_code"],
            "error": job["error"],
            "manifest": job["manifest"],
            "log": "\n".join(job["log"]),
        }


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
    env["PYTHONIOENCODING"] = "utf-8"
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


def _command_result(
    result: subprocess.CompletedProcess, label: str, *, accepted_codes: set[int],
) -> tuple[int, dict]:
    if result.returncode not in accepted_codes:
        return 422, {
            "completed": False,
            "exit_code": result.returncode,
            "output": _command_text(result),
            "error": f"{label}失败，CLI 退出码 {result.returncode}",
        }
    return 200, {
        "completed": True,
        "exit_code": result.returncode,
        "output": _command_text(result),
    }


def _run_version_check(payload: dict) -> tuple[int, dict]:
    export_dir = _input_path(payload.get("export_dir"), "导出", must_exist=True)
    result = _run_cli(["version-check", "--in", export_dir])
    return _command_result(result, "导出完整性自检", accepted_codes={0, 1})


def _find_default_golden() -> Path | None:
    candidates = [ROOT / "goldens" / "parse_baseline.json"]
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        candidates.append(Path(bundle) / "goldens" / "parse_baseline.json")
    candidates.append(Path(__file__).resolve().parents[2] / "goldens" / "parse_baseline.json")
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _run_verify(payload: dict) -> tuple[int, dict]:
    model_dir = _input_path(payload.get("model_dir"), "模型", must_exist=True)
    requested = payload.get("golden")
    normalized = str(requested or "").strip().replace("\\", "/").lower()
    if not normalized or normalized == "goldens/parse_baseline.json":
        default = _find_default_golden()
        golden = str(default) if default else _input_file(
            "goldens/parse_baseline.json", "解析基线")
    else:
        golden = _input_file(requested, "解析基线")
    result = _run_cli(["verify", "--model", model_dir, "--golden", golden])
    return _command_result(result, "基线校验", accepted_codes={0, 1})


def _rule_filter_arguments(payload: dict) -> list[str]:
    arguments = []
    for field, flag in (
        ("only", "--only"),
        ("status", "--status"),
        ("author", "--author"),
        ("category", "--category"),
        ("exclude_category", "--exclude-category"),
    ):
        value = payload.get(field)
        if isinstance(value, str) and value.strip():
            arguments.extend([flag, value.strip()])
    return arguments


def _run_rules_markdown(payload: dict) -> tuple[int, dict]:
    framework_id = payload.get("standard") or "sicar"
    if not isinstance(framework_id, str):
        raise ValueError("standard 参数必须是标准 ID 字符串")
    frameworks.get(framework_id)
    status_value = payload.get("status")
    if isinstance(status_value, str) and status_value.strip() not in (
            "", "enabled", "review", "draft"):
        raise ValueError(f"不支持的规则状态：{status_value}")
    out = _output_file(payload.get("out"), "规则清单输出", "rules.md")
    arguments = ["rules", "--standard", framework_id, "--md", "--out", str(out)]
    arguments.extend(_rule_filter_arguments(payload))
    result = _run_cli(arguments)
    status, body = _command_result(result, "规则清单生成", accepted_codes={0})
    if status == 200:
        body["path"] = str(out)
        try:
            body["markdown"] = out.read_text(encoding="utf-8")
        except OSError:
            body["markdown"] = ""
    return status, body


def _run_newrule(payload: dict) -> tuple[int, dict]:
    if payload.get("confirmed") is not True:
        raise ValueError("新建规则会在仓库生成文件，请先确认")
    rule_id = payload.get("id")
    if not isinstance(rule_id, str) or not rule_id.strip():
        raise ValueError("请填写规则 ID")
    title = payload.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ValueError("请填写规则标题")
    author = payload.get("author")
    if not isinstance(author, str) or not author.strip():
        raise ValueError("请填写作者")
    framework_id = payload.get("standard") or "sicar"
    if not isinstance(framework_id, str):
        raise ValueError("standard 参数必须是标准 ID 字符串")
    frameworks.get(framework_id)
    arguments = [
        "newrule", rule_id.strip(),
        "--standard", framework_id,
        "--title", title.strip(),
        "--author", author.strip(),
    ]
    category = payload.get("category")
    if isinstance(category, str) and category.strip():
        arguments.extend(["--category", category.strip()])
    checkpoints = payload.get("checkpoints")
    if isinstance(checkpoints, str):
        checkpoints = checkpoints.replace(",", " ").split()
    if isinstance(checkpoints, list):
        values = [str(item).strip() for item in checkpoints if str(item).strip()]
        if values:
            arguments.append("--checkpoint")
            arguments.extend(values)
    for field, flag in (("level", "--level"), ("basis", "--basis"),
                        ("status", "--status"), ("slug", "--slug")):
        value = payload.get(field)
        if isinstance(value, str) and value.strip():
            arguments.extend([flag, value.strip()])
    result = _run_cli(arguments)
    return _command_result(result, "规则脚手架生成", accepted_codes={0})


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
    report_arguments = ["report", "--model", model_dir, "--out", report_dir]
    golden = payload.get("golden")
    if isinstance(golden, str) and golden.strip():
        report_arguments.extend(["--golden", _input_file(golden, "覆盖率基线")])
    reported = _run_cli(report_arguments)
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

    exclude_category = payload.get("exclude_category", "")
    if not isinstance(exclude_category, str):
        raise ValueError("exclude_category 参数必须是字符串")
    if exclude_category:
        canonical = categories.resolve(exclude_category, framework_id)
        if canonical is None:
            raise ValueError(f"标准 {framework_id} 中没有分类：{exclude_category}")
        arguments.extend(["--exclude-category", canonical])

    only = payload.get("only", "")
    if not isinstance(only, str):
        raise ValueError("only 参数必须是字符串")
    if only.strip():
        arguments.extend(["--only", only.strip()])

    rule_status = payload.get("status", "")
    if not isinstance(rule_status, str):
        raise ValueError("status 参数必须是字符串")
    if rule_status:
        if rule_status not in ("draft", "review", "enabled"):
            raise ValueError(f"不支持的规则状态：{rule_status}")
        arguments.extend(["--status", rule_status])

    author = payload.get("author", "")
    if not isinstance(author, str):
        raise ValueError("author 参数必须是字符串")
    if author.strip():
        arguments.extend(["--author", author.strip()])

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
    if path == "/api/version-check":
        return _run_version_check(payload)
    if path == "/api/verify":
        return _run_verify(payload)
    if path == "/api/rules/markdown":
        return _run_rules_markdown(payload)
    if path == "/api/newrule":
        return _run_newrule(payload)
    if path == "/api/tia/export":
        return _start_export(payload)
    if path == "/api/tia/resolve-project":
        return _resolve_project_payload(payload)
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
        if parsed.path == "/api/tia/environments":
            self._send_json(200, _tia_environments())
            return
        if parsed.path == "/api/tia/export/status":
            query = parse_qs(parsed.query)
            job_id = (query.get("job_id") or [""])[0]
            try:
                status, payload = _export_status(job_id)
            except ValueError as exc:
                status, payload = 400, {"error": str(exc)}
            self._send_json(status, payload)
            return
        if parsed.path == "/api/rules":
            query = parse_qs(parsed.query)
            framework_id = (query.get("standard") or [""])[0]
            category = (query.get("category") or [""])[0]
            exclude_category = (query.get("exclude_category") or [""])[0]
            status = (query.get("status") or [""])[0]
            author = (query.get("author") or [""])[0]
            only = (query.get("only") or [""])[0]
            try:
                payload = {"rules": _rule_data(
                    framework_id,
                    category,
                    status=status,
                    author=author,
                    only=only,
                    exclude_category=exclude_category,
                )}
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
