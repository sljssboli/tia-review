"""导出目录 → Project（IR）。这是唯一装配点，CLI 与报告都只吃它的产物。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator, Optional

from . import xmlio
from .errors import ProjectFatal
from .ir import Block, Project
from .parse import blocks as blocks_mod
from .parse import dbview
from .parse import tags as tags_mod

SKIP_LANG_DB = {"DB", "F_DB"}


def _engineering(root) -> str:
    for e in root:
        if xmlio.loc(e.tag) == "Engineering":
            return xmlio.attr(e, "version", "") or ""
    return ""


def load_project(export_root: str | Path) -> tuple[Project, dict]:
    """返回 (Project, stats)。stats 是 parse-report 的原始素材，不静默的证据都在里面。"""
    base = Path(export_root)
    if not base.exists():
        raise ProjectFatal(f"导出目录不存在: {base}")

    proj = Project(tia_version="", namespaces={})
    stats: dict = {
        "xml_files": 0,
        "xml_parse_failed": [],
        "counts": {},
        "statements_total": 0,
        "statements_by_lang": {},
        "networks_total": 0,
        "networks_by_lang": {},
        "networks_without_statements": [],
        "unsupported_parts": {},
        "graph": {"blocks": 0, "steps": 0, "transitions": 0,
                  "transitions_with_condition": 0, "branches": 0, "edges": 0,
                  "blocks_failed_validation": []},
        "zero_statement_blocks": [],
        "dbs": {"total": 0, "with_retain": 0, "by_tag": {}},
        "tags": {"total": 0, "tables": 0},
    }

    roots = []
    for f in xmlio.walk_xml(base):
        stats["xml_files"] += 1
        try:
            roots.append(xmlio.load(f))
        except Exception as exc:
            stats["xml_parse_failed"].append({"file": str(f), "error": f"{type(exc).__name__}: {exc}"})

    det = xmlio.detect(roots)
    proj.tia_version = det.get("tia_version") or ""
    proj.namespaces = dict(sorted((det.get("namespaces") or {}).items()))
    for u in det.get("unknown") or []:
        proj.warnings.append(f"UNKNOWN_NS:{u}")

    # 块
    for ref in blocks_mod.iter_code_blocks(base):
        blk = blocks_mod.parse_block(ref)
        if blk is None:
            stats["xml_parse_failed"].append({"file": str(ref.path), "error": "parse_block returned None"})
            continue
        proj.blocks[f"{blk.group_path}/{blk.name}"] = blk
        lang = blk.language or "?"
        stats["counts"][lang] = stats["counts"].get(lang, 0) + 1
        total = 0
        for n in blk.networks:
            stats["networks_total"] += 1
            stats["networks_by_lang"][n.language] = stats["networks_by_lang"].get(n.language, 0) + 1
            exe = [x for x in n.statements if not x.startswith("//")]
            total += len(exe)
            if not exe and n.language not in ("EMPTY",):
                reason = ",".join(sorted(n.unsupported_parts)) or n.language
                stats["networks_without_statements"].append(
                    {"block": blk.name, "net": n.index, "reason": reason})
            for k, v in n.unsupported_parts.items():
                stats["unsupported_parts"][k] = stats["unsupported_parts"].get(k, 0) + v
        stats["statements_total"] += total
        for n in blk.networks:
            lang_key = n.language
            stats["statements_by_lang"][lang_key] = (
                stats["statements_by_lang"].get(lang_key, 0)
                + len([x for x in n.statements if not x.startswith("//")]))
        if total == 0:
            kinds = sorted({n.language for n in blk.networks})
            stats["zero_statement_blocks"].append({"block": blk.name, "nets": len(blk.networks), "kinds": kinds})
        g = blk.graph
        if g is not None:
            stats["graph"]["blocks"] += 1
            stats["graph"]["steps"] += len(g.steps)
            stats["graph"]["transitions"] += len(g.transitions)
            stats["graph"]["transitions_with_condition"] += sum(1 for t in g.transitions if t.condition)
            stats["graph"]["branches"] += len(g.branches)
            stats["graph"]["edges"] += len(g.edges)
            bad = [w for w in blk.warnings if w.startswith("W-GRAPH:W0")]
            if bad:
                stats["graph"]["blocks_failed_validation"].append(
                    {"block": blk.name, "issues": bad[:6]})

    # DB
    for db in dbview.iter_dbs(base):
        stats["dbs"]["total"] += 1
        stats["dbs"]["by_tag"][db.tag] = stats["dbs"]["by_tag"].get(db.tag, 0) + 1
        if any(m.retained for m in db.members):
            stats["dbs"]["with_retain"] += 1

    # 变量表
    proj.tags = tags_mod.parse_tags(base)
    stats["tags"]["total"] = len(proj.tags)
    stats["tags"]["tables"] = len({(t.get("group"), t.get("table")) for t in proj.tags})

    # 排序保证确定性
    for key in ("networks_without_statements", "zero_statement_blocks"):
        stats[key].sort(key=lambda d: (d.get("block", ""), d.get("net", 0)))
    stats["unsupported_parts"] = dict(sorted(stats["unsupported_parts"].items(), key=lambda kv: (-kv[1], kv[0])))
    return proj, stats


def sorted_blocks(project: Project) -> list[Block]:
    return [project.blocks[k] for k in sorted(project.blocks)]


def write_model(project: Project, stats: dict, out_dir: str | Path) -> None:
    """写 model/project.json + blocks.jsonl + parse-report.json（§6 契约）。"""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    (out / "project.json").write_text(json.dumps({
        "tia_version": project.tia_version,
        "namespaces": dict(sorted(project.namespaces.items())),
        "blocks": len(project.blocks),
        "warnings": sorted(project.warnings),
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    with open(out / "blocks.jsonl", "w", encoding="utf-8", newline="\n") as fh:
        for blk in sorted_blocks(project):
            fh.write(json.dumps(_block_dict(blk), ensure_ascii=False) + "\n")

    (out / "parse-report.json").write_text(
        json.dumps(build_report(project, stats), ensure_ascii=False, indent=2), encoding="utf-8")


def _block_dict(blk: Block) -> dict:
    from dataclasses import asdict

    d = asdict(blk)
    d.pop("graph", None)  # graph 体积大，单独统计进 parse-report
    return d


def build_report(project: Project, stats: dict) -> dict:
    return {
        "tia_version": project.tia_version,
        "namespaces": dict(sorted(project.namespaces.items())),
        "counts": dict(sorted(stats["counts"].items())),
        "blocks_total": len(project.blocks),
        "statements_total": stats["statements_total"],
        "statements_by_lang": dict(sorted(stats["statements_by_lang"].items())),
        "networks_total": stats["networks_total"],
        "networks_by_lang": dict(sorted(stats["networks_by_lang"].items())),
        "networks_without_statements": stats["networks_without_statements"],
        "zero_statement_blocks": stats["zero_statement_blocks"],
        "unsupported_parts": stats["unsupported_parts"],
        "graph": stats["graph"],
        "dbs": stats["dbs"],
        "tags": stats["tags"],
        "xml_files": stats["xml_files"],
        "unknown_namespaces": sorted(project.warnings),
        "parse_failures": stats["xml_parse_failed"],
    }
