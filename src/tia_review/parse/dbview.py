"""数据块（DB）定点读取 —— 只做 R01/R02 需要的事，不做全量成员台账。

两个实测坑（见 AGENTS.md §8）：
  坑 24：保持属性是 `Member/@Remanence`（`Retain` / `SetInIDB` / 缺失），不是 BooleanAttribute
  坑 25：实例 DB 的根标签是 `SW.Blocks.InstanceDB`，块名/块号/类型在 `AttributeList` 里
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator, Optional

from .. import xmlio

DB_TAGS = ("SW.Blocks.GlobalDB", "SW.Blocks.InstanceDB")
REMAIN_RETAIN = "Retain"


@dataclass
class DbMember:
    section: str
    name: str
    datatype: str
    remanence: str  # "Retain" | "SetInIDB" | "(none)"

    @property
    def retained(self) -> bool:
        return self.remanence == REMAIN_RETAIN


@dataclass
class DbInfo:
    name: str
    number: str
    tag: str  # SW.Blocks.GlobalDB | SW.Blocks.InstanceDB
    instance_of_type: str
    path: str
    assigned_prodiag: str = ""
    members: list[DbMember] = field(default_factory=list)

    def top(self, name: str) -> Optional[DbMember]:
        for m in self.members:
            if m.name == name:
                return m
        return None

    def names(self) -> list[str]:
        return [m.name for m in self.members]


def _block_elem(root):
    for e in root:
        if xmlio.loc(e.tag) in DB_TAGS:
            return e
    return None


def parse_db(root, path: str = "") -> Optional[DbInfo]:
    """解析一个 DB XML；不是 DB 返回 None。"""
    elem = _block_elem(root)
    if elem is None:
        return None
    al = xmlio.first(elem, "AttributeList")
    name = xmlio.text(xmlio.first(al, "Name"))
    if not name:
        return None
    members: list[DbMember] = []
    for sec in xmlio.iter_local(elem, "Section"):
        sname = xmlio.attr(sec, "Name", "") or ""
        for m in xmlio.children(sec):
            if xmlio.loc(m.tag) != "Member":
                continue
            members.append(
                DbMember(
                    section=sname,
                    name=xmlio.attr(m, "Name", "") or "",
                    datatype=xmlio.attr(m, "Datatype", "") or "",
                    remanence=(xmlio.attr(m, "Remanence", "") or "(none)"),
                )
            )
    return DbInfo(
        name=name,
        number=xmlio.text(xmlio.first(al, "Number")),
        tag=xmlio.loc(elem.tag),
        instance_of_type=xmlio.text(xmlio.first(al, "InstanceOfType")),
        path=path,
        assigned_prodiag=xmlio.text(xmlio.first(al, "AssignedProDiagFB")),
        members=members,
    )


def iter_dbs(export_root: str | Path) -> Iterator[DbInfo]:
    """遍历导出目录下的所有 DB（全局 + 实例），按路径排序保证确定性。"""
    for f in xmlio.walk_xml(export_root):
        try:
            root = xmlio.load(f)
        except Exception:
            continue
        info = parse_db(root, str(f))
        if info is not None:
            yield info
