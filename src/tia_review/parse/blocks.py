"""块外壳 + NetworkSource 分派（AGENTS.md §5.1，唯一分派点）。

分派只看 `NetworkSource` 下第一个子元素的**本地名**，不看 xmlns：
    FlgNet         → lad（本阶段未实现，记 W-未实现）
    StatementList  → stl（已实现）
    StructuredText → scl（A5 未实现）
    Graph          → graph（A4 未实现，块级，不进 networks）
    其它/空        → 空网络 + 记原因

本模块只产出 ir 对象；未实现的能力**必须**写进 `Network.unsupported_parts` 或
`Block.warnings`，不允许静默返回空。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator, Optional

from .. import xmlio
from ..ir import Block, Network
from . import graph as graph_mod
from . import lad as lad_mod
from . import scl as scl_mod
from . import stl as stl_mod

CODE_TAGS = ("SW.Blocks.FB", "SW.Blocks.FC", "SW.Blocks.OB")
TAG_TO_TYPE = {"SW.Blocks.FB": "FB", "SW.Blocks.FC": "FC", "SW.Blocks.OB": "OB"}


@dataclass
class BlockRef:
    path: Path
    group_path: str
    name: str
    number: str
    language: str
    tag: str


def _attr(root, name: str) -> str:
    for e in root:
        if xmlio.loc(e.tag) in CODE_TAGS:
            al = xmlio.first(e, "AttributeList")
            return xmlio.text(xmlio.first(al, name))
    return ""


def iter_code_blocks(export_root: str | Path) -> Iterator[BlockRef]:
    base = Path(export_root)
    for f in xmlio.walk_xml(export_root):
        try:
            root = xmlio.load(f)
        except Exception:
            continue
        blk = next((e for e in root if xmlio.loc(e.tag) in CODE_TAGS), None)
        if blk is None:
            continue
        al = xmlio.first(blk, "AttributeList")
        name = xmlio.text(xmlio.first(al, "Name"))
        if not name:
            continue
        try:
            rel = str(f.relative_to(base).parent)
        except ValueError:
            rel = ""
        group = rel.split("Program blocks", 1)[-1].lstrip("\\/") if "Program blocks" in rel else rel
        yield BlockRef(
            path=f,
            group_path=group,
            name=name,
            number=xmlio.text(xmlio.first(al, "Number")),
            language=xmlio.text(xmlio.first(al, "ProgrammingLanguage")),
            tag=xmlio.loc(blk.tag),
        )


def parse_networks(block_elem) -> tuple[list[Network], list[str]]:
    """遍历 CompileUnit，按本地名分派；返回 (networks, warnings)。"""
    nets: list[Network] = []
    warnings: list[str] = []
    for idx, cu in enumerate(xmlio.iter_local(block_elem, "SW.Blocks.CompileUnit"), 1):
        title = xmlio.localized_text(xmlio.first(cu, "ObjectList"))
        ns = next(iter(xmlio.iter_local(cu, "NetworkSource")), None)
        net = Network(index=idx, title=title, comment="", language="", statements=[])
        kids = [xmlio.loc(c.tag) for c in ns] if ns is not None else []
        if not kids:
            net.language = "EMPTY"
            warnings.append(f"W005:{idx}:empty-network")
            nets.append(net)
            continue
        tag = kids[0]
        if tag == "StatementList":
            sn = stl_mod.parse_statement_list(ns)
            net.language = "STL"
            net.statements = sn.statements
            net.unsupported_parts = dict(sn.unknown_mnemonics)
        elif tag == "FlgNet":
            ln = lad_mod.parse_network(next(iter(xmlio.children(ns))))
            net.language = "LAD"
            net.statements = ln.statements
            net.calls = ln.calls
            net.reads = ln.reads
            net.writes = ln.writes
            net.unsupported_parts = dict(ln.unsupported_parts)
            net.facts = dict(ln.facts)
        elif tag == "StructuredText":
            sc = scl_mod.parse_structured_text(next(iter(xmlio.children(ns))))
            net.language = "SCL"
            net.statements = sc.statements
            net.unsupported_parts = dict(sc.unknown)
            if not sc.statements:
                warnings.append(f"W006:{idx}:SOURCE_NOT_EXPORTED")
        elif tag == "Graph":
            net.language = "GRAPH"
            net.unsupported_parts = {"(graph-parser-not-implemented)": 1}
            warnings.append(f"W004:{idx}:graph-parser-not-implemented")
        else:
            net.language = "?"
            net.unsupported_parts = {tag: 1}
            warnings.append(f"W015:{idx}:{tag}")
        nets.append(net)
    return nets, warnings


def parse_block(ref: BlockRef) -> Optional[Block]:
    try:
        root = xmlio.load(ref.path)
    except Exception:
        return None
    blk = next((e for e in root if xmlio.loc(e.tag) in CODE_TAGS), None)
    if blk is None:
        return None
    nets, warns = parse_networks(blk)
    source = None
    if any(n.language == "SCL" for n in nets):
        parts = [n.statements for n in nets if n.statements]
        if parts:
            source = "\n".join("\n".join(p) for p in parts)
        else:
            warns.append("W006:SOURCE_NOT_EXPORTED")
            source = None
    graph_obj = None
    g_elem = next(iter(xmlio.iter_local(blk, "Graph")), None)
    if g_elem is not None:
        try:
            graph_obj = graph_mod.parse_graph(g_elem)
            for w in graph_mod.validate(graph_obj):
                warns.append(f"W-GRAPH:{w}")
        except Exception as exc:
            warns.append(f"W-GRAPH-PARSE-FAIL:{type(exc).__name__}: {exc}")
    return Block(
        name=ref.name,
        number=int(ref.number) if ref.number.isdigit() else 0,
        block_type=TAG_TO_TYPE.get(ref.tag, "?"),
        language=ref.language or "?",
        is_safety=ref.language.upper().startswith("F_"),
        group_path=ref.group_path,
        interface={},
        networks=nets,
        graph=graph_obj,
        source=source,
        warnings=warns,
    )


