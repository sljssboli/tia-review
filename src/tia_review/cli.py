"""CLI 入口（AGENTS.md §6）。

当前实现：`version-check`（任务 A1）。
其余子命令为占位，明确报"未实现"并给出对应任务号——**不允许静默返回成功**。
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

from . import __version__, xmlio
from .rules.base import Rule

EXIT_OK = 0
EXIT_WARN = 1
EXIT_ARGS = 2
EXIT_FATAL = 3
EXIT_ERROR = 4


def _fail(msg: str, code: int = EXIT_ARGS) -> int:
    print(f"错误: {msg}", file=sys.stderr)
    return code


def _ruleset_fingerprint(rules: Iterable[Rule], standard: dict) -> str:
    """指纹覆盖本次规则源码与生效参数，避免旧报告与新检查集混淆。"""
    digest = hashlib.sha256()
    for rule in sorted(rules, key=lambda item: item.id):
        source = inspect.getsourcefile(type(rule))
        if source is None:
            raise RuntimeError(f"无法定位规则源码：{rule.id}")
        digest.update(rule.id.encode("utf-8"))
        digest.update(b"\0")
        digest.update(Path(source).read_bytes())
        digest.update(b"\0")
    digest.update(json.dumps(
        standard, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8"))
    return digest.hexdigest()[:12]


# --------------------------------------------------------------------------
# version-check
# --------------------------------------------------------------------------
def cmd_version_check(args: argparse.Namespace) -> int:
    root = Path(args.inp)
    if not root.exists():
        return _fail(f"路径不存在: {root}", EXIT_FATAL)

    files = list(xmlio.walk_xml(root))
    if not files:
        return _fail(f"目录下没有 *.xml: {root}", EXIT_FATAL)

    roots, failures = [], []
    for p in files:
        try:
            roots.append(xmlio.load(p))
        except Exception as exc:  # 解析失败要计数，不静默
            failures.append({"file": str(p.relative_to(root)), "error": f"{type(exc).__name__}: {exc}"})

    info = xmlio.detect(roots)
    warnings = xmlio.check_namespaces(info["namespaces"])
    if not info["tia_version"]:
        warnings.append("MISSING_TIA_VERSION")
    if failures:
        warnings.append(f"PARSE_FAILURES:{len(failures)}")

    result = {
        "input": str(root),
        "xml_files": len(files),
        "tia_version": info["tia_version"],
        "namespaces": info["namespaces"],
        "namespace_versions": info["versions"],
        "unknown_namespaces": info["unknown"],
        "warnings": warnings,
        "parse_failures": failures,
    }

    if args.json:
        out = Path(args.json)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"→ {out}")

    if not args.quiet:
        print(f"输入      : {root}")
        print(f"XML 文件  : {len(files)}")
        print(f"TIA 版本  : {info['tia_version'] or '(未知)'}")
        print("命名空间  :")
        for fam in sorted(info["versions"]):
            vers = ", ".join(info["versions"][fam])
            known = xmlio.KNOWN_NS.get(fam)
            flag = "" if known and set(info["versions"][fam]) <= known else "   ← 未知版本"
            print(f"    {fam:<22} {vers}{flag}")
        if info["unknown"]:
            print("未知组合  : " + ", ".join(info["unknown"]))
        if failures:
            print(f"解析失败  : {len(failures)}")
            for f in failures[:5]:
                print(f"    {f['file']}: {f['error']}")
        print("结论      : " + ("通过（无警告）" if not warnings else f"有 {len(warnings)} 条警告"))

    return EXIT_OK if not warnings else EXIT_WARN


# --------------------------------------------------------------------------
# parse：导出目录 → model/{project.json, blocks.jsonl, parse-report.json}
# --------------------------------------------------------------------------
def cmd_parse(args: argparse.Namespace) -> int:
    from .project import load_project, write_model
    from .errors import TiaReviewError

    try:
        proj, stats = load_project(args.inp)
    except TiaReviewError as exc:
        return _fail(str(exc), EXIT_FATAL)
    write_model(proj, stats, args.out)
    if not args.quiet:
        print(f"TIA 版本 : {proj.tia_version}")
        print(f"代码块   : {len(proj.blocks)}")
        print(f"语句总数 : {stats['statements_total']}")
        print(f"0 语句块 : {len(stats['zero_statement_blocks'])}")
        print(f"产物     : {args.out}")
    warn = bool(proj.warnings) or bool(stats["networks_without_statements"])
    return EXIT_WARN if warn else EXIT_OK


def cmd_report(args: argparse.Namespace) -> int:
    from .report import parsereport
    from . import verify as verify_mod

    model = Path(args.model)
    if not (model / "parse-report.json").exists():
        return _fail(f"找不到 {model / 'parse-report.json'}", EXIT_ARGS)
    golden = Path(args.golden) if getattr(args, "golden", None) else None
    baseline = verify_mod.load_json(golden) if golden else None
    path = parsereport.write_reports(model, args.out, baseline)
    if not args.quiet:
        print(f"报告: {path}")
    return EXIT_OK


def cmd_verify(args: argparse.Namespace) -> int:
    from .report import parsereport
    from . import verify as verify_mod

    model = Path(args.model)
    if not (model / "parse-report.json").exists():
        return _fail(f"找不到 {model / 'parse-report.json'}", EXIT_ARGS)
    rep = parsereport.load_report(model)
    baseline = verify_mod.load_json(args.golden)
    if not baseline:
        return _fail(f"基线文件缺失或为空: {args.golden}", EXIT_ARGS)
    diffs = verify_mod.check(rep, baseline)
    if diffs:
        print("基线不一致:")
        for d in diffs:
            print(f"  - {d}")
        return EXIT_WARN
    print("基线一致")
    return EXIT_OK


# --------------------------------------------------------------------------
# check：跑静态规则（阶段 B 的简化入口，直接吃导出目录；A6 完成后可切 --model）
# --------------------------------------------------------------------------
def _load_standard(framework: str) -> dict:
    from . import frameworks

    base = frameworks.standards_dir(framework)
    out = {}
    for name in sorted(base.glob("*.json")):
        if name.name in ("categories.json", "frameworks.json"):
            continue
        try:
            data = json.loads(name.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"标准配置读取失败（{name}）：{exc}") from exc
        out[name.stem] = data
        if isinstance(data, dict):
            # 只铺平业务段（maindb/graph_idb/valve/robot …），
            # 元数据键（id/title…）多个文件会撞，必须留在各自 stem 下
            for k, v in data.items():
                if k in ("id", "title", "checkpoints", "basis", "version", "note", "source", "standard"):
                    continue
                out.setdefault(k, v)
    return out


def _write_project_info_report(out_dir: Path, info: dict, findings: list[dict]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "project-info-report.md"
    lines = [
        "# 项目信息与导出对账",
        "",
        f"- PLC：{info['plc']['name']}（PLC{info['plc']['number']}）",
        f"- 信息版本：{info['revision']}",
        f"- 确认人：{info['confirmed_by']}",
        f"- 对账项：{len(findings)}",
        "",
        "| 级别 | 对象 | 结果 | 期望 | 导出实际 |",
        "|---|---|---|---|---|",
    ]
    for item in findings:
        lines.append(
            f"| {item['level']} | {item['target']} | {item['message']} | "
            f"{item['expected']} | {item['actual']} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def cmd_check(args: argparse.Namespace) -> int:
    from .parse import dbview
    from .parse import tags as tags_mod
    from . import profile as profile_mod
    from . import frameworks
    from . import projectinfo
    from .rules import categories as cats
    from .rules import registry as rule_registry
    from .rules.base import RuleContext

    framework_id = args.standard
    framework_label = frameworks.get(framework_id)["label"]
    discovered = rule_registry.discover()
    project_info_path = getattr(args, "project_info", None)
    if project_info_path and framework_id != "sicar":
        return _fail("--project-info 当前 schema 只适用于 SICAR", EXIT_ARGS)

    if getattr(args, "list_categories", False):
        rules_all = [r for r in discovered if r.framework == framework_id]
        counts: dict[str, int] = {}
        enabled: dict[str, int] = {}
        for r in rules_all:
            counts[r.category] = counts.get(r.category, 0) + 1
            if r.status == "enabled":
                enabled[r.category] = enabled.get(r.category, 0) + 1
        print(f"检查标准: {framework_label} ({framework_id})")
        if not rules_all:
            print("该标准尚未配置规则分类和规则。")
        print("| 分类 | alias | 状态 | 规则数 | enabled | 说明 |")
        print("|---|---|---|---:|---:|---|")
        for d in cats.definitions(framework_id):
            name = d["name"]
            state = "预留" if d.get("status") == "reserved" else "启用"
            print(f"| {name} | {d.get('alias', '')} | {state} | "
                  f"{counts.get(name, 0)} | {enabled.get(name, 0)} | "
                  f"{d.get('description', '')} |")
        return EXIT_OK

    include, unknown1 = cats.resolve_many(args.category, framework_id)
    exclude, unknown2 = cats.resolve_many(args.exclude_category, framework_id)
    unknown = unknown1 + unknown2
    if unknown:
        return _fail(
            "未知规则分类: " + "、".join(unknown) + "；可用: "
            + cats.describe(framework_id), EXIT_ARGS)

    rules = rule_registry.filter_rules(
        discovered, only=args.only, status=args.status, author=args.author,
        categories=include, exclude_categories=exclude, framework=framework_id,
    )
    if not rules:
        return _fail(
            f"{framework_label}（{framework_id}）没有可运行的规则"
            "（可能尚未建设规则，或筛选条件无匹配）", EXIT_ARGS)
    if framework_id == "sicar" and not project_info_path:
        return _fail(
            "SICAR 静态检查必须提供工程师确认的项目信息；"
            "请先完成项目资料确认并传入 --project-info <json>",
            EXIT_ARGS)

    if not args.inp or not args.out:
        return _fail("check 需要 --in 与 --out（只看分类请用 --list-categories）", EXIT_ARGS)

    root = Path(args.inp)
    if not root.exists():
        return _fail(f"路径不存在: {root}", EXIT_FATAL)
    project_info = None
    if project_info_path:
        try:
            project_info = projectinfo.load(project_info_path)
        except ValueError as exc:
            return _fail(str(exc), EXIT_ARGS)
    if project_info and project_info["profile"] != getattr(args, "profile", "auto"):
        return _fail(
            f"项目信息确认的 profile 为 {project_info['profile']}，"
            f"本次指定为 {getattr(args, 'profile', 'auto')}；请重新确认并保存项目信息",
            EXIT_ARGS)

    try:
        standard = _load_standard(framework_id)
    except ValueError as exc:
        return _fail(str(exc), EXIT_ARGS)
    dbs = list(dbview.iter_dbs(root))
    tags = tags_mod.parse_tags(root)
    if not dbs:
        return _fail("导出目录里没有解析到任何 DB", EXIT_FATAL)

    from .parse import blocks as blocks_mod

    blks = []
    for ref in blocks_mod.iter_code_blocks(root):
        b = blocks_mod.parse_block(ref)
        if b is not None:
            blks.append(b)

    project_info_findings: list[dict] = []
    project_info_report = None
    if project_info is not None:
        project_info_findings = projectinfo.reconcile(project_info, blks, dbs, tags)
        try:
            manifest = projectinfo.load_export_manifest(root)
            project_info_findings.extend(projectinfo.reconcile_manifest(project_info, manifest))
        except ValueError as exc:
            return _fail(str(exc), EXIT_ARGS)
        project_info_report = _write_project_info_report(
            Path(args.out), project_info, project_info_findings)
        mismatches = [item for item in project_info_findings if item["level"] == "error"]
        if mismatches:
            return _fail(
                f"项目信息与导出存在 {len(mismatches)} 项不一致；"
                f"请先修订信息或工程，详见 {project_info_report}", EXIT_ARGS)

    try:
        standard, profile_name = profile_mod.apply(
            standard, getattr(args, "profile", "auto"), blks, str(root),
            framework=framework_id)
    except FileNotFoundError as exc:
        return _fail(str(exc), EXIT_ARGS)
    profile_state = (
        profile_mod.status(profile_name, framework_id)
        if profile_name != "default" else "default")
    ctx = RuleContext(standard=standard, export_root=root, dbs=dbs, blocks=blks,
                      tags=tags, profile=profile_name,
                      capabilities={"db", "lad", "stl", "scl", "graph", "tags"},
                      framework=framework_id, project_info=project_info)

    findings, skipped, failed = [], [], []
    for r in rules:
        missing = rule_registry.missing_support(r, ctx.capabilities)
        if missing:
            skipped.append((r.id, "缺少能力: " + ",".join(missing)))
            continue
        try:
            findings.extend(r.check(ctx))
        except Exception as exc:  # 规则异常不中断其它规则
            failed.append((r.id, f"{type(exc).__name__}: {exc}"))

    findings.sort(key=lambda f: (f.rule_id, f.block, f.message))
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    # CSV
    import csv

    with open(out_dir / "findings.csv", "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["标准", "规则", "级别", "块", "评审项", "问题", "证据"])
        for f in findings:
            w.writerow([framework_id, f.rule_id, f.level, f.block,
                        "/".join(str(c) for c in f.checkpoints), f.message, f.evidence])

    # Markdown
    by_level = {"error": 0, "warn": 0, "info": 0}
    for f in findings:
        by_level[f.level] = by_level.get(f.level, 0) + 1
    zone_map_summary = f"项目信息版本 {project_info['revision']}" if project_info else "不适用"
    generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    ruleset_id = _ruleset_fingerprint(rules, standard)
    lines = [
        "# 静态检查结果",
        "",
        f"- 生成时间（UTC）：{generated_at}",
        f"- 工具版本：`tia-review {__version__}`",
        f"- 检查集标识：`{framework_id}/{__version__}/{ruleset_id}`"
        f"（含本次纳入的 {len(rules)} 条规则源码与生效参数）",
        f"- 检查标准：**{framework_label}**（`{framework_id}`）",
        f"- 导出目录：`{root}`",
        f"- 扫描 DB：**{len(dbs)}** 个（全局 + 实例）",
        f"- 项目 profile：**{profile_name}**（{profile_state}）",
        f"- 区—设备映射：{zone_map_summary}",
        *(
            [f"- 项目信息：`{project_info_path}`（PLC {project_info['plc']['name']}，"
             f"版本 {project_info['revision']}，确认人 {project_info['confirmed_by']}）",
             f"- 项目信息对账：`{project_info_report}`"]
            if project_info is not None else []
        ),
        f"- 运行规则：{len(rules)} 条（跳过 {len(skipped)}，异常 {len(failed)}）",
        f"- 结论：错误 **{by_level['error']}** / 警告 **{by_level['warn']}** / 提示 **{by_level['info']}**",
        "",
        "| 规则 | 级别 | 块 | 问题 | 证据 |",
        "|---|---|---|---|---|",
    ]
    for f in findings:
        lines.append(f"| {f.rule_id} | {f.level} | {f.block} | {f.message} | {f.evidence} |")
    if skipped:
        lines += ["", "## 跳过的规则", ""] + [f"- `{i}`：{why}" for i, why in skipped]
    if failed:
        lines += ["", "## 异常规则", ""] + [f"- `{i}`：{why}" for i, why in failed]
    (out_dir / "check-report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    if not args.quiet:
        print(f"标准    : {framework_label} ({framework_id})")
        print(f"扫描 DB : {len(dbs)}")
        print(f"Profile : {profile_name} ({profile_state})")
        print(f"规则    : {len(rules)} 条（跳过 {len(skipped)}，异常 {len(failed)}）")
        print(f"结论    : 错误 {by_level['error']} / 警告 {by_level['warn']} / 提示 {by_level['info']}")
        print(f"报告    : {out_dir / 'check-report.md'}")
        for f in findings[:20]:
            print(f"  [{f.level}] {f.rule_id} {f.block}: {f.message}")

    if failed:
        return EXIT_FATAL
    if by_level["error"]:
        return EXIT_ERROR
    return EXIT_WARN if by_level["warn"] else EXIT_OK


# --------------------------------------------------------------------------
# 占位子命令
# --------------------------------------------------------------------------
def _todo(task: str, name: str):
    def run(_args: argparse.Namespace) -> int:
        print(f"未实现：{name}（任务 {task}，见 AGENTS.md §10）", file=sys.stderr)
        return EXIT_FATAL

    return run


# --------------------------------------------------------------------------
# B1：规则脚手架与清单（新增规则只加文件，不改既有文件）
# --------------------------------------------------------------------------
def cmd_newrule(args: argparse.Namespace) -> int:
    from .rules import categories as cats
    from .scaffold import FIXTURE_README, RULE_TEMPLATE, TEST_TEMPLATE, slugify

    if getattr(sys, "frozen", False):
        return _fail(
            "分发版不包含源码目录，无法生成规则脚手架；请在源码仓库运行 newrule",
            EXIT_ARGS)

    rid = (args.id or "").strip()
    if not rid:
        return _fail("规则 ID 不能为空", EXIT_ARGS)
    if not rid[0].isalpha():
        return _fail("规则 ID 必须以字母开头（前缀见 standards/rule_ids.json）", EXIT_ARGS)

    category_token = args.category
    if not category_token and args.standard == "sicar":
        category_token = "命名与结构"
    if not category_token:
        return _fail(
            f"标准 {args.standard} 尚无可用分类；先依据该标准建立 categories.json",
            EXIT_ARGS)
    category = cats.resolve(category_token, args.standard)
    if category is None:
        return _fail(
            "未知规则分类: " + category_token + "；可用: "
            + cats.describe(args.standard), EXIT_ARGS)
    args.category = category

    root = Path(__file__).resolve().parents[2]
    impl_dir = root / "src" / "tia_review" / "rules" / "impl"
    tests_dir = root / "tests"
    slug = args.slug or slugify(args.title)[:24] or "rule"
    module = rid + "_" + slug
    impl = impl_dir / (module + ".py")
    if impl.exists():
        return _fail("规则已存在: " + str(impl), EXIT_ARGS)

    cls = "".join(part.capitalize() for part in module.split("_") if part)
    if not cls[0].isalpha():
        cls = "R" + cls
    subs = (
        ("__TITLE__", args.title), ("__CLASS__", cls), ("__ID__", rid),
        ("__FRAMEWORK__", args.standard),
        ("__LEVEL__", args.level), ("__CATEGORY__", args.category),
        ("__CHECKPOINTS__", repr([int(c) for c in args.checkpoint] or [0])),
        ("__BASIS__", args.basis), ("__AUTHOR__", args.author), ("__STATUS__", args.status),
        ("__MODULE__", module),
    )

    def fill(text: str) -> str:
        for k, v in subs:
            text = text.replace(k, v)
        return text

    impl_dir.mkdir(parents=True, exist_ok=True)
    impl.write_text(fill(RULE_TEMPLATE), encoding="utf-8")
    tests_dir.mkdir(parents=True, exist_ok=True)
    (tests_dir / ("test_rule_" + rid + ".py")).write_text(fill(TEST_TEMPLATE), encoding="utf-8")
    fixtures = tests_dir / "fixtures" / rid
    fixtures.mkdir(parents=True, exist_ok=True)
    (fixtures / "README.md").write_text(fill(FIXTURE_README), encoding="utf-8")

    print("已生成 3 个文件：")
    print("  规则   " + str(impl.relative_to(root)))
    print("  断言   tests/test_rule_" + rid + ".py")
    print("  样本   tests/fixtures/" + rid + "/README.md")
    print("")
    print("下一步：实现 check()，再单跑：")
    print("  python -m tia_review check --standard " + args.standard
          + " --in <导出目录> --out rpt --only " + rid
          + " --status " + args.status)
    return EXIT_OK


def cmd_rules(args: argparse.Namespace) -> int:
    from .rules import categories as cats
    from .rules import registry as rule_registry

    framework_id = getattr(args, "standard", None)
    if not framework_id and (getattr(args, "category", None)
                             or getattr(args, "exclude_category", None)):
        return _fail("--category/--exclude-category 需要同时指定 --standard", EXIT_ARGS)
    category_framework = framework_id or "sicar"
    include, unknown1 = cats.resolve_many(
        getattr(args, "category", None), category_framework)
    exclude, unknown2 = cats.resolve_many(
        getattr(args, "exclude_category", None), category_framework)
    unknown = unknown1 + unknown2
    if unknown:
        return _fail(
            "未知规则分类: " + "、".join(unknown) + "；可用: "
            + cats.describe(category_framework), EXIT_ARGS)

    rules = rule_registry.filter_rules(
        rule_registry.discover(), only=args.only, status=args.status, author=args.author,
        categories=include, exclude_categories=exclude, framework=framework_id)
    rows = ["| 标准 | ID | 分类 | 规则 | 级别 | 评审项 | 状态 | 作者 | 依赖 |",
            "|---|---|---|---|---|---|---|---|---|"]
    for r in rules:
        rows.append("| {f} | {i} | {c} | {t} | {l} | {p} | {s} | {a} | {q} |".format(
            f=r.framework, i=r.id, c=r.category or "未分类", t=r.title, l=r.level,
            p="/".join(str(c) for c in r.checkpoints), s=r.status, a=r.author,
            q=",".join(r.requires) or "—"))
    md = "# 规则清单（自动生成，勿手改）\n\n"
    if framework_id and not rules:
        md += f"标准 `{framework_id}` 尚未配置规则。\n\n"
    md += "\n".join(rows) + "\n"
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(md, encoding="utf-8")
        print("已写入 " + args.out + "（" + str(len(rules)) + " 条）")
    else:
        print(md)
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    from . import frameworks

    standard_ids = frameworks.ids()
    ap = argparse.ArgumentParser(prog="tia-review", description="多标准 PLC 程序只读检查")
    ap.add_argument("--version", action="version", version=f"tia-review {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("version-check", help="TIA 版本 + SimaticML 命名空间自检（A1）")
    p.add_argument("--in", dest="inp", required=True, help="导出目录")
    p.add_argument("--json", dest="json", default=None, help="结果写入 json 文件")
    p.add_argument("--quiet", action="store_true")
    p.set_defaults(func=cmd_version_check)

    p = sub.add_parser("check", help="跑静态规则，产出复核清单（B1）")
    p.add_argument("--standard", required=True, choices=standard_ids,
                   help="必选检查标准，避免混用 SICAR/EDDI 规则")
    p.add_argument("--in", dest="inp", default=None, help="导出目录（--list-categories 时可省）")
    p.add_argument("--out", dest="out", default=None, help="报告输出目录")
    p.add_argument("--only", default=None, help="只跑指定规则 ID，如 R01")
    p.add_argument("--status", default=None, choices=["draft", "review", "enabled"],
                   help="按状态过滤（默认仅 enabled）")
    p.add_argument("--author", default=None, help="按作者过滤")
    p.add_argument("--category", action="append", default=[],
                   help="只跑所选标准的这些分类（可重复/逗号分隔）")
    p.add_argument("--exclude-category", action="append", default=[],
                   help="排除所选标准的这些分类（可重复/逗号分隔）")
    p.add_argument("--list-categories", action="store_true",
                   help="列出所选标准的规则分类及规则数（不跑检查）")
    p.add_argument("--profile", default="auto",
                   help="所选框架的项目 profile；auto 只尝试从该框架的 profile catalog 识别")
    p.add_argument("--project-info", dest="project_info", default=None,
                   help="经工程师确认的 SICAR 项目信息 JSON；检查前与导出内容对账")
    p.add_argument("--quiet", action="store_true")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("parse", help="解析导出目录 → IR（model/）")
    p.add_argument("--in", dest="inp", required=True, help="导出目录")
    p.add_argument("--out", dest="out", required=True, help="模型输出目录")
    p.add_argument("--quiet", action="store_true")
    p.set_defaults(func=cmd_parse)

    p = sub.add_parser("report", help="覆盖率与缺口报表")
    p.add_argument("--model", required=True, help="模型目录")
    p.add_argument("--out", required=True, help="报告输出目录")
    p.add_argument("--golden", default=None, help="基线 JSON（可选，用于对比）")
    p.add_argument("--quiet", action="store_true")
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("verify", help="基线断言")
    p.add_argument("--model", required=True, help="模型目录")
    p.add_argument("--golden", required=True, help="基线 JSON")
    p.set_defaults(func=cmd_verify)

    q = sub.add_parser("newrule", help="生成一条规则的三个文件骨架")
    q.add_argument("id", help="规则 ID，如 R03（前缀见 standards/rule_ids.json）")
    q.add_argument("--standard", required=True, choices=standard_ids,
                   help="规则所属标准框架")
    q.add_argument("--title", required=True, help="一句话说明")
    q.add_argument("--category", default=None,
                   help="所属标准中的规则分类（见对应 categories.json）")
    q.add_argument("--checkpoint", nargs="*", default=[], help="评审表项号，可多个")
    q.add_argument("--level", default="warn", choices=["error", "warn", "info"])
    q.add_argument("--basis", default="待补依据", help="标准条款 / 教材页")
    q.add_argument("--author", required=True, help="作者（谁改谁负责）")
    q.add_argument("--status", default="draft", choices=["draft", "review", "enabled"])
    q.add_argument("--slug", default=None, help="文件名关键词（默认由标题推导）")
    q.set_defaults(func=cmd_newrule)

    q = sub.add_parser("rules", help="扫描生成规则清单（不手写）")
    q.add_argument("--md", action="store_true", help="输出 Markdown（默认行为）")
    q.add_argument("--out", default=None, help="写入文件，如 rules.md")
    q.add_argument("--standard", choices=standard_ids,
                   help="只列出指定标准；省略时列出全部标准")
    q.add_argument("--only", default=None)
    q.add_argument("--status", default=None, choices=["draft", "review", "enabled"])
    q.add_argument("--author", default=None)
    q.add_argument("--category", action="append", default=[],
                   help="只看这些分类（可重复/逗号分隔）")
    q.add_argument("--exclude-category", action="append", default=[],
                   help="排除这些分类")
    q.set_defaults(func=cmd_rules)

    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
