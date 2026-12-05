"""覆盖率与缺口报表：只陈述事实与差量，不下"好坏"结论。"""

from __future__ import annotations

import json
from pathlib import Path


def load_report(model_dir: str | Path) -> dict:
    return json.loads((Path(model_dir) / "parse-report.json").read_text(encoding="utf-8"))


def render_coverage(rep: dict, baseline: dict | None = None) -> str:
    L: list[str] = []
    L.append("# 解析覆盖率报告")
    L.append("")
    L.append(f"- TIA 版本：**{rep.get('tia_version') or '未知'}**")
    ns = rep.get("namespaces") or {}
    L.append("- 命名空间：" + ("、".join(f"`{k} {v}`" for k, v in ns.items()) or "无"))
    L.append(f"- 导出 XML：**{rep.get('xml_files')}** 个；代码块 **{rep.get('blocks_total')}** 个")
    L.append(f"- 语句总数：**{rep.get('statements_total')}**"
             + ("（" + "、".join(f"{k} {v}" for k, v in (rep.get("statements_by_lang") or {}).items()) + "）"
                if rep.get("statements_by_lang") else ""))
    L.append(f"- 网络总数：**{rep.get('networks_total')}**"
             + ("（" + "、".join(f"{k} {v}" for k, v in (rep.get("networks_by_lang") or {}).items()) + "）"
                if rep.get("networks_by_lang") else ""))
    L.append("")

    L.append("## 1. 块语言分布")
    L.append("")
    L.append("| 语言 | 块数 |")
    L.append("|---|---:|")
    for k, v in sorted((rep.get("counts") or {}).items(), key=lambda kv: (-kv[1], kv[0])):
        L.append(f"| {k} | {v} |")
    L.append("")

    L.append("## 2. 有网络但 0 语句")
    zero = rep.get("zero_statement_blocks") or []
    L.append("")
    L.append(f"共 **{len(zero)}** 个。")
    L.append("")
    if zero:
        L.append("| 块 | 网络数 | 内容 |")
        L.append("|---|---:|---|")
        for z in zero:
            L.append(f"| {z['block']} | {z['nets']} | {', '.join(z['kinds'])} |")
        L.append("")
    nows = rep.get("networks_without_statements") or []
    if nows:
        L.append(f"其中**不为空**但产出 0 语句的网络：**{len(nows)}** 个")
        L.append("")
        L.append("| 块 | 网络 | 原因 |")
        L.append("|---|---:|---|")
        for n in nows[:30]:
            L.append(f"| {n['block']} | {n['net']} | {n['reason']} |")
        if len(nows) > 30:
            L.append(f"| … | | 另有 {len(nows) - 30} 条 |")
        L.append("")

    L.append("## 3. 未支持元件（Top 20）")
    L.append("")
    up = rep.get("unsupported_parts") or {}
    if up:
        total = sum(up.values())
        L.append(f"> **解析覆盖警告：** 共发现 **{total}** 次未支持元件/结构。相关网络可能未完整解析；"
                 "此计数不等同于规则违规，也不能据此认定程序符合标准。")
        L.append("")
        L.append(f"共 **{len(up)}** 类、**{total}** 次：")
        L.append("")
        L.append("| 元件 | 次数 |")
        L.append("|---|---:|")
        for k, v in list(up.items())[:20]:
            L.append(f"| {k} | {v} |")
    else:
        L.append("无")
    L.append("")

    g = rep.get("graph") or {}
    if g.get("blocks"):
        L.append("## 4. GRAPH")
        L.append("")
        L.append(f"- 块：**{g['blocks']}**")
        L.append(f"- 步 {g['steps']} / 转换 {g['transitions']} / 分支 {g['branches']} / 边 {g['edges']}")
        L.append(f"- 转换条件：**{g['transitions_with_condition']}/{g['transitions']}** 已提取")
        bad = g.get("blocks_failed_validation") or []
        L.append(f"- 校验未通过：**{len(bad)}** 个块")
        for b in bad:
            L.append(f"  - `{b['block']}`：{'; '.join(b['issues'][:3])}")
        L.append("")

    db = rep.get("dbs") or {}
    L.append("## 5. 数据块")
    L.append("")
    L.append(f"- DB 总数：**{db.get('total')}**；含保持成员的 DB：{db.get('with_retain')}")
    for k, v in sorted((db.get("by_tag") or {}).items()):
        L.append(f"  - `{k}`：{v}")
    L.append("")

    fails = rep.get("parse_failures") or []
    if fails:
        L.append("## 6. 解析失败")
        L.append("")
        for f in fails[:20]:
            L.append(f"- `{f['file']}`：{f['error']}")
        L.append("")

    if baseline:
        L.append("## 7. 与基线对比")
        L.append("")
        L.append("| 指标 | 基线 | 当前 | 变化 |")
        L.append("|---|---:|---:|---:|")
        for key, label in (("blocks_total", "代码块"), ("statements_total", "语句总数"),
                           ("networks_total", "网络总数")):
            b, c = baseline.get(key), rep.get(key)
            if b is None or c is None:
                continue
            d = c - b
            mark = "—" if d == 0 else ("+" if d > 0 else "")
            L.append(f"| {label} | {b} | {c} | {mark}{d} |")
        bz, cz = baseline.get("zero_statement_blocks"), len(zero)
        if bz is not None:
            L.append(f"| 0 语句块 | {bz} | {cz} | {'+' if cz - bz > 0 else ''}{cz - bz} |")
        L.append("")
    return "\n".join(L) + "\n"


def write_reports(model_dir: str | Path, out_dir: str | Path, baseline: dict | None = None) -> Path:
    rep = load_report(model_dir)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / "coverage.md"
    path.write_text(render_coverage(rep, baseline), encoding="utf-8")
    return path
