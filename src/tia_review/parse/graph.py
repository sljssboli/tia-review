"""GRAPH/SFC 解析：步 / 转换 / 分支 / 连接 + 五条校验（AGENTS.md §5.5）。

实测结构（10 个块）：
    Graph/Sequence/Steps/Step[@Number,@Name,@Init,@MaximumStepTime,@WarningTime,@IsMissing]
        Step/Actions/Action[@Qualifier,@Event,@Interlock] → Token/@Text
        Step/Supervisions/Supervision/FlgNet    ← 复用 lad
        Step/Interlocks/Interlock/FlgNet        ← 复用 lad
    Sequence/Transitions/Transition[...]/FlgNet
    Sequence/Branches/Branch[@Number,@Type,@Cardinality]
    Sequence/Connections/Connection/{NodeFrom,NodeTo}/{StepRef|TransitionRef|BranchRef|EndConnection} + LinkType

校验码：W010 端点无法解析 / W011 孤立步 / W012 分支配对失败 / W013 步→步直连 / W014 未知限定符
"""

from __future__ import annotations

import collections
from typing import Optional

from .. import xmlio
from ..ir import GAction, GBranch, GEdge, GStep, GTransition, Graph
from . import lad as lad_mod

KIND = {"StepRef": "step", "TransitionRef": "transition", "BranchRef": "branch"}
BRANCH_PAIRS = {"SimBegin": "SimEnd", "AltBegin": "AltEnd"}
MAX_COND = 400


def _cond(flg_elem) -> Optional[str]:
    """转换条件：复用 lad，取语句的右侧表达式；空则 None。"""
    if flg_elem is None:
        return None
    net = lad_mod.parse_network(flg_elem)
    parts = []
    for s in net.statements:
        if s.startswith("//"):
            continue
        s = s.strip().rstrip(";")
        if ":=" in s:
            s = s.split(":=", 1)[1].strip()
        if s.upper().startswith("IF "):
            s = s[3:]
        parts.append(s)
    if not parts:
        return None
    txt = " AND ".join(parts)
    return txt if len(txt) <= MAX_COND else txt[:MAX_COND] + " …"


def _actions(step_elem) -> list[GAction]:
    # 坑：动作文本在 `Token/@Text` 属性上，不是元素文本（`xmlio.text` 会读成空，
    # 导致 403 步全部“无动作”，G02/G03 无从判定）。断言见 tests/test_graph_actions.py。
    out: list[GAction] = []
    acts = next(iter(xmlio.children(step_elem, "Actions")), None)
    for a in xmlio.children(acts, "Action"):
        toks = [xmlio.attr(t, "Text") or "" for t in xmlio.children(a, "Token")]
        text = "".join(toks).strip()
        if not text:
            continue
        q = xmlio.attr(a, "Qualifier", "") or ""
        if q not in ("", "N", "S", "R", "D", "L", "ON", "OFF", "CD", "CR", "CS", "CU", "TD", "TF", "TL", "TR"):
            q = q  # 保留，validate 记 W014
        out.append(GAction(
            qualifier=q,
            event=xmlio.attr(a, "Event"),
            interlock=(xmlio.attr(a, "Interlock", "") or "").lower() == "true",
            text=text,
        ))
    return out


def _conditions(step_elem, container: str, item: str) -> list[str]:
    box = next(iter(xmlio.children(step_elem, container)), None)
    out = []
    for e in xmlio.children(box, item):
        c = _cond(next(iter(xmlio.iter_local(e, "FlgNet")), None))
        if c:
            out.append(c)
    return out


def parse_graph(g_elem) -> Graph:
    g = Graph()
    for s in xmlio.iter_local(g_elem, "Step"):
        g.steps.append(GStep(
            number=int(xmlio.attr(s, "Number", "0") or 0),
            name=xmlio.attr(s, "Name", "") or "",
            init=(xmlio.attr(s, "Init", "") or "").lower() == "true",
            max_time=xmlio.attr(s, "MaximumStepTime"),
            warn_time=xmlio.attr(s, "WarningTime"),
            actions=_actions(s),
            supervisions=_conditions(s, "Supervisions", "Supervision"),
            interlocks=_conditions(s, "Interlocks", "Interlock"),
            comment=xmlio.localized_text(xmlio.first(s, "Comment")),
        ))
    for t in xmlio.iter_local(g_elem, "Transition"):
        g.transitions.append(GTransition(
            number=int(xmlio.attr(t, "Number", "0") or 0),
            name=xmlio.attr(t, "Name", "") or "",
            is_missing=(xmlio.attr(t, "IsMissing", "") or "").lower() == "true",
            language=xmlio.attr(t, "ProgrammingLanguage", "") or "",
            condition=_cond(next(iter(xmlio.iter_local(t, "FlgNet")), None)),
        ))
    for b in xmlio.iter_local(g_elem, "Branch"):
        g.branches.append(GBranch(
            number=int(xmlio.attr(b, "Number", "0") or 0),
            type=xmlio.attr(b, "Type", "") or "",
            cardinality=int(xmlio.attr(b, "Cardinality", "0") or 0),
        ))
    for c in xmlio.iter_local(g_elem, "Connection"):
        nf = next(iter(xmlio.children(c, "NodeFrom")), None)
        nt = next(iter(xmlio.children(c, "NodeTo")), None)
        src = _endpoint(nf)
        dst = _endpoint(nt)
        if src is None or dst is None:
            continue
        g.edges.append(GEdge(src_kind=src[0], src_no=src[1],
                             dst_kind=dst[0], dst_no=dst[1],
                             link=xmlio.text(xmlio.first(c, "LinkType")) or "Direct"))
    return g


def _endpoint(node_elem) -> Optional[tuple[str, int]]:
    if node_elem is None:
        return None
    for c in node_elem:
        k = KIND.get(xmlio.loc(c.tag))
        if k:
            return k, int(xmlio.attr(c, "Number", "0") or 0)
        if xmlio.loc(c.tag) == "EndConnection":
            return ("end", 0)
    return None


def validate(g: Graph) -> list[str]:
    """五条校验；返回 W010–W014 形式的问题串（空 = 通过）。"""
    out: list[str] = []
    steps = {s.number for s in g.steps}
    trans = {t.number for t in g.transitions}
    brs = {b.number for b in g.branches}
    pools = {"step": steps, "transition": trans, "branch": brs, "end": {0}}

    # W010 端点
    for e in g.edges:
        if e.src_no not in pools.get(e.src_kind, set()):
            out.append(f"W010:src {e.src_kind}#{e.src_no}")
        if e.dst_no not in pools.get(e.dst_kind, set()):
            out.append(f"W010:dst {e.dst_kind}#{e.dst_no}")

    # W013 步→步
    for e in g.edges:
        if e.src_kind == "step" and e.dst_kind == "step":
            out.append(f"W013:step#{e.src_no}->step#{e.dst_no}")

    # W012 分支配对
    begin = collections.defaultdict(list)
    end = collections.defaultdict(list)
    for b in g.branches:
        for k, v in BRANCH_PAIRS.items():
            if b.type == k:
                begin[k].append(b)
            elif b.type == v:
                end[v].append(b)
    for k, v in BRANCH_PAIRS.items():
        # 实测：很多块只有 Begin、没有 End（合并点隐式），此时不做配对判定
        if not begin[k] and not end[v]:
            continue
        if not end[v]:
            continue
        if len(begin[k]) != len(end[v]):
            out.append(f"W012:{k}={len(begin[k])} vs {v}={len(end[v])}")
        else:
            for a, b in zip(sorted(begin[k], key=lambda x: x.number),
                            sorted(end[v], key=lambda x: x.number)):
                if a.cardinality != b.cardinality:
                    out.append(f"W012:{k}#{a.number} card {a.cardinality} vs {v}#{b.number} card {b.cardinality}")

    # W011 可达性：step -> transition -> step
    adj = collections.defaultdict(list)
    for e in g.edges:
        adj[(e.src_kind, e.src_no)].append((e.dst_kind, e.dst_no))
    inits = [s.number for s in g.steps if s.init]
    if not inits:
        out.append("W011:no-init-step")
    else:
        seen_steps, queue = set(), [("step", inits[0])]
        while queue:
            node = queue.pop(0)
            for nxt in adj.get(node, []):
                if nxt[0] == "step":
                    if nxt in seen_steps:
                        continue
                    seen_steps.add(nxt)
                queue.append(nxt)
        reached = {n for _, n in seen_steps} | {inits[0]}
        unreached = sorted(steps - reached)
        if unreached:
            out.append(f"W011:unreached={unreached}")

    # W014 未知限定符
    for s in g.steps:
        for a in s.actions:
            if a.qualifier and a.qualifier not in (
                    "N", "S", "R", "D", "L", "ON", "OFF", "CD", "CR", "CS", "CU", "TD", "TF", "TL", "TR"):
                out.append(f"W014:step#{s.number}:{a.qualifier}")
    return out


def describe(g: Graph, limit: int = 40) -> str:
    """文本版小图（人工核对用）。"""
    lines = []
    init = next((s.number for s in g.steps if s.init), None)
    lines.append(f"步 {len(g.steps)} / 转换 {len(g.transitions)} / 分支 {len(g.branches)} / 边 {len(g.edges)}"
                 f" / 初始步 {init}")
    tmap = {t.number: t for t in g.transitions}
    for e in g.edges[:limit]:
        arrow = "⇒" if e.link == "Jump" else "→"
        label = ""
        if e.dst_kind == "transition":
            cond = tmap.get(e.dst_no)
            if cond and cond.condition:
                label = f" [{cond.condition[:60]}]"
        lines.append(f"  {e.src_kind}#{e.src_no} {arrow} {e.dst_kind}#{e.dst_no}{label}")
    if len(g.edges) > limit:
        lines.append(f"  … 共 {len(g.edges)} 条边")
    return "\n".join(lines)
