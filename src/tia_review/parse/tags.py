"""PLC 变量表解析（评估表 19/20）。

导出目录 `PLC tags/` 下每个 XML 是一张 `SW.Tags.PlcTagTable`；组目录
（01.M / 02.Cabinets / _SICAR_PlcTags/...）就是分组。这里只产出纯数据
`Project.tags`，不做分类/规范判定（判定在 rules/impl/T01）。

不静默：解析失败的 XML 由 project.py 的 xml_parse_failed 汇总；表名/变量名/
数据类型/地址缺失时保留空串，由规则计数并报缺口。
"""

from __future__ import annotations

from pathlib import Path

from .. import xmlio


def _group_of(path: Path, root: Path) -> str:
    try:
        parts = path.relative_to(root).parts
    except ValueError:
        return ""
    if "PLC tags" in parts:
        idx = parts.index("PLC tags")
        return "\\".join(parts[idx + 1:-1])
    return "\\".join(parts[:-1])


def parse_tags(root: str | Path) -> list[dict]:
    """遍历导出目录下所有 PlcTagTable，返回扁平变量列表（稳定排序）。"""
    base = Path(root)
    out: list[dict] = []
    for f in xmlio.walk_xml(base):
        try:
            doc = xmlio.load(f)
        except Exception:
            continue
        for table in xmlio.iter_local(doc, "SW.Tags.PlcTagTable"):
            table_name = xmlio.text(next(xmlio.iter_local(table, "Name"), None))
            group = _group_of(f, base)
            for tag in xmlio.iter_local(table, "SW.Tags.PlcTag"):
                name = xmlio.text(next(xmlio.iter_local(tag, "Name"), None))
                datatype = xmlio.text(next(xmlio.iter_local(tag, "DataTypeName"), None))
                address = xmlio.text(next(xmlio.iter_local(tag, "LogicalAddress"), None))
                comment_el = next(xmlio.iter_local(tag, "Comment"), None)
                comment = xmlio.text(comment_el) or xmlio.localized_text(comment_el)
                if not (name or datatype or address):
                    continue
                out.append({
                    "name": name,
                    "datatype": datatype,
                    "address": address,
                    "table": table_name,
                    "group": group,
                    "comment": comment,
                })
    out.sort(key=lambda t: (t["group"], t["table"], t["name"], t["address"]))
    return out
