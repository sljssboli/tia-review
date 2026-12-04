"""把确认用的项目信息在 JSON 与 Excel 表格模板之间转换。

表格是给工程师二次编辑用的：每个对象一张工作表，设备表按“阀岛 → 阀片/传感器 →
气缸”的父子链路排序，并附只读的“所属层级/链路”列，便于在 Excel 里直接看链路。
导入时以明细行为准重算数量（counts、安全区设备数、工位数量、下级数量），
若表里手填的值与明细不一致，只在 notes 里提示，不静默采用。
"""

from __future__ import annotations

import copy
import json

from . import xlsx
from .projectinfo import (
    CHILD_COUNTS,
    DEVICE_LEVEL,
    DEVICE_TYPES,
    IO_DIRECTIONS,
    empty_info,
    normalize,
)

PROJECT_SHEET = "工程信息"
ZONE_SHEET = "安全区"
STATION_SHEET = "工位"
DEVICE_SHEET = "设备"
IO_SHEET = "IO点位"
COLLISION_SHEET = "干涉区"
PN_SHEET = "PN对端"
HELP_SHEET = "说明"

PROJECT_HEADER = ["字段", "值", "说明"]
ZONE_HEADER = ["区号", "名称", "相邻区号", "现场设备数量", "设备清单"]
STATION_HEADER = [
    "工位编号", "所属安全区", "OPMODE", "程序块号基址", "别名", "工位类型",
    "机器人数量", "驱动器数量", "阀岛数量", "传感器数量", "阀片数量", "气缸数量",
]
DEVICE_HEADER = [
    "设备ID", "类型", "所属工位", "所属安全区", "父设备ID", "所属层级", "链路",
    "对应PLC块名", "ProDiag绑定名", "硬件标识符", "槽位号", "通道",
    "安全输出", "下级-传感器数", "下级-阀片数", "下级-气缸数",
]
IO_HEADER = ["设备ID", "方向", "地址", "信号名", "说明"]
COLLISION_HEADER = ["机器人", "干涉区号", "对手机器人", "备注"]
PN_HEADER = ["对端PLC编号", "对端PLC名称", "接收字节", "发送字节",
             "RCVDP_DDP_ID", "SENDDP_DDP_ID"]

PROJECT_KEYS = [
    ("schema", "schema 版本", ""),
    ("revision", "版本号", ""),
    ("confirmed_by", "确认工程师", ""),
    ("profile", "项目 profile", "auto / none / RF / UB …"),
    ("plc.name", "PLC 名称", ""),
    ("plc.number", "PLC 编号", ""),
    ("plc.tia_version", "TIA 版本", ""),
    ("opmodes.count", "OPMODE 数量", ""),
    ("opmodes.panels", "OPMODE 面板清单", "JSON 对象，例如 {\"01\":[1,2]}"),
    ("reserved.allSlideDoorOk", "现场使用滑门安全信号", "true / false"),
    ("reserved.robotSafetyOutputs", "现场使用机器人安全输出", "true / false"),
    ("fdi_module.type", "安全 F-DI 从站类型", "例如 ET200SP"),
    ("fdi_module.channels_per_module", "每模块通道数", ""),
]

_HELP_ROWS = [
    ["工作表", "用途 / 规则"],
    ["工程信息", "键值行；PLC、OPMODE、FDI 与现场开关。数量列由明细自动重算。"],
    ["安全区", "区号两位数字；相邻区号必须双向登记；设备清单列只读，由设备表生成。"],
    ["工位", "工位编号、所属安全区、OPMODE、块号基址；站内数量由设备表自动重算。"],
    ["设备", "一行一个设备。父设备ID 表达链路：传感器/阀片→阀岛，气缸→阀片。"],
    ["设备-层级/链路", "只读列，导入时忽略；用于在 Excel 里确认父子链路是否正确。"],
    ["IO点位", "机器人/阀岛/变频器等点位：方向 DI/DO/AI/AO，地址如 %I0.0。"],
    ["干涉区", "机器人与对手机器人的干涉区编号；用于 R14 一对一核查。"],
    ["PN对端", "跨 PLC 安全交换的收发字节与 DP_DP_ID。"],
    ["", "只读列（层级/链路/设备清单/备注）可留空；不要修改表头名称。"],
    ["", "导入后仍需在网页确认并保存，未确认的表格不会用于静态检查。"],
]


def _text(value: object) -> str:
    return "" if value is None else str(value).strip()


def _csv_list(values: object) -> str:
    if not isinstance(values, (list, tuple)):
        return _text(values)
    return ",".join(_text(item) for item in values if _text(item))


def _int_or_text(value: object) -> object:
    if isinstance(value, bool) or value is None:
        return ""
    if isinstance(value, int):
        return value
    return _text(value)


def _depth(device: dict, by_id: dict[str, dict]) -> int:
    depth = 0
    seen: set[str] = set()
    current = device
    while isinstance(current, dict) and current.get("parent"):
        parent_id = str(current["parent"])
        if parent_id in seen or parent_id not in by_id:
            break
        seen.add(parent_id)
        current = by_id[parent_id]
        depth += 1
    return depth


def _chain(device: dict, by_id: dict[str, dict]) -> str:
    names: list[str] = []
    seen: set[str] = set()
    current: dict | None = device
    while isinstance(current, dict):
        device_id = _text(current.get("id"))
        if not device_id or device_id in seen:
            break
        seen.add(device_id)
        names.append(device_id)
        parent_id = _text(current.get("parent"))
        current = by_id.get(parent_id) if parent_id else None
    return " > ".join(reversed(names))


def _ordered_devices(info: dict) -> list[dict]:
    devices = [device for device in info.get("devices") or []]
    by_id = {_text(device.get("id")): device for device in devices}
    return sorted(
        devices,
        key=lambda device: (
            _text(device.get("station")),
            _text(device.get("zone")),
            _depth(device, by_id),
            DEVICE_LEVEL.get(device.get("type", ""), 0),
            _text(device.get("id")),
        ),
    )


def device_rows(info: dict) -> list[list[object]]:
    info = normalize(copy.deepcopy(info))
    by_id = {_text(device.get("id")): device for device in info.get("devices") or []}
    rows: list[list[object]] = [list(DEVICE_HEADER)]
    for device in _ordered_devices(info):
        children = device.get("expected_children") or {}
        rows.append([
            _text(device.get("id")),
            _text(device.get("type")),
            _text(device.get("station")),
            _text(device.get("zone")),
            _text(device.get("parent")),
            DEVICE_LEVEL.get(device.get("type", ""), 0) or "",
            _chain(device, by_id),
            _text(device.get("block")),
            _text(device.get("prodiag")),
            _text(device.get("hw_id")),
            _int_or_text(device.get("slot")),
            _text(device.get("channel")),
            _csv_list(device.get("safety_outputs")),
            _int_or_text(children.get("sensors")) if device.get("type") == "valve_island" else "",
            _int_or_text(children.get("valve_pieces")) if device.get("type") == "valve_island" else "",
            _int_or_text(children.get("cylinders")) if device.get("type") == "valve_piece" else "",
        ])
    return rows


def tables_from_info(info: dict) -> list[tuple[str, list[list[object]]]]:
    info = normalize(copy.deepcopy(info))
    project_rows: list[list[object]] = [list(PROJECT_HEADER)]
    values = {
        "schema": info.get("schema", 1),
        "revision": info.get("revision", 1),
        "confirmed_by": info.get("confirmed_by", ""),
        "profile": info.get("profile", ""),
        "plc.name": (info.get("plc") or {}).get("name", ""),
        "plc.number": (info.get("plc") or {}).get("number", ""),
        "plc.tia_version": (info.get("plc") or {}).get("tia_version", ""),
        "opmodes.count": (info.get("opmodes") or {}).get("count", ""),
        "opmodes.panels": json.dumps(
            (info.get("opmodes") or {}).get("panels") or {}, ensure_ascii=False),
        "reserved.allSlideDoorOk": bool(
            (info.get("reserved") or {}).get("allSlideDoorOk")),
        "reserved.robotSafetyOutputs": bool(
            (info.get("reserved") or {}).get("robotSafetyOutputs")),
        "fdi_module.type": (info.get("fdi_module") or {}).get("type", ""),
        "fdi_module.channels_per_module": (
            info.get("fdi_module") or {}).get("channels_per_module", ""),
    }
    for key, label, note in PROJECT_KEYS:
        value = values.get(key, "")
        if isinstance(value, bool):
            value = "true" if value else "false"
        project_rows.append([key, value, note])

    zone_rows: list[list[object]] = [list(ZONE_HEADER)]
    for zone in info.get("zones") or []:
        zone_rows.append([
            _text(zone.get("id")),
            _text(zone.get("name")),
            _csv_list(zone.get("adjacent")),
            _int_or_text(zone.get("expected_device_count")),
            _csv_list(zone.get("devices")),
        ])

    station_rows: list[list[object]] = [list(STATION_HEADER)]
    for station in info.get("stations") or []:
        counts = station.get("expected_counts") or {}
        station_rows.append([
            _text(station.get("code")),
            _text(station.get("zone")),
            _text(station.get("opmode")),
            _int_or_text(station.get("block_base")),
            _csv_list(station.get("aliases")),
            _text(station.get("kind")),
            _int_or_text(counts.get("robots")),
            _int_or_text(counts.get("drivers")),
            _int_or_text(counts.get("valve_islands")),
            _int_or_text(counts.get("sensors")),
            _int_or_text(counts.get("valve_pieces")),
            _int_or_text(counts.get("cylinders")),
        ])

    io_rows: list[list[object]] = [list(IO_HEADER)]
    for point in info.get("io_points") or []:
        io_rows.append([
            _text(point.get("device")),
            _text(point.get("direction")).upper(),
            _text(point.get("address")),
            _text(point.get("signal")),
            _text(point.get("description")),
        ])

    collision_rows: list[list[object]] = [list(COLLISION_HEADER)]
    for zone in info.get("collision_zones") or []:
        collision_rows.append([
            _text(zone.get("robot")),
            _int_or_text(zone.get("zone")),
            _text(zone.get("peer_robot")),
            _text(zone.get("note")),
        ])

    pn_rows: list[list[object]] = [list(PN_HEADER)]
    for pair in info.get("pn_pairs") or []:
        dp_id = pair.get("dp_id") or {}
        pn_rows.append([
            _int_or_text(pair.get("peer_plc")),
            _text(pair.get("peer_name")),
            _csv_list(pair.get("recv_bytes")),
            _csv_list(pair.get("send_bytes")),
            _int_or_text(dp_id.get("recv")),
            _int_or_text(dp_id.get("send")),
        ])

    return [
        (PROJECT_SHEET, project_rows),
        (ZONE_SHEET, zone_rows),
        (STATION_SHEET, station_rows),
        (DEVICE_SHEET, device_rows(info)),
        (IO_SHEET, io_rows),
        (COLLISION_SHEET, collision_rows),
        (PN_SHEET, pn_rows),
        (HELP_SHEET, [list(row) for row in _HELP_ROWS]),
    ]


def workbook_bytes(info: dict) -> bytes:
    return xlsx.write_workbook(tables_from_info(info))


REQUIRED_HEADERS = {
    PROJECT_SHEET: ["字段", "值"],
    ZONE_SHEET: ["区号", "名称"],
    STATION_SHEET: ["工位编号", "所属安全区", "OPMODE", "程序块号基址", "工位类型"],
    DEVICE_SHEET: ["设备ID", "类型", "所属安全区"],
    IO_SHEET: ["设备ID", "方向", "地址", "信号名"],
    COLLISION_SHEET: ["机器人", "干涉区号"],
    PN_SHEET: ["对端PLC编号", "对端PLC名称"],
}


def _records(rows: list[list[str]], sheet: str = "") -> list[dict[str, str]]:
    clean = [[_text(cell) for cell in row] for row in rows or []
             if any(_text(cell) for cell in row)]
    if not clean:
        return []
    header = [cell.strip() for cell in clean[0]]
    named = [name for name in header if name]
    duplicated = sorted({name for name in named if named.count(name) > 1})
    if duplicated:
        raise ValueError(f"工作表“{sheet}”表头重复：{'、'.join(duplicated)}")
    missing = [name for name in REQUIRED_HEADERS.get(sheet, []) if name not in header]
    if missing:
        raise ValueError(f"工作表“{sheet}”缺少列：{'、'.join(missing)}")
    records: list[dict[str, str]] = []
    for row in clean[1:]:
        records.append({
            header[index]: (row[index] if index < len(row) else "")
            for index in range(len(header))
        })
    return records


def _sheet(tables: dict[str, list[list[str]]], name: str) -> list[list[str]]:
    for key, rows in tables.items():
        if key.strip() == name:
            return rows
    return []


def _as_int(value: object, label: str, notes: list[str], default: int = 0) -> int:
    text = _text(value)
    if not text:
        return default
    try:
        number = float(text)
    except ValueError:
        notes.append(f"{label} 不是数字：{text}，已按 {default} 处理")
        return default
    if not number.is_integer() or number < 0:
        notes.append(f"{label} 必须是非负整数：{text}，已按 {default} 处理")
        return default
    return int(number)


def _as_bool(value: object, default: bool = False) -> bool:
    text = _text(value).casefold()
    if text in ("true", "1", "yes", "y", "是", "开", "启用"):
        return True
    if text in ("false", "0", "no", "n", "否", "关", "停用", ""):
        return False
    return default


def _zone_id(value: object) -> str:
    """Excel 常把 01 存成数字 1；统一补回两位区号。"""
    text = _text(value)
    return text.zfill(2) if text.isdigit() else text


def _as_list(value: object) -> list[str]:
    text = _text(value)
    for separator in ("；", ";", "，", "、", " "):
        text = text.replace(separator, ",")
    return [item.strip() for item in text.split(",") if item.strip()]


def _as_int_list(value: object, label: str, notes: list[str]) -> list[int]:
    out: list[int] = []
    for item in _as_list(value):
        number = _as_int(item, label, notes)
        if number > 0:
            out.append(number)
    return out


def _recount(info: dict, notes: list[str]) -> None:
    devices = info["devices"]
    children: dict[str, dict[str, int]] = {}
    for device in devices:
        parent = device.get("parent") or ""
        if parent:
            bucket = children.setdefault(parent, {})
            bucket[device["type"]] = bucket.get(device["type"], 0) + 1

    child_key = {"sensor": "sensors", "valve_piece": "valve_pieces",
                 "cylinder": "cylinders"}
    for device in devices:
        fields = CHILD_COUNTS.get(device["type"], ())
        declared = device.get("expected_children") or {}
        actual = {field: 0 for field in fields}
        for child_type, count in children.get(device["id"], {}).items():
            key = child_key.get(child_type)
            if key in actual:
                actual[key] = count
        for field in fields:
            if declared.get(field, 0) and declared.get(field, 0) != actual[field]:
                notes.append(
                    f"设备 {device['id']} 的 {field} 表内填写 {declared[field]}，"
                    f"明细为 {actual[field]}；已按明细重算")
        device["expected_children"] = actual

    zone_devices: dict[str, list[str]] = {}
    for device in devices:
        zone_devices.setdefault(device.get("zone") or "", []).append(device["id"])
    for zone in info["zones"]:
        expected = zone.get("expected_device_count")
        actual_ids = sorted(zone_devices.get(zone["id"], []))
        if expected not in (None, "", 0) and expected != len(actual_ids):
            notes.append(
                f"安全区 {zone['id']} 现场设备数量填写 {expected}，"
                f"明细为 {len(actual_ids)}；已按明细重算")
        declared = zone.get("devices") or []
        if declared and sorted(declared) != actual_ids:
            notes.append(f"安全区 {zone['id']} 设备清单与明细不一致，已按明细重算")
        zone["expected_device_count"] = len(actual_ids)
        zone["devices"] = actual_ids

    station_devices: dict[str, list[dict]] = {}
    for device in devices:
        station = device.get("station") or ""
        if station:
            station_devices.setdefault(station, []).append(device)
    type_to_count = {
        "robot": "robots", "driver": "drivers", "valve_island": "valve_islands",
        "sensor": "sensors", "valve_piece": "valve_pieces",
        "cylinder": "cylinders",
    }
    for station in info["stations"]:
        actual = {"robots": 0, "drivers": 0, "valve_islands": 0, "sensors": 0,
                  "valve_pieces": 0, "cylinders": 0}
        for device in station_devices.get(station["code"], []):
            field = type_to_count.get(device["type"])
            if field:
                actual[field] += 1
        declared = station.get("expected_counts") or {}
        for field, value in actual.items():
            if declared.get(field, 0) and declared.get(field, 0) != value:
                notes.append(
                    f"工位 {station['code']} 的 {field} 填写 {declared[field]}，"
                    f"设备明细为 {value}；已按明细重算")
        station["expected_counts"] = actual

    info["counts"] = {
        "zones": len(info["zones"]),
        "stations": len(info["stations"]),
        "robots": sum(device["type"] == "robot" for device in devices),
        "drivers": sum(device["type"] == "driver" for device in devices),
        "valve_islands": sum(device["type"] == "valve_island" for device in devices),
        "sensors": sum(device["type"] == "sensor" for device in devices),
        "valve_pieces": sum(device["type"] == "valve_piece" for device in devices),
        "cylinders": sum(device["type"] == "cylinder" for device in devices),
    }


def recount(info: dict) -> list[str]:
    """按设备明细重算 counts、安全区设备清单与工位数量，返回差异提示。"""
    notes: list[str] = []
    _recount(info, notes)
    return notes


def info_from_tables(tables: dict[str, list[list[str]]]) -> tuple[dict, list[str]]:
    """从工作簿工作表还原项目信息，返回 (info, notes)。"""
    notes: list[str] = []
    info = empty_info()
    info["revision"] = 1
    info["draft"] = True

    for name in (PROJECT_SHEET, DEVICE_SHEET):
        rows = _sheet(tables, name)
        if not rows:
            raise ValueError(f"表格缺少工作表“{name}”")
        _records(rows, name)
    for name in (ZONE_SHEET, STATION_SHEET, IO_SHEET, COLLISION_SHEET, PN_SHEET):
        if not _sheet(tables, name):
            notes.append(f"表格缺少工作表“{name}”，该部分按空处理")

    project_records = _records(_sheet(tables, PROJECT_SHEET), PROJECT_SHEET)
    values = {record.get("字段", "").strip(): record.get("值", "")
              for record in project_records if record.get("字段", "").strip()}
    info["confirmed_by"] = values.get("confirmed_by", "")
    info["profile"] = values.get("profile", "auto") or "auto"
    info["plc"] = {
        "name": values.get("plc.name", ""),
        "number": _as_int(values.get("plc.number"), "PLC 编号", notes),
        "tia_version": values.get("plc.tia_version", ""),
    }
    panels_text = values.get("opmodes.panels", "{}") or "{}"
    try:
        panels = json.loads(panels_text)
        if not isinstance(panels, dict):
            raise ValueError
    except (json.JSONDecodeError, ValueError):
        notes.append("OPMODE 面板清单不是 JSON 对象，已按空对象处理")
        panels = {}
    info["opmodes"] = {
        "count": _as_int(values.get("opmodes.count"), "OPMODE 数量", notes),
        "panels": panels,
    }
    info["reserved"] = {
        "allSlideDoorOk": _as_bool(values.get("reserved.allSlideDoorOk")),
        "robotSafetyOutputs": _as_bool(values.get("reserved.robotSafetyOutputs")),
    }
    info["fdi_module"] = {
        "type": values.get("fdi_module.type", ""),
        "channels_per_module": _as_int(
            values.get("fdi_module.channels_per_module"), "FDI 每模块通道数", notes),
    }

    zones: list[dict] = []
    for record in _records(_sheet(tables, ZONE_SHEET), ZONE_SHEET):
        zone_id = _zone_id(record.get("区号", ""))
        if not zone_id:
            continue
        zones.append({
            "id": zone_id,
            "name": record.get("名称", "").strip() or f"Zone{zone_id}",
            "adjacent": [_zone_id(item) for item in _as_list(record.get("相邻区号", ""))],
            "expected_device_count": _as_int(
                record.get("现场设备数量"), f"安全区 {zone_id} 设备数量", notes),
            "devices": _as_list(record.get("设备清单", "")),
        })
    info["zones"] = zones

    devices: list[dict] = []
    for index, record in enumerate(_records(_sheet(tables, DEVICE_SHEET), DEVICE_SHEET), 2):
        device_id = record.get("设备ID", "").strip()
        if not device_id:
            continue
        device_type = record.get("类型", "").strip()
        if device_type not in DEVICE_TYPES:
            notes.append(f"设备表第 {index} 行类型不支持：{device_type or '(空)'}，已跳过")
            continue
        expected_children = {}
        for field, column in (
            ("sensors", "下级-传感器数"),
            ("valve_pieces", "下级-阀片数"),
            ("cylinders", "下级-气缸数"),
        ):
            if field in CHILD_COUNTS.get(device_type, ()):
                expected_children[field] = _as_int(
                    record.get(column), f"设备 {device_id} {column}", notes)
        slot_text = record.get("槽位号", "").strip()
        devices.append({
            "id": device_id,
            "type": device_type,
            "station": record.get("所属工位", "").strip(),
            "zone": _zone_id(record.get("所属安全区", "")),
            "parent": record.get("父设备ID", "").strip(),
            "block": record.get("对应PLC块名", "").strip(),
            "prodiag": record.get("ProDiag绑定名", "").strip(),
            "hw_id": record.get("硬件标识符", "").strip(),
            "slot": _as_int(slot_text, f"设备 {device_id} 槽位号", notes) if slot_text else None,
            "channel": record.get("通道", "").strip(),
            "safety_outputs": _as_list(record.get("安全输出", "")),
            "expected_children": expected_children,
        })
    info["devices"] = devices

    stations: list[dict] = []
    for record in _records(_sheet(tables, STATION_SHEET), STATION_SHEET):
        code = record.get("工位编号", "").strip()
        if not code:
            continue
        stations.append({
            "code": code,
            "zone": _zone_id(record.get("所属安全区", "")),
            "opmode": record.get("OPMODE", "").strip(),
            "block_base": _as_int(record.get("程序块号基址"), f"工位 {code} 块号基址", notes),
            "aliases": _as_list(record.get("别名", "")),
            "kind": record.get("工位类型", "").strip(),
            "expected_counts": {
                "robots": _as_int(record.get("机器人数量"), f"工位 {code} 机器人数量", notes),
                "drivers": _as_int(record.get("驱动器数量"), f"工位 {code} 驱动器数量", notes),
                "valve_islands": _as_int(record.get("阀岛数量"), f"工位 {code} 阀岛数量", notes),
                "sensors": _as_int(record.get("传感器数量"), f"工位 {code} 传感器数量", notes),
                "valve_pieces": _as_int(record.get("阀片数量"), f"工位 {code} 阀片数量", notes),
                "cylinders": _as_int(record.get("气缸数量"), f"工位 {code} 气缸数量", notes),
            },
        })
    info["stations"] = stations

    io_points: list[dict] = []
    for record in _records(_sheet(tables, IO_SHEET), IO_SHEET):
        device = record.get("设备ID", "").strip()
        address = record.get("地址", "").strip()
        if not device and not address:
            continue
        direction = record.get("方向", "").strip().upper()
        if direction not in IO_DIRECTIONS:
            notes.append(f"IO 点位方向不支持：{direction or '(空)'}（{device} {address}）")
            direction = ""
        io_points.append({
            "device": device,
            "direction": direction,
            "address": address,
            "signal": record.get("信号名", "").strip(),
            "description": record.get("说明", "").strip(),
        })
    info["io_points"] = io_points

    collisions: list[dict] = []
    for record in _records(_sheet(tables, COLLISION_SHEET), COLLISION_SHEET):
        robot = record.get("机器人", "").strip()
        if not robot:
            continue
        collisions.append({
            "robot": robot,
            "zone": _as_int(record.get("干涉区号"), f"机器人 {robot} 干涉区号", notes),
            "peer_robot": record.get("对手机器人", "").strip(),
            "note": record.get("备注", "").strip(),
        })
    info["collision_zones"] = collisions

    pairs: list[dict] = []
    for record in _records(_sheet(tables, PN_SHEET), PN_SHEET):
        peer = record.get("对端PLC编号", "").strip()
        if not peer:
            continue
        pairs.append({
            "peer_plc": _as_int(peer, "PN 对端 PLC 编号", notes),
            "peer_name": record.get("对端PLC名称", "").strip(),
            "recv_bytes": _as_int_list(record.get("接收字节"), "PN 接收字节", notes),
            "send_bytes": _as_int_list(record.get("发送字节"), "PN 发送字节", notes),
            "dp_id": {
                "recv": _as_int(record.get("RCVDP_DDP_ID"), "PN 接收 DP_DP_ID", notes),
                "send": _as_int(record.get("SENDDP_DDP_ID"), "PN 发送 DP_DP_ID", notes),
            },
        })
    info["pn_pairs"] = pairs

    normalize(info)
    _recount(info, notes)
    return info, notes
