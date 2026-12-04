"""Minimal .xlsx workbook reader/writer using only the standard library.

只服务于项目信息表格模板：多工作表、字符串/数字单元格即可，不处理样式、
公式、合并单元格或图表。写出用 inline string，Excel/WPS/LibreOffice 都能打开；
读回时兼容 Excel 保存后产生的 sharedStrings、t="str" 与纯数字单元格。
"""

from __future__ import annotations

import io
import math
import re
import zipfile
from typing import Iterable
from xml.etree import ElementTree as ET

MAIN_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CONTENT_TYPES_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
XLSX_MIME = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
)

_ILLEGAL_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
MAX_ENTRY_BYTES = 32 * 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _clean_text(value: object) -> str:
    text = "" if value is None else str(value)
    return "".join(
        char for char in text
        if char in "\t\n\r" or ord(char) >= 0x20)


def _xml_text(value: object) -> str:
    text = _clean_text(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _sheet_name(name: str, used: set[str]) -> str:
    base = _ILLEGAL_SHEET_CHARS.sub("_", (_clean_text(name) or "Sheet").strip()) or "Sheet"
    base = base[:31]
    candidate = base
    index = 2
    while candidate.casefold() in used:
        suffix = f"_{index}"
        candidate = base[: 31 - len(suffix)] + suffix
        index += 1
    used.add(candidate.casefold())
    return candidate


def _column_letter(index: int) -> str:
    """0 -> A, 25 -> Z, 26 -> AA."""
    letters = ""
    value = index + 1
    while value:
        value, remainder = divmod(value - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def _column_index(letters: str) -> int:
    value = 0
    for char in letters:
        if not char.isalpha():
            break
        value = value * 26 + (ord(char.upper()) - 64)
    return value - 1


def _cell_xml(ref: str, value: object) -> str:
    if isinstance(value, bool):
        return f'<c r="{ref}" t="b"><v>{1 if value else 0}</v></c>'
    if isinstance(value, float) and not math.isfinite(value):
        value = str(value)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f'<c r="{ref}"><v>{value}</v></c>'
    text = "" if value is None else str(value)
    if not text:
        return ""
    return (
        f'<c r="{ref}" t="inlineStr"><is>'
        f'<t xml:space="preserve">{_xml_text(text)}</t></is></c>'
    )


def write_workbook(sheets: Iterable[tuple[str, list[list[object]]]]) -> bytes:
    """把 [(工作表名, 二维表)] 写成 .xlsx 字节流。"""
    prepared: list[tuple[str, list[list[object]]]] = []
    used: set[str] = set()
    for name, rows in sheets:
        prepared.append((_sheet_name(name, used), list(rows or [])))
    if not prepared:
        raise ValueError("工作簿至少需要一个工作表")

    content_types = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        f'<Types xmlns="{CONTENT_TYPES_NS}">',
        '<Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
        '<Default Extension="xml" ContentType="application/xml"/>',
        '<Override PartName="/xl/workbook.xml" ContentType="application/'
        'vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>',
        '<Override PartName="/xl/styles.xml" ContentType="application/'
        'vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>',
    ]
    for index in range(1, len(prepared) + 1):
        content_types.append(
            f'<Override PartName="/xl/worksheets/sheet{index}.xml" '
            'ContentType="application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.worksheet+xml"/>')
    content_types.append("</Types>")

    workbook = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        f'<workbook xmlns="{MAIN_NS}" xmlns:r="{REL_NS}">',
        "<sheets>",
    ]
    rels = [
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
        f'<Relationships xmlns="{PKG_REL_NS}">',
    ]
    for index, (name, _rows) in enumerate(prepared, 1):
        workbook.append(
            f'<sheet name="{_xml_text(name)}" sheetId="{index}" r:id="rId{index}"/>')
        rels.append(
            f'<Relationship Id="rId{index}" Type="{REL_NS}/worksheet" '
            f'Target="worksheets/sheet{index}.xml"/>')
    style_id = len(prepared) + 1
    rels.append(
        f'<Relationship Id="rId{style_id}" Type="{REL_NS}/styles" '
        'Target="styles.xml"/>')
    workbook.extend(["</sheets>", "</workbook>"])
    rels.append("</Relationships>")

    styles = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<styleSheet xmlns="{MAIN_NS}">'
        '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="2"><fill><patternFill patternType="none"/></fill>'
        '<fill><patternFill patternType="gray125"/></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/>'
        "</border></borders>"
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" '
        'borderId="0"/></cellStyleXfs>'
        '<cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" '
        'xfId="0"/></cellXfs>'
        '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/>'
        "</cellStyles>"
        "</styleSheet>"
    )

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "[Content_Types].xml",
            "\n".join(content_types).encode("utf-8"))
        archive.writestr(
            "_rels/.rels",
            (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                f'<Relationships xmlns="{PKG_REL_NS}">'
                f'<Relationship Id="rId1" Type="{REL_NS}/officeDocument" '
                'Target="xl/workbook.xml"/></Relationships>'
            ).encode("utf-8"))
        archive.writestr(
            "xl/workbook.xml", "\n".join(workbook).encode("utf-8"))
        archive.writestr(
            "xl/_rels/workbook.xml.rels", "\n".join(rels).encode("utf-8"))
        archive.writestr("xl/styles.xml", styles.encode("utf-8"))
        for index, (_name, rows) in enumerate(prepared, 1):
            lines = [
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
                f'<worksheet xmlns="{MAIN_NS}">',
                '<sheetViews><sheetView workbookViewId="0"/></sheetViews>',
                "<sheetData>",
            ]
            for row_index, row in enumerate(rows, 1):
                cells = []
                for column_index, value in enumerate(row or []):
                    ref = f"{_column_letter(column_index)}{row_index}"
                    cells.append(_cell_xml(ref, value))
                lines.append(
                    f'<row r="{row_index}">' + "".join(cells) + "</row>")
            lines.extend(["</sheetData>", "</worksheet>"])
            archive.writestr(
                f"xl/worksheets/sheet{index}.xml",
                "\n".join(lines).encode("utf-8"))
    return buffer.getvalue()


def _shared_strings(archive: zipfile.ZipFile) -> list[str]:
    try:
        raw = archive.read("xl/sharedStrings.xml")
    except KeyError:
        return []
    root = ET.fromstring(raw)
    values: list[str] = []
    for item in root:
        if _local(item.tag) != "si":
            continue
        texts = [node.text or "" for node in item.iter() if _local(node.tag) == "t"]
        values.append("".join(texts))
    return values


def _relationship_targets(archive: zipfile.ZipFile) -> dict[str, str]:
    try:
        raw = archive.read("xl/_rels/workbook.xml.rels")
    except KeyError:
        return {}
    root = ET.fromstring(raw)
    return {
        node.get("Id", ""): node.get("Target", "")
        for node in root
        if _local(node.tag) == "Relationship"
    }


def _cell_value(cell: ET.Element, shared: list[str]) -> str:
    cell_type = cell.get("t", "")
    if cell_type == "s":
        index_text = next(
            (node.text for node in cell if _local(node.tag) == "v"), "")
        try:
            return shared[int(index_text or "0")]
        except (ValueError, IndexError):
            return ""
    if cell_type == "inlineStr":
        texts = [node.text or "" for node in cell.iter() if _local(node.tag) == "t"]
        return "".join(texts)
    value_node = next((node for node in cell if _local(node.tag) == "v"), None)
    text = "" if value_node is None else (value_node.text or "")
    if cell_type == "b":
        return "TRUE" if text.strip() == "1" else "FALSE"
    return text


def _parse_sheet(raw: bytes, shared: list[str]) -> list[list[str]]:
    root = ET.fromstring(raw)
    rows: list[list[str]] = []
    sheet_data = next(
        (node for node in root.iter() if _local(node.tag) == "sheetData"), None)
    if sheet_data is None:
        return rows
    for row in sheet_data:
        if _local(row.tag) != "row":
            continue
        values: list[str] = []
        position = 0
        for cell in row:
            if _local(cell.tag) != "c":
                continue
            ref = cell.get("r", "")
            if ref:
                position = _column_index(ref)
            while len(values) < position:
                values.append("")
            values.append(_cell_value(cell, shared))
            position += 1
        while values and values[-1] == "":
            values.pop()
        rows.append(values)
    return rows


def read_workbook(data: bytes) -> dict[str, list[list[str]]]:
    """读取 .xlsx，返回 {工作表名: 行列表}（单元格统一转字符串）。

    对损坏压缩包、非法 XML、异常解压体积统一抛 ValueError，调用方无需
    处理 zipfile/ElementTree 的内部异常。
    """
    if not isinstance(data, (bytes, bytearray)):
        raise ValueError("xlsx 内容必须是字节流")
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, OSError) as exc:
        raise ValueError("不是有效的 xlsx 压缩包") from exc
    try:
        with archive:
            entries = archive.infolist()
            if sum(entry.file_size for entry in entries) > MAX_TOTAL_BYTES:
                raise ValueError("xlsx 解压后体积过大，已拒绝读取")
            if any(entry.file_size > MAX_ENTRY_BYTES for entry in entries):
                raise ValueError("xlsx 中存在超大工作表，已拒绝读取")
            shared = _shared_strings(archive)
            targets = _relationship_targets(archive)
            try:
                raw = archive.read("xl/workbook.xml")
            except KeyError as exc:
                raise ValueError("不是有效的 xlsx：缺少 xl/workbook.xml") from exc
            root = ET.fromstring(raw)
            sheets = [
                node for node in root.iter() if _local(node.tag) == "sheet"
            ]
            workbook: dict[str, list[list[str]]] = {}
            for index, sheet in enumerate(sheets, 1):
                name = sheet.get("name", f"Sheet{index}")
                rel_id = sheet.get(f"{{{REL_NS}}}id", "")
                target = targets.get(rel_id, "")
                if not target:
                    target = f"worksheets/sheet{index}.xml"
                path = target.lstrip("/")
                if not path.startswith("xl/"):
                    path = "xl/" + path
                try:
                    raw_sheet = archive.read(path)
                except KeyError:
                    continue
                workbook[name] = _parse_sheet(raw_sheet, shared)
            return workbook
    except (ET.ParseError, zipfile.BadZipFile) as exc:
        raise ValueError(f"xlsx 内容损坏：{exc}") from exc
    except ValueError:
        raise
    except (KeyError, IndexError, RuntimeError) as exc:
        raise ValueError(f"xlsx 结构不完整：{exc}") from exc
