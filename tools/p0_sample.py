#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""P0-0 取样：从导出目录生成 5 份《口径确认单》。

用法（零第三方依赖，只读导出目录）：
    python tools/p0_sample.py --in C:\\tx\\run1 --out ..\\评审表分析-20261128

产物（固定 5 个文件）：
    口径确认单-P0-1-调用与管脚.md         评审项 21/43/56/60 → C03/R16/R17
    口径确认单-P0-2-安全区与设备映射.md   评审项 28/38       → A14/A06 扩
    口径确认单-P0-3-模式标准.md           评审项 30/32       → N01 扩
    口径确认单-P0-4-Graph步数标准.md      评审项 63          → G02
    口径确认单-P0-5-驱动器与输送管脚.md   评审项 66/70/75    → C04/C05

设计约束（见 评审表分析-20261128/执行计划-静态规则补齐-20261128.md §3.0）：
  * 本工具**只取样**，不实现规则、不改 standards、不写 IR；
  * 接口读取按本地名解析 SimaticML（禁止按命名空间 URI 硬编码）；
  * 一切排序，不写当前时间 → 两跑字节一致；
  * 0 对象/接口缺失/截断必须有计数或 warning，禁止静默当“通过”。

备注：接口读取是取样期的**临时只读实现**（`Block.interface` 仍未填充），
P0-1（C03）会把它提升到 `parse/` 层并同步 model 与基线。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Optional

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from tia_review import xmlio                       # noqa: E402
from tia_review.parse import blocks as blocks_mod  # noqa: E402
from tia_review.parse import graph as graph_mod    # noqa: E402
from tia_review.project import load_project        # noqa: E402

# 取样检索式（“0 对象”证据必须写清检索式；它们不是规则判据，规则判据在 standards/*.json）
DRIVE_TERMS = ("61B", "07B", "Sled", "Skid", "Roller", "Conveyor", "Convey", "滑撬", "滚床", "输送")
CANDIDATE_FB_RX = re.compile(r"(?i)(sew|drive|convey|style|control)")
PIN_KEY_RX = re.compile(r"(?i)(prog|ack|finish|job|part|code)")
# 常量识别：Call.is_constant 目前恒为 False（lad.py 未回填，见确认单 1 数据缺口），
# 取样期按 source 文本识别，P0-1 再修解析层。
CONST_RX = re.compile(
    r"^(?:TRUE|FALSE|[-+]?\d+(?:\.\d+)?|16#[0-9A-Fa-f_]+|2#[01_]+|T#\S+|S5T#\S+)$")

# 明细截断：单表默认最多 30 行；--detail 时把完整表写 CSV
TABLE_LIMIT = 30
TABLE_LIMIT_SMALL = 12

# 每个 sheet 的完整明细：(表名, 表头, 全部行)
DETAILS: dict[str, list[tuple[str, list[str], list[list[str]]]]] = {}


# --------------------------------------------------------------------------
# 基础工具
# --------------------------------------------------------------------------
def load_std(name: str) -> dict:
    p = REPO_ROOT / "standards" / f"{name}.json"
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def md_cell(value) -> str:
    s = "" if value is None else str(value)
    s = s.replace("\r", " ").replace("\n", "<br>")
    return s.replace("|", "\\|")


def md_table(headers: list[str], rows: list[list]) -> str:
    out = ["| " + " | ".join(md_cell(h) for h in headers) + " |",
           "|" + "|".join(["---"] * len(headers)) + "|"]
    for r in rows:
        out.append("| " + " | ".join(md_cell(c) for c in r) + " |")
    return "\n".join(out)


def cap(sheet: str, title: str, headers: list[str], rows: list[list],
        limit: int = TABLE_LIMIT) -> tuple[list[str], str]:
    """返回 (渲染后的行, 说明)。超限时把完整表登记到 DETAILS，正文显式写省略数。"""
    if len(rows) <= limit:
        return headers, md_table(headers, rows)
    DETAILS.setdefault(sheet, []).append((title, headers, [list(map(str, r)) for r in rows]))
    note = f"…另有 {len(rows) - limit} 行（`--detail` 输出完整 CSV）"
    return headers, md_table(headers, rows[:limit]) + "\n\n" + note


def short(text: str, n: int = 100) -> str:
    s = "" if text is None else str(text).replace("\n", " ").strip()
    return s if len(s) <= n else s[:n] + "…"


def block_index(export_root: Path) -> tuple[dict[str, list[Path]], list[str]]:
    """块名 → 路径列表（同名块记 warning，不静默覆盖）。"""
    idx: dict[str, list[Path]] = {}
    for ref in blocks_mod.iter_code_blocks(export_root):
        idx.setdefault(ref.name, []).append(ref.path)
    warns = [f"同名代码块 {name} × {len(paths)}（接口按首个文件读取）"
             for name, paths in sorted(idx.items()) if len(paths) > 1]
    return idx, warns


def read_interface(path: Path) -> Optional[list[dict]]:
    """读块接口：Section/Member(+嵌套 Member/Subelement) → 扁平引脚列表。

    返回 None 表示该 XML 里找不到 Interface（调用方必须计数，不得当 0 脚）。
    """
    try:
        root = xmlio.load(path)
    except Exception:
        return None
    blk = next((e for e in root if xmlio.loc(e.tag) in blocks_mod.CODE_TAGS), None)
    if blk is None:
        return None
    iface = xmlio.first(xmlio.first(blk, "AttributeList"), "Interface")
    if iface is None:
        return None
    out: list[dict] = []
    for sec in xmlio.iter_local(iface, "Section"):
        sname = xmlio.attr(sec, "Name", "") or ""
        for m in xmlio.children(sec, "Member"):
            _walk_member(m, sname, "", out, 0)
    return out


def _walk_member(member, section: str, prefix: str, out: list[dict], depth: int) -> None:
    name = xmlio.attr(member, "Name", "") or ""
    path = f"{prefix}.{name}" if prefix else name
    out.append({
        "section": section,
        "name": name,
        "path": path,
        "datatype": xmlio.attr(member, "Datatype", "") or "",
        "default": _default_of(member),
        "visible": _external_visible(member),
        "depth": depth,
    })
    if depth >= 6:
        return
    for child in xmlio.children(member, "Member") + xmlio.children(member, "Subelement"):
        _walk_member(child, section, path, out, depth + 1)


def _default_of(member) -> str:
    sv = xmlio.first(member, "StartValue")
    if sv is not None:
        return xmlio.text(sv) or "(空)"
    al = xmlio.first(member, "AttributeList")
    for a in xmlio.children(al):
        if xmlio.loc(a.tag) != "StringAttribute":
            continue
        if (xmlio.attr(a, "Name", "") or "") in ("S7_PredefinedAssignment", "S7_HiddenAssignment"):
            return (xmlio.text(a) or "").strip('"')
    return ""


def _external_visible(member) -> bool:
    al = xmlio.first(member, "AttributeList")
    for a in xmlio.children(al):
        if xmlio.loc(a.tag) == "BooleanAttribute" and (xmlio.attr(a, "Name", "") or "") == "ExternalVisible":
            return (xmlio.text(a) or "").strip().lower() != "false"
    return True


def all_calls(blocks) -> list[tuple[object, object, object]]:
    out = []
    for b in blocks:
        for net in getattr(b, "networks", []) or []:
            for c in getattr(net, "calls", []) or []:
                out.append((b, net, c))
    return out


def call_callee(call) -> str:
    return call.get("callee", "") if isinstance(call, dict) else getattr(call, "callee", "")


def call_pins(call) -> dict:
    return (call.get("pins") or {}) if isinstance(call, dict) else (getattr(call, "pins", {}) or {})


def pin_connected(pin) -> bool:
    if isinstance(pin, dict):
        return bool(pin.get("connected"))
    return bool(getattr(pin, "connected", False))


def fingerprint(blocks) -> str:
    raw = "\n".join(sorted(f"{b.group_path}/{b.name}#{b.number}" for b in blocks))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def station_mains(blocks, cfg: dict) -> list:
    root = cfg.get("root") or "05.UserProgram"
    prefix = cfg.get("main_prefix") or "00."
    suffix = cfg.get("main_suffix") or "_Main"
    return sorted((b for b in blocks
                   if (b.group_path or "").startswith(root)
                   and (b.name or "").startswith(prefix)
                   and (b.name or "").endswith(suffix)),
                  key=lambda b: b.name)


def robot_blocks(blocks, cfg: dict) -> tuple[list, list[str]]:
    root = cfg.get("root") or "05.UserProgram"
    brx = re.compile(cfg.get("robot_block_regex") or r"^(?:5[0-9])\.\+?(.+)$")
    trx = re.compile(cfg.get("robot_token_regex") or r"^(RF\d+)(?:_R\d+)?_(R\d+)$", re.I)
    out, skipped = [], []
    for b in blocks:
        if not (b.group_path or "").startswith(root):
            continue
        m = brx.match(b.name or "")
        if not m:
            continue
        if trx.match(m.group(1)):
            out.append(b)
        else:
            skipped.append(b.name)
    return sorted(out, key=lambda b: b.name), sorted(skipped)


def _zone_of(name: str, rx: re.Pattern) -> str:
    m = rx.search(name or "")
    return m.group(1) if m else ""


# --------------------------------------------------------------------------
# 表头 / 文件骨架
# --------------------------------------------------------------------------
def head(title: str, checkpoints: str, rules: str, project, stats: dict,
         export_root: Path, fp: str) -> str:
    return f"""# {title}

> 对应评审项：{checkpoints}　｜　后续规则：{rules}
> 数据来源：`{export_root}`（TIA {project.tia_version or '?'}，{stats.get('xml_files', 0)} 个 XML，`{len(project.blocks)}` 个代码块，`{stats.get('statements_total', 0)}` 条语句）
> 数据指纹：`sha256:{fp}`　（排序后的 组路径/块名/块号，用于确认本页与导出对得上）
> 生成命令：`python tools/p0_sample.py --in <导出目录> --out <本目录>`
> 口径：本页由工程实测取样生成，**不是标准**。标「待确认」的格子在用户答复前，规则一律按 info 输出、不计分。
"""


def questions(items: list[str]) -> str:
    body = "\n".join(f"- [ ] {q}" for q in items)
    return f"## 0. 需要你确认（勾选/补值即可）\n\n{body}\n"


# --------------------------------------------------------------------------
# Sheet 1：调用与管脚（21/43/56/60）
# --------------------------------------------------------------------------
def sheet1(blocks, stats, export_root: Path, fp: str, index, idx_warns) -> tuple[str, list[str]]:
    cfg = load_std("user_program")
    robot_cfg = load_std("robot_safety_outputs")
    warns = list(idx_warns)
    mains = station_mains(blocks, cfg)
    robots, skipped = robot_blocks(blocks, robot_cfg)
    calls = all_calls(blocks)
    graph_names = {b.name for b in blocks if (b.language or "") == "GRAPH"}
    robot_names = {b.name for b in robots}

    # 接口缓存（只读被调块；找不到即计数）
    iface_cache: dict[str, Optional[list[dict]]] = {}

    def iface_of(name: str) -> Optional[list[dict]]:
        if name in iface_cache:
            return iface_cache[name]
        paths = index.get(name) or []
        got = read_interface(paths[0]) if paths else None
        iface_cache[name] = got
        return got

    # A. OB → Main 调用
    obs = sorted((b for b in blocks if (b.group_path or "").startswith("01.MainOB")),
                 key=lambda b: b.name)
    ob_rows, called_mains = [], set()
    for ob in obs:
        callees = [call_callee(c) for n in ob.networks for c in n.calls]
        hit = [m.name for m in mains if m.name in callees]
        called_mains.update(hit)
        ob_rows.append([ob.name, len(callees), "、".join(sorted(set(hit))) or "（未调用站 Main）"])
    missing_mains = [m.name for m in mains if m.name not in called_mains]

    # B. 必填脚候选：接口 Input 无默认值，且在任一调用点未连接
    call_pins_by_callee: dict[str, list[dict]] = {}
    for _b, _n, c in calls:
        call_pins_by_callee.setdefault(call_callee(c), []).append(call_pins(c))
    cand_rows = []
    no_iface: set[str] = set()
    for callee in sorted(call_pins_by_callee):
        if callee in graph_names or callee in robot_names:
            continue  # G01 / R16 已覆盖，C03 不重复判
        pins = iface_of(callee)
        if pins is None:
            no_iface.add(callee)
            continue
        sites = call_pins_by_callee[callee]
        for p in pins:
            if p["section"] != "Input" or p["default"] or p["depth"] >= 6:
                continue
            miss = sum(1 for site in sites if not pin_connected(site.get(p["name"])))
            if miss:
                cand_rows.append([callee, p["name"], p["datatype"], "否",
                                  f"{miss}/{len(sites)}", p["path"]])
    cand_rows.sort(key=lambda r: (-int(r[4].split("/")[0]), r[0], r[1]))

    # C. 已出现常量（按 source 文本识别，见 CONST_RX 说明）
    consts = _constants(blocks)
    const_rows = [[n, len(v), "、".join(sorted(v))[:160]] for n, v in sorted(consts.items())]

    # D. 机器人调用结构（R16）：按被调块聚合，8 台机器人结构一目了然
    agg: dict[str, dict] = {}
    for rb in robots:
        for net in rb.networks:
            for c in net.calls:
                callee = call_callee(c)
                slot = agg.setdefault(callee, {"robots": set(), "calls": 0, "pins": set()})
                slot["robots"].add(rb.name)
                slot["calls"] += 1
                slot["pins"].add(len(call_pins(c)))
    robot_rows = [[callee, len(slot["robots"]), slot["calls"],
                   "/".join(map(str, sorted(slot["pins"])))]
                  for callee, slot in sorted(agg.items())]

    # E. R17 候选信号（机器人接口成员按路径去重 + 语句关键词计数）
    r17: dict[str, dict] = {}
    for rb in robots:
        for p in iface_of(rb.name) or []:
            if not PIN_KEY_RX.search(p["path"]):
                continue
            slot = r17.setdefault(p["path"], {"section": p["section"],
                                              "datatype": p["datatype"], "robots": set()})
            slot["robots"].add(rb.name)
    r17_rows = [[path, slot["section"], slot["datatype"], len(slot["robots"])]
                for path, slot in sorted(r17.items())]
    kw = {"progno": 0, "ack": 0, "finish": 0, "job": 0}
    rx = re.compile(r"(?i)(progno|ack|finish|job)")
    for rb in robots:
        for net in rb.networks:
            for st in net.statements:
                for hit in rx.findall(st):
                    kw[hit.lower()] += 1
    kw_text = "、".join(f"{k} {v}" for k, v in kw.items())

    if no_iface:
        warns.append("接口未导出/读不到的被调块 %d 个：%s" % (len(no_iface), "、".join(sorted(no_iface)[:8])))
    if not graphs_note(blocks):
        warns.append("本导出未识别到 GRAPH 块（G01 范围），确认单 4 可能为空")
    if not const_rows:
        warns.append("未识别到任何常量输入（Call.is_constant 恒 False；本页按 source 文本识别也为 0）")
    if missing_mains:
        warns.append("有 %d 个站 Main 未被任何 OB 调用" % len(missing_mains))

    h_ob, t_ob = cap("P0-1", "OB→站 Main", ["OB", "调用数", "调用的站 Main"], ob_rows)
    h_cand, t_cand = cap("P0-1", "必填脚候选",
                         ["被调块", "管脚", "类型", "接口有默认值", "未连接/调用点", "路径"], cand_rows)
    h_c, t_c = cap("P0-1", "常量", ["管脚名", "出现值数", "实测值"], const_rows)
    h_r, t_r = cap("P0-1", "机器人调用结构", ["被调块", "使用它的机器人数", "调用次数", "已连接脚数"], robot_rows)
    h_e, t_e = cap("P0-1", "R17 候选", ["接口成员", "段", "类型", "出现的机器人数"], r17_rows, TABLE_LIMIT_SMALL)

    q = questions([
        "**必填脚白名单**（第 3 节）：候选是否就是必填清单？请划掉允许空置的脚（未答复时默认：接口无默认值的 Input 即必填，仅 info）。",
        "**允许常量**（第 4 节）：实测值是否都在允许集合内？请补“允许值 / 禁止值”。",
        "**程序号与应答**（R17/60，第 6 节）：哪些是规范信号名？请补“程序号—应答—完成”的链路口径。",
        f"**OB 调用完整**（21，第 2 节）：是否要求顶层 OB 调用全部 {len(mains)} 个站 Main？当前缺失：{'、'.join(missing_mains) or '无'}。",
    ])

    parts = [
        head("口径确认单 P0-1：调用与管脚", "21、43、56、60", "C03、R16、R17",
             _proj, stats, export_root, fp),
        q,
        "## 1. 对象计数\n",
        md_table(["对象", "数量", "口径"], [
            ["站 Main（05.UserProgram 下 00.*_Main）", len(mains), "名称前缀/后缀来自 standards/user_program.json"],
            ["机器人块（50–52.+RF*_R*）", len(robots), f"排除：{'、'.join(skipped) or '无'}"],
            ["OB（01.MainOB）", len(obs), "只看调用完整性"],
            ["被调 FB/FC（去重）", len(call_pins_by_callee), "接口可读 %d 个" % (len(call_pins_by_callee) - len(no_iface))],
            ["调用点总数", len(calls), "含所有网络"],
        ]),
        "\n## 2. OB → 站 Main 调用现状\n", t_ob,
        "\n## 3. 必填脚候选（接口 Input 且无默认值、至少一处未连接）\n",
        f"共 {len(cand_rows)} 行；排除了 Graph 调用（G01）与机器人块调用（R16）。\n", t_cand,
        "\n## 4. 已出现的常量输入\n", t_c,
        "\n## 5. 机器人调用结构（R16，56）\n", t_r,
        "\n## 6. R17（60）程序号/应答/完成候选\n",
        f"语句关键词命中：{kw_text}。接口成员命中如下：\n", t_e,
        "\n## 7. 数据缺口与已知限制\n",
        ("\n".join(f"- {w}" for w in warns) if warns else "- 数据缺口：无"),
        "- 已知限制：`Call.is_constant` 恒为 False（lad.py 未回填），本表常量按 `source` 文本识别；P0-1 修解析层后改为读标记。",
    ]
    return "\n".join(parts) + "\n", warns


def graphs_note(blocks) -> bool:
    return any((b.language or "") == "GRAPH" for b in blocks)


# --------------------------------------------------------------------------
# Sheet 2：安全区与设备映射（28/38）
# --------------------------------------------------------------------------
def sheet2(blocks, stats, export_root: Path, fp: str, index, idx_warns) -> tuple[str, list[str]]:
    zcfg = load_std("safety_zones")
    rcfg = load_std("robot_safety_outputs")
    pcfg = load_std("safety_pins")
    warns = list(idx_warns)
    zrx = re.compile(zcfg.get("zone_regex") or r"SafetyZone(\d+)_(Call|In|Out)")
    target_rx = re.compile(rcfg.get("output_target_regex")
                           or r"(?i)^(.+?)(_ESTOP_OutPut|_SafetyDoor_OutPut)$")
    zones = sorted({_zone_of(b.name, zrx) for b in blocks if _zone_of(b.name, zrx)})
    robots, skipped = robot_blocks(blocks, rcfg)
    brx = re.compile(rcfg.get("robot_block_regex") or r"^(?:5[0-9])\.\+?(.+)$")
    trx = re.compile(rcfg.get("robot_token_regex") or r"^(RF\d+)(?:_R\d+)?_(R\d+)$", re.I)
    robot_canon = set()
    for rb in robots:
        bm = brx.match(rb.name or "")
        tm = trx.match(bm.group(1)) if bm else None
        if tm:
            robot_canon.add(f"{tm.group(1)}_{tm.group(2)}".upper())

    # 区输出 → 设备
    map_rows, cross_rows, outputs = [], [], []
    for b in sorted(blocks, key=lambda x: x.name):
        z = _zone_of(b.name, zrx)
        if not z or not (b.name or "").endswith("_Out"):
            continue
        for net in b.networks:
            for st in net.statements:
                if ":=" not in st:
                    continue
                lhs, rhs = st.split(":=", 1)
                lhs = lhs.strip().strip('"').strip()
                m = target_rx.match(lhs)
                if not m:
                    continue
                device = m.group(1)
                suffix = m.group(2).lstrip("_")
                rhs = rhs.strip().strip(";").strip()
                other = sorted(set(re.findall(r"SafetyZone(\d{2})", rhs)))
                areas = sorted(set(re.findall(r"InSafetyArea(\d+)", rhs)))
                rows_cross = bool(areas) or (other and z not in other)
                outputs.append({"zone": z, "device": device, "channel": suffix,
                                "rhs": rhs, "cross": rows_cross})
    for o in outputs:
        map_rows.append([f"Zone{o['zone']}", o["device"], o["channel"], short(o["rhs"], 110)])
        if o["cross"]:
            cross_rows.append([f"Zone{o['zone']}", o["device"], o["channel"], short(o["rhs"], 110)])

    # 区内安全块实例（ESTOP1/SFDOOR/MUT_P）
    sys_blocks = pcfg.get("system_blocks") or {}
    key_pins = sorted({p for v in (pcfg.get("value_rules") or {}).values() for p in v}) or ["ACK_NEC"]
    zone_rows, counted = [], 0
    for b in sorted(blocks, key=lambda x: x.name):
        z = _zone_of(b.name, zrx)
        if not z or not (b.name or "").endswith("_In"):
            continue
        for net in b.networks:
            for part in ((net.facts or {}).get("part_pins") or {}).values():
                name = part.get("name") or ""
                if name not in sys_blocks:
                    continue
                pins = part.get("pins") or {}
                vals = "；".join(f"{k}={short((pins.get(k) or {}).get('source'), 50)}"
                                for k in key_pins if k in pins)
                zone_rows.append([f"Zone{z}", name, part.get("instance") or "", short(vals, 130)])
                counted += 1
    if not zone_rows:
        warns.append("未从 SafetyZoneNN_In 的 facts.part_pins 读到安全块实例（A05/A06 数据源缺失）")

    q = questions([
        "**区—设备映射**：表 2 的区→设备归属是否符合图纸？请改/补例外。",
        "**跨区 OR**：表 3 的跨区条件是否为有意设计（例如 RF050 门用 Zone03 许可 + 所在区信号）？请逐行标“例外/错误”。",
        "**安全门管脚**：表 4 的 ACK_NEC/OPEN_NEC/ENABLE/STOP/DISCTIM 取值是否即各区标准？请补“每区允许值”。",
        "**覆盖范围**：本工程 61B/07B/阀岛是否有安全输出对象？若无，确认 28 只覆盖机器人（表 2）。",
    ])
    others = sorted({o["device"].upper() for o in outputs} - robot_canon)
    if others:
        warns.append("非机器人安全输出目标 %d 个：%s" % (len(others), "、".join(others[:8])))
    h1, t1 = cap("P0-2", "区→设备", ["安全区", "设备/输出目标", "通道", "当前赋值条件"], map_rows)
    h2, t2 = cap("P0-2", "跨区", ["安全区", "设备", "通道", "跨区/邻区条件"], cross_rows, TABLE_LIMIT_SMALL)
    h3, t3 = cap("P0-2", "安全块管脚", ["安全区", "系统块", "实例", "关键管脚取值"], zone_rows)

    parts = [
        head("口径确认单 P0-2：安全区—设备映射", "28、38", "A14、A06 扩",
             _proj, stats, export_root, fp),
        q,
        "## 1. 对象计数\n",
        md_table(["对象", "数量", "说明"], [
            ["安全区", len(zones), "、".join(f"Zone{z}" for z in zones)],
            ["安全输出目标", len(outputs), "来自 `SafetyZoneNN_Out` 的 `:=` 语句"],
            ["机器人块", len(robots), f"排除：{'、'.join(skipped) or '无'}"],
            ["安全块实例", counted, "ESTOP1/SFDOOR/MUT_P（来自 Network.facts.part_pins）"],
            ["非机器人安全输出", len(others), "、".join(others) if others else "本工程 0（只覆盖机器人）"],
        ]),
        "\n## 2. 区 → 设备（实测赋值）\n", t1,
        "\n## 3. 跨区/邻区条件（**需逐行确认是否例外**）\n",
        f"共 {len(cross_rows)} 行。\n", t2,
        "\n## 4. 区内安全块管脚现状（A06 扩/38 的区维度）\n", t3,
        "\n## 5. 数据缺口\n",
        "\n".join(f"- {w}" for w in warns) if warns else "- 无",
    ]
    return "\n".join(parts) + "\n", warns


# --------------------------------------------------------------------------
# Sheet 3：模式标准（30/32）
# --------------------------------------------------------------------------
def sheet3(blocks, stats, export_root: Path, fp: str, index, idx_warns) -> tuple[str, list[str]]:
    cfg = load_std("opmode_config")
    warns = list(idx_warns)
    mode_fb = cfg.get("mode_fb") or "LSicar_Opmode"
    panel_fb = cfg.get("panel_fb") or "LQrcar_PanelHmiExt"
    alarm_base = int(cfg.get("alarm_base") or 100)
    warn_base = int(cfg.get("warn_base") or 150)
    target = next((b for b in sorted(blocks, key=lambda x: x.name)
                   if (b.group_path or "").startswith("04.OpmodesConfig")), None)
    if target is None:
        warns.append("未找到 04.OpmodesConfig 块组，模式标准无法取样")
        stmts = []
    else:
        stmts = [(n.index, s) for n in target.networks for s in n.statements]

    modes: dict[int, dict] = {}
    for net, st in stmts:
        if f"{mode_fb}(" not in st:
            continue
        m = re.search(r'structOpmode := "OpmodePanel\.opmode\[(\d+)\]"', st)
        if not m:
            continue
        no = re.search(r"opmodeNo := ([^,]+)", st)
        panels = {int(x) for x in re.findall(r"panelHmi\[(\d+)\]\.exchangeOpmode", st) if x != "0"}
        modes[int(m.group(1))] = {"net": net, "opmodeNo": no.group(1).strip() if no else "?",
                                  "panels": panels}
    starts: dict[int, set[int]] = {}
    for net, st in stmts:
        m = re.match(r'"OpmodePanel\.startButtonOpmode\[(\d+)\]" := (.*);', st)
        if m:
            starts[int(m.group(1))] = {int(x) for x in re.findall(r"panelHmi\[(\d+)\]", m.group(2))}

    panels: list[dict] = []
    for net, st in stmts:
        if not st.startswith(f"{panel_fb}("):
            continue
        no = re.search(r"numberPanelHmi := ([^,]+)", st)
        sm = re.search(r'structPanelHmi := "OpmodePanel\.panelHmi\[(\d+)\]"', st)
        es = re.search(r'estopButton := "([^"]+)"', st)
        ap = re.search(r'allPermOk := ("[^"]+"|false|FALSE|true|TRUE)', st)
        panels.append({"net": net,
                       "number": no.group(1).strip() if no else "?",
                       "struct": int(sm.group(1)) if sm else -1,
                       "estop": es.group(1) if es else "?",
                       "allPermOk": ap.group(1) if ap else "false"})

    alarms: dict[int, list[int]] = {}
    warns_items: dict[int, list[int]] = {}
    for net, st in stmts:
        pm = re.search(r"plantIdentifier := WSTRING#'OPMode(\d+)'", st)
        it = re.search(r"globalAlarmTextlistItem := (\d+)", st)
        if not (pm and it):
            continue
        item = int(it.group(1))
        (alarms if alarm_base <= item < warn_base else warns_items).setdefault(int(pm.group(1)), []).append(item)

    mode_groups: dict[int, list] = {}
    for b in blocks:
        m = re.search(r"OPMode(\d+)", b.group_path or "")
        if m and (b.group_path or "").startswith("05.UserProgram"):
            mode_groups.setdefault(int(m.group(1)), []).append(b)

    # N01 已报的“启动面板集合 ≠ 模式面板集合”
    diffs = []
    for num, info in sorted(modes.items()):
        sb = starts.get(num)
        if sb is not None and sb != info["panels"]:
            diffs.append([f"{num:02d}", sorted(info["panels"]), sorted(sb),
                          sorted(info["panels"] - sb), sorted(sb - info["panels"])])

    mode_rows, group_rows = [], []
    for num in sorted(modes):
        info = modes[num]
        mode_rows.append([f"{num:02d}", info["opmodeNo"], sorted(info["panels"]),
                          sorted(starts.get(num, [])),
                          alarms.get(num, []), warns_items.get(num, [])])
        bs = sorted(mode_groups.get(num, []), key=lambda b: b.name)
        callees = sorted({call_callee(c) for b in bs for n in b.networks for c in n.calls})
        group_rows.append([f"{num:02d}", len(bs), short("、".join(callees), 150)])
    panel_rows = [[p["number"], p["struct"], p["estop"], short(p["allPermOk"], 60)] for p in panels]

    if not modes:
        warns.append("未从 04.OpmodesConfig 识别到 LSicar_Opmode 调用")
    if not panels:
        warns.append("未识别到面板调用")

    q = questions([
        f"**模式数量标准**：本工程实测 {len(modes)} 个（模板上限 {cfg.get('mode_max', 24)}）。是否即标准？允许的工程差异是什么？",
        "**每模式功能**：表 4 的调用是否即“启动/复位/停止/DryRun”四类功能的载体？请补每类的判定信号名。",
        "**报警完整**（32）：表 2 的 `100+m` 报警项与 `150+m` 警告项是否即标准？是否允许共用泛化文本？",
        "**面板映射**：表 3 的 8 个面板编号/急停区/许可是否即标准？表 5 的 5 处集合差异是否为例外？",
    ])
    h1, t1 = cap("P0-3", "模式", ["模式", "opmodeNo", "模式面板", "startButton 面板", "报警项", "警告项"], mode_rows)
    h2, t2 = cap("P0-3", "模式组", ["模式", "组内块数", "组内调用（去重）"], group_rows)
    h3, t3 = cap("P0-3", "面板", ["numberPanelHmi", "struct 下标", "estop 目标", "allPermOk"], panel_rows)
    h4, t4 = cap("P0-3", "N01差异", ["模式", "模式面板", "startButton", "缺少", "多出"], diffs, TABLE_LIMIT_SMALL)
    mode_consts = _constants(blocks, callees={mode_fb, panel_fb})
    h5, t5 = cap("P0-3", "常量输入", ["管脚名", "出现值数", "实测值"],
                 [[n, len(v), "、".join(sorted(v))[:150]] for n, v in sorted(mode_consts.items())])

    parts = [
        head("口径确认单 P0-3：模式标准", "30、32", "N01 扩",
             _proj, stats, export_root, fp),
        q,
        "## 1. 对象计数\n",
        md_table(["对象", "数量", "说明"], [
            ["模式", len(modes), "来自 04.OpmodesConfig 的 LSicar_Opmode 调用"],
            ["面板", len(panels), "来自 LQrcar_PanelHmiExt 调用"],
            ["报警文本项", sum(len(v) for v in alarms.values()), "100+m 段"],
            ["警告文本项", sum(len(v) for v in warns_items.values()), "150+m 段"],
            ["模式块组", len(mode_groups), "05.UserProgram 下 OPModeNN 组"],
        ]),
        "\n## 2. 模式清单（30）\n", t1,
        "\n## 3. 面板清单（30）\n", t3,
        "\n## 4. 每模式组内的现有调用（候选功能载体）\n", t2,
        "\n## 5. N01 已报的启动面板集合差异（供确认是否例外）\n", t4,
        "\n## 6. 模式相关常量输入\n", t5,
        "\n## 7. 数据缺口\n",
        "\n".join(f"- {w}" for w in warns) if warns else "- 无",
    ]
    return "\n".join(parts) + "\n", warns


def _constants(blocks, callees: Optional[set[str]] = None) -> dict[str, set[str]]:
    """按 source 文本识别常量（Call.is_constant 尚未回填）。

    callees 非空时只统计这些被调块的调用点（确认单 3 只看模式/面板）。
    """
    consts: dict[str, set[str]] = {}
    for _b, _n, c in all_calls(blocks):
        if callees is not None and call_callee(c) not in callees:
            continue
        for name, pin in call_pins(c).items():
            src = pin.get("source") if isinstance(pin, dict) else getattr(pin, "source", "")
            src = (src or "").strip()
            if src and CONST_RX.match(src):
                consts.setdefault(name, set()).add(src)
    return consts


# --------------------------------------------------------------------------
# Sheet 4：Graph 步数标准（63）
# --------------------------------------------------------------------------
def sheet4(blocks, stats, export_root: Path, fp: str, index, idx_warns) -> tuple[str, list[str]]:
    cfg = load_std("graph_call")
    warns = list(idx_warns)
    root = cfg.get("root") or "05.UserProgram"
    language = cfg.get("language") or "GRAPH"
    graphs = sorted((b for b in blocks
                     if (b.group_path or "").startswith(root) and (b.language or "") == language),
                    key=lambda b: b.name)
    rows, issues, actions = [], [], 0
    mon_true = ilk_true = 0
    for b in graphs:
        g = b.graph
        if g is None:
            warns.append(f"Graph 块 {b.name} 没有 graph 结构（解析失败）")
            continue
        nums = sorted(s.number for s in g.steps)
        gaps = [n for n in range(nums[0], nums[-1] + 1) if n not in nums] if nums else []
        # 空步 = 无动作文本（监控/互锁另计：Graph 允许“只监控不动作”的步，需用户确认口径）
        empty = [s.number for s in g.steps if not s.actions]
        mon = sum(1 for s in g.steps if s.supervisions or s.interlocks)
        mon_true += sum(1 for s in g.steps if s.supervisions == ["TRUE"])
        ilk_true += sum(1 for s in g.steps if s.interlocks == ["TRUE"])
        acts = sum(len(s.actions) for s in g.steps)
        actions += acts
        rows.append([b.name, len(g.steps), len(g.transitions), len(g.branches), acts,
                     len(empty), mon, "、".join(map(str, gaps)) or "无",
                     "是" if any(s.init for s in g.steps) else "否"])
        for w in graph_mod.validate(g):
            issues.append([b.name, w])
    if not graphs:
        warns.append("未识别到 Graph 块（坑 21：导出里缺 GRAPH 时 namespace 也会缺席）")
    q = questions([
        "**步数范围**：表 2 各工艺实测步数如下，请给出允许区间（例如“RF070 合拼台 40–70”）；无区间的块只出 info、不计分。",
        "**特殊工艺例外**：表 3 的结构异常（缺步号/分支基数不等）是否为例外？请逐行标注。",
        "**空步定义**：本页按“无动作文本”判空步（实测 10 步；其中含监控/互锁的“只监控步”是否算空步？请给口径）。",
        "**步号连续**：是否要求步号必须连续（无缺失）？",
    ])
    steps = [r[1] for r in rows]
    dist = (f"步数 min {min(steps)} / 中位 {sorted(steps)[len(steps)//2]} / max {max(steps)}"
            if steps else "无数据")
    h1, t1 = cap("P0-4", "Graph", ["块", "步", "转换", "分支", "动作", "空步", "监控步",
                                    "步号缺失", "有 Init 步"], rows, 40)
    h2, t2 = cap("P0-4", "校验", ["块", "校验问题"], issues, TABLE_LIMIT_SMALL)

    parts = [
        head("口径确认单 P0-4：Graph 步数标准", "63", "G02",
             _proj, stats, export_root, fp),
        q,
        "## 1. 对象计数\n",
        md_table(["对象", "数量", "说明"], [
            ["Graph 块", len(graphs), f"{root} 下 language={language}"],
            ["步 / 转换 / 分支", f"{sum(r[1] for r in rows)} / {sum(r[2] for r in rows)} / {sum(r[3] for r in rows)}", "实测"],
            ["动作", actions, "Token/@Text 非空（已修 GStep.actions）"],
            ["空步（无动作文本）", sum(r[5] for r in rows), "含“只监控不动作”的步，口径待确认"],
            ["监控/互锁步", sum(r[6] for r in rows), "带 SvCoil/IlCoil 结构"],
            ["结构异常", len(issues), "含分支配对失败"],
            ["步数分布", dist, "草案，不是标准"],
        ]),
        "\n## 2. 各 Graph 实测步数与结构\n", t1,
        f"\n> 供 G03（65）参考、不计入 63：监控条件渲染为 TRUE 的步 {mon_true} 个，"
        f"互锁条件恒 TRUE 的步 {ilk_true} 个（SvCoil/IlCoil 只接电源轨）。",
        "\n## 3. 结构异常（graph.validate）\n", t2,
        "\n## 4. 数据缺口\n",
        "\n".join(f"- {w}" for w in warns) if warns else "- 无",
    ]
    return "\n".join(parts) + "\n", warns


# --------------------------------------------------------------------------
# Sheet 5：驱动器与输送管脚（66/70/75）
# --------------------------------------------------------------------------
def sheet5(blocks, stats, export_root: Path, fp: str, index, idx_warns) -> tuple[str, list[str]]:
    warns = list(idx_warns)
    calls = all_calls(blocks)
    callees = sorted({call_callee(c) for _b, _n, c in calls})
    search_rows = []
    for term in DRIVE_TERMS:
        rx = re.compile(re.escape(term), re.I)
        hit_blocks = sorted({b.name for b in blocks if rx.search(b.name) or rx.search(b.group_path or "")})
        hit_calls = sorted({c for c in callees if rx.search(c)})
        search_rows.append([term, len(hit_blocks), len(hit_calls),
                            short("、".join(sorted(set(hit_blocks) | set(hit_calls))), 90) or "无"])
    candidate = sorted((b for b in blocks
                        if (b.group_path or "").startswith("_SICAR_Types_PLC")
                        and (b.block_type or "") == "FB"
                        and CANDIDATE_FB_RX.search(b.name or "")),
                       key=lambda b: b.name)
    cand_rows, pin_rows = [], []
    for b in candidate:
        pins = read_interface(index[b.name][0]) if index.get(b.name) else None
        if pins is None:
            warns.append(f"候选 FB {b.name} 接口读不到")
            continue
        ins = [p for p in pins if p["section"] == "Input"]
        outs = [p for p in pins if p["section"] in ("Output", "InOut")]
        cand_rows.append([b.name, len(ins), len(outs),
                          sum(1 for p in ins if p["default"]),
                          len({call_callee(c) for _bb, _nn, c in calls if call_callee(c) == b.name})])
        for p in pins:
            if p["depth"] == 0 and p["section"] in ("Input", "Output", "InOut"):
                pin_rows.append([b.name, p["section"], p["name"], p["datatype"],
                                 short(p["default"], 40) or "（无）"])
    if not candidate:
        warns.append("_SICAR_Types_PLC 下未找到驱动器/输送候选 FB（取样检索式见标准差集）")
    # 现场对象只算工程块（库块 `_SICAR_Types_PLC` 是可复用候选，不算对象）
    project_blocks = [b for b in blocks if not (b.group_path or "").startswith("_SICAR_Types_PLC")]
    drive_objects = [b.name for b in project_blocks
                     if re.search(r"61B|07B", b.name or "", re.I)]
    convey_objects = [b.name for b in project_blocks
                      if any(t in (b.name or "") or t in (b.group_path or "")
                             for t in ("Sled", "Skid", "Roller", "Conveyor", "滑撬", "滚床", "输送"))]
    if not drive_objects:
        warns.append("61B/07B 驱动器对象 = 0：66/70 只能 fixture + 第二工程验收")
    if not convey_objects:
        warns.append("滑撬/滚床/输送对象 = 0：75 只能 fixture + 第二工程验收")

    siblings = sorted(p.name for p in REPO_ROOT.parent.glob("导出-*") if p.is_dir())
    q = questions([
        "**驱动器管脚表**（66/70）：请给出 61B/07B 标准 FB 名与必填管脚（硬件 ID、位置数量、状态字等）；表 2/3 仅是可复用候选。",
        "**输送管脚表**（75）：请给出滑撬/滚床/输送 FB 名与必填管脚（硬件 ID、邻站状态、变量编号）。",
        "**第二工程**：本工程 0 对象。用哪个工程验收？当前工作区可见导出目录：" + ("、".join(siblings) or "无") + "。",
        "**0 对象报告口径**：是否接受“规则已交付、未现场验证”，报告单列、不计入本工程通过率？",
    ])
    h1, t1 = cap("P0-5", "检索", ["检索式", "命中块名", "命中调用名", "示例"], search_rows)
    h2, t2 = cap("P0-5", "候选FB", ["候选 FB", "Input", "Output/InOut", "有默认值 Input", "调用点数"], cand_rows)
    h3, t3 = cap("P0-5", "候选管脚", ["FB", "段", "管脚", "类型", "默认值"], pin_rows)

    parts = [
        head("口径确认单 P0-5：驱动器与输送管脚", "66、70、75", "C04、C05",
             _proj, stats, export_root, fp),
        q,
        "## 1. 对象计数与 0 对象证据（本工程）\n",
        md_table(["对象", "数量", "口径"], [
            ["61B/07B 驱动器块", len(drive_objects), "按块名（排除 _SICAR_Types_PLC 库块）"],
            ["滑撬/滚床/输送块", len(convey_objects), "按块名/组名（同上）"],
            ["可复用候选 FB", len(candidate), "库块接口，不是 61B/07B 标准"],
            ["匹配到 0 个对象的项", (1 if not drive_objects else 0) + (1 if not convey_objects else 0), "规则必须输出 warning，不得显示“通过”"],
        ]),
        "\n按块名/组名/被调块名检索；命中 0 表示本工程没有 61B/07B 驱动器与滑撬/滚床/输送对象。\n", t1,
        "\n## 2. 可复用候选 FB（接口现状，**不是** 61B/07B 标准）\n", t2,
        "\n## 3. 候选 FB 的顶层管脚（供管脚表草案）\n", t3,
        "\n## 4. 数据缺口与验收约束\n",
        "\n".join(f"- {w}" for w in warns) if warns else "- 无",
        "- 本工程 66/70/75 只能 fixture + 第二工程验收；RF 上必须输出“匹配 0 个对象”的 warning。",
    ]
    return "\n".join(parts) + "\n", warns


# --------------------------------------------------------------------------
# 写出
# --------------------------------------------------------------------------
SHEETS = (
    ("P0-1", "口径确认单-P0-1-调用与管脚.md", sheet1),
    ("P0-2", "口径确认单-P0-2-安全区与设备映射.md", sheet2),
    ("P0-3", "口径确认单-P0-3-模式标准.md", sheet3),
    ("P0-4", "口径确认单-P0-4-Graph步数标准.md", sheet4),
    ("P0-5", "口径确认单-P0-5-驱动器与输送管脚.md", sheet5),
)

_proj = None  # 由 main 注入，供 head() 使用


def write_details(out_dir: Path) -> list[Path]:
    written = []
    for key in sorted(DETAILS):
        p = out_dir / f"P0-{key.split('-')[1]}-明细.csv"
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("sheet,table,row\n")
            for title, headers, rows in DETAILS[key]:
                fh.write(_csv([key, title, " | ".join(headers)]))
                for r in rows:
                    fh.write(_csv([key, title, " | ".join(str(c) for c in r)]))
        written.append(p)
    return written


def _csv(cells: list[str]) -> str:
    out = []
    for c in cells:
        s = str(c).replace('"', '""')
        out.append(f'"{s}"' if any(ch in s for ch in ',"\n') else s)
    return ",".join(out) + "\n"


def build(export_root: Path, out_dir: Path, detail: bool = False) -> int:
    global _proj
    if not export_root.exists():
        print(f"导出目录不存在: {export_root}", file=sys.stderr)
        return 3
    project, stats = load_project(export_root)
    blocks = [project.blocks[k] for k in sorted(project.blocks)]
    _proj = project
    fp = fingerprint(blocks)
    index, idx_warns = block_index(export_root)
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"解析：{len(blocks)} 个代码块，{stats.get('statements_total', 0)} 条语句，"
          f"指纹 sha256:{fp}")
    if len(blocks) != 206:
        print(f"提示：代码块数 {len(blocks)} 与基线 206 不同，请确认导出是否为 RF-PLC19", file=sys.stderr)
    if idx_warns:
        print(f"提示：{len(idx_warns)} 个同名块，接口按首个文件读取", file=sys.stderr)

    all_warns: list[str] = []
    for key, filename, builder in SHEETS:
        text, warns = builder(blocks, stats, export_root, fp, index, idx_warns)
        (out_dir / filename).write_text(text, encoding="utf-8", newline="\n")
        all_warns.extend(warns)
        print(f"  写出 {filename}（{len(text.splitlines())} 行，{len(warns)} 条缺口）")
    if detail:
        for p in write_details(out_dir):
            print(f"  写出 {p.name}")
    if all_warns:
        print(f"完成，但存在 {len(all_warns)} 条数据缺口/待核对项（见各页第 7 节）", file=sys.stderr)
        return 1
    print("完成：5 份确认单，无数据缺口")
    return 0


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="P0-0 取样：生成 5 份口径确认单")
    ap.add_argument("--in", dest="export_root", required=True, help="Openness 导出目录")
    ap.add_argument("--out", dest="out_dir", required=True, help="确认单输出目录")
    ap.add_argument("--detail", action="store_true", help="截断表的完整明细写 CSV")
    args = ap.parse_args(argv)
    return build(Path(args.export_root).resolve(), Path(args.out_dir).resolve(), args.detail)


if __name__ == "__main__":
    sys.exit(main())
