"""Project-specific facts entered by engineers and reconciled with exports."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any


SCHEMA_VERSION = 1
COUNT_FIELDS = (
    "zones", "stations", "robots", "drivers", "valve_islands", "sensors",
    "valve_pieces", "cylinders",
)
STATION_COUNT_FIELDS = COUNT_FIELDS[2:]
DEVICE_TYPES = {
    "robot", "driver", "valve_island", "sensor", "valve_piece", "cylinder",
    "conveyor", "press", "agv", "scanner", "safety_door", "light_curtain",
    "push_button", "other",
}
CHILD_COUNTS = {
    "valve_island": ("sensors", "valve_pieces"),
    "valve_piece": ("cylinders",),
}
DEVICE_OPTIONAL_FIELDS = ("hw_id", "slot", "channel")
IO_DIRECTIONS = {"DI", "DO", "AI", "AO"}
OPTIONAL_SECTIONS = ("io_points", "collision_zones")
DEVICE_LEVEL = {
    "valve_island": 1,
    "sensor": 2,
    "valve_piece": 2,
    "cylinder": 3,
}


def empty_info() -> dict[str, Any]:
    return {
        "schema": SCHEMA_VERSION,
        "revision": 1,
        "draft": False,
        "confirmed_by": "",
        "confirmed_at": "",
        "profile": "auto",
        "plc": {"name": "", "number": 0, "tia_version": ""},
        "counts": {name: 0 for name in COUNT_FIELDS},
        "opmodes": {"count": 0, "panels": {}},
        "zones": [],
        "stations": [],
        "devices": [],
        "io_points": [],
        "collision_zones": [],
        "pn_pairs": [],
        "reserved": {},
        "fdi_module": {"type": "", "channels_per_module": 0},
    }


def normalize(info: dict[str, Any]) -> dict[str, Any]:
    """补齐后加的选填段，保证旧版本 JSON 与表格导入结果结构一致。"""
    if not isinstance(info, dict):
        return info
    for section in OPTIONAL_SECTIONS:
        info.setdefault(section, [])
    counts = info.get("counts")
    if isinstance(counts, dict):
        for field in COUNT_FIELDS:
            counts.setdefault(field, 0)
    stations = info.get("stations")
    if isinstance(stations, list):
        for station in stations:
            if isinstance(station, dict):
                expected = station.setdefault("expected_counts", {})
                if isinstance(expected, dict):
                    for field in STATION_COUNT_FIELDS:
                        expected.setdefault(field, 0)
    devices = info.get("devices")
    if isinstance(devices, list):
        for device in devices:
            if isinstance(device, dict):
                device.setdefault("hw_id", "")
                device.setdefault("slot", None)
                device.setdefault("channel", "")
                device["hw_id"] = str(device.get("hw_id") or "").strip()
                device["channel"] = str(device.get("channel") or "").strip()
    for point in info.get("io_points") or []:
        if isinstance(point, dict):
            point["direction"] = str(point.get("direction") or "").strip().upper()
            point["address"] = str(point.get("address") or "").strip()
            point["signal"] = str(point.get("signal") or "").strip()
    return info


def _record(value: object, name: str, errors: list[str]) -> bool:
    if not isinstance(value, dict):
        errors.append(f"{name} 必须是 JSON 对象")
        return False
    return True


def _keys(value: dict, allowed: set[str], name: str, errors: list[str]) -> None:
    unknown = sorted(set(value) - allowed)
    if unknown:
        errors.append(f"{name} 存在未知字段：{', '.join(unknown)}")


def _text(value: object, name: str, errors: list[str], *, optional: bool = False) -> bool:
    if not isinstance(value, str) or (not optional and not value.strip()):
        errors.append(f"{name} 必须是{'字符串' if optional else '非空字符串'}")
        return False
    return True


def _integer(value: object, name: str, errors: list[str], minimum: int = 0) -> bool:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        errors.append(f"{name} 必须是大于等于 {minimum} 的整数")
        return False
    return True


def _string_list(value: object, name: str, errors: list[str]) -> bool:
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        errors.append(f"{name} 必须是字符串数组")
        return False
    return True


def _validate_metadata(info: dict, errors: list[str]) -> None:
    required = {
        "schema", "revision", "draft", "confirmed_by", "confirmed_at", "profile",
        "plc", "counts", "opmodes", "zones", "stations", "devices", "pn_pairs",
        "reserved", "fdi_module",
    }
    _keys(info, required | set(OPTIONAL_SECTIONS), "project-info", errors)
    for key in sorted(required - set(info)):
        errors.append(f"project-info 缺少必填字段：{key}")
    if "schema" in info:
        if isinstance(info["schema"], bool) or info["schema"] != SCHEMA_VERSION:
            errors.append(f"schema 版本不支持：{info['schema']}（当前 {SCHEMA_VERSION}）")
    if "revision" in info:
        _integer(info["revision"], "revision", errors, 1)
    if info.get("draft") is not False:
        errors.append("草稿项目资料不能用于检查；请先由工程师确认")
    _text(info.get("confirmed_by"), "confirmed_by", errors)
    _text(info.get("profile"), "profile", errors)
    timestamp = info.get("confirmed_at")
    if _text(timestamp, "confirmed_at", errors):
        try:
            datetime.fromisoformat(timestamp)
        except ValueError:
            errors.append("confirmed_at 必须是 ISO 8601 时间")


def _validate_plc(plc: object, errors: list[str]) -> None:
    if not _record(plc, "plc", errors):
        return
    _keys(plc, {"name", "number", "tia_version"}, "plc", errors)
    _text(plc.get("name"), "plc.name", errors)
    _integer(plc.get("number"), "plc.number", errors, 1)
    _text(plc.get("tia_version"), "plc.tia_version", errors)


def _validate_counts(counts: object, errors: list[str]) -> None:
    if not _record(counts, "counts", errors):
        return
    _keys(counts, set(COUNT_FIELDS), "counts", errors)
    for field in COUNT_FIELDS:
        minimum = 1 if field in ("zones", "stations") else 0
        _integer(counts.get(field, 0), f"counts.{field}", errors, minimum)


def _validate_zones(zones: object, errors: list[str]) -> None:
    if not isinstance(zones, list):
        errors.append("zones 必须是数组")
        return
    for index, zone in enumerate(zones):
        name = f"zones[{index}]"
        if not _record(zone, name, errors):
            continue
        _keys(zone, {"id", "name", "adjacent", "expected_device_count", "devices"},
              name, errors)
        if _text(zone.get("id"), f"{name}.id", errors) and not re.fullmatch(
            r"\d{2}", zone["id"]):
            errors.append(f"{name}.id 必须为两位数字")
        _text(zone.get("name"), f"{name}.name", errors)
        _string_list(zone.get("adjacent"), f"{name}.adjacent", errors)
        _integer(zone.get("expected_device_count"), f"{name}.expected_device_count", errors)
        _string_list(zone.get("devices"), f"{name}.devices", errors)


def _validate_station_counts(value: object, name: str, errors: list[str]) -> None:
    if not _record(value, name, errors):
        return
    _keys(value, set(STATION_COUNT_FIELDS), name, errors)
    for field in STATION_COUNT_FIELDS:
        _integer(value.get(field, 0), f"{name}.{field}", errors)


def _validate_stations(stations: object, errors: list[str]) -> None:
    if not isinstance(stations, list):
        errors.append("stations 必须是数组")
        return
    for index, station in enumerate(stations):
        name = f"stations[{index}]"
        if not _record(station, name, errors):
            continue
        _keys(station, {
            "code", "zone", "opmode", "block_base", "aliases", "kind", "expected_counts",
        }, name, errors)
        for field in ("code", "zone", "opmode", "kind"):
            _text(station.get(field), f"{name}.{field}", errors, optional=field == "opmode")
        _integer(station.get("block_base"), f"{name}.block_base", errors, 1)
        _string_list(station.get("aliases"), f"{name}.aliases", errors)
        _validate_station_counts(station.get("expected_counts"), f"{name}.expected_counts", errors)


def _validate_device_children(device: dict, name: str, errors: list[str]) -> None:
    child_fields = CHILD_COUNTS.get(device.get("type"))
    children = device.get("expected_children")
    if child_fields is None:
        if children != {}:
            errors.append(f"{name}.expected_children 对该设备类型必须为空对象")
        return
    if not _record(children, f"{name}.expected_children", errors):
        return
    _keys(children, set(child_fields), f"{name}.expected_children", errors)
    for field in child_fields:
        _integer(children.get(field), f"{name}.expected_children.{field}", errors)


def _validate_devices(devices: object, errors: list[str]) -> None:
    if not isinstance(devices, list):
        errors.append("devices 必须是数组")
        return
    allowed = {
        "id", "type", "station", "zone", "parent", "block", "prodiag",
        "safety_outputs", "expected_children", *DEVICE_OPTIONAL_FIELDS,
    }
    for index, device in enumerate(devices):
        name = f"devices[{index}]"
        if not _record(device, name, errors):
            continue
        _keys(device, allowed, name, errors)
        for field in ("id", "type", "zone"):
            _text(device.get(field), f"{name}.{field}", errors)
        for field in ("station", "parent", "block", "prodiag", "hw_id", "channel"):
            _text(device.get(field), f"{name}.{field}", errors, optional=True)
        if device.get("slot") is not None:
            _integer(device.get("slot"), f"{name}.slot", errors)
        if device.get("type") not in DEVICE_TYPES:
            errors.append(f"{name}.type 不支持：{device.get('type')}")
        block_name = device.get("block")
        if device.get("type") == "robot" and (
            not isinstance(block_name, str) or not block_name.strip()
        ):
            errors.append(f"{name}.block 机器人必须填写对应 PLC 块名")
        safety_outputs = device.get("safety_outputs")
        if _string_list(safety_outputs, f"{name}.safety_outputs", errors) and any(
            value not in {"ESTOP_OutPut", "SafetyDoor_OutPut"} for value in safety_outputs
        ):
            errors.append(f"{name}.safety_outputs 仅支持 ESTOP_OutPut/SafetyDoor_OutPut")
        _validate_device_children(device, name, errors)


def _validate_io_points(points: object, errors: list[str]) -> None:
    if not isinstance(points, list):
        errors.append("io_points 必须是数组")
        return
    for index, point in enumerate(points):
        name = f"io_points[{index}]"
        if not _record(point, name, errors):
            continue
        _keys(point, {"device", "direction", "address", "signal", "description"}, name, errors)
        _text(point.get("device"), f"{name}.device", errors)
        _text(point.get("address"), f"{name}.address", errors)
        _text(point.get("signal"), f"{name}.signal", errors)
        _text(point.get("description"), f"{name}.description", errors, optional=True)
        direction = point.get("direction")
        if direction not in IO_DIRECTIONS:
            errors.append(f"{name}.direction 必须是 DI/DO/AI/AO 之一")


def _validate_collision_zones(zones: object, errors: list[str]) -> None:
    if not isinstance(zones, list):
        errors.append("collision_zones 必须是数组")
        return
    for index, zone in enumerate(zones):
        name = f"collision_zones[{index}]"
        if not _record(zone, name, errors):
            continue
        _keys(zone, {"robot", "zone", "peer_robot", "note"}, name, errors)
        _text(zone.get("robot"), f"{name}.robot", errors)
        _integer(zone.get("zone"), f"{name}.zone", errors, 1)
        _text(zone.get("peer_robot"), f"{name}.peer_robot", errors, optional=True)
        _text(zone.get("note"), f"{name}.note", errors, optional=True)


def _validate_hardware(info: dict, errors: list[str]) -> None:
    opmodes = info.get("opmodes")
    if _record(opmodes, "opmodes", errors):
        _keys(opmodes, {"count", "panels"}, "opmodes", errors)
        _integer(opmodes.get("count"), "opmodes.count", errors, 1)
        panels = opmodes.get("panels")
        if _record(panels, "opmodes.panels", errors):
            for mode, panel_numbers in panels.items():
                _text(mode, "opmodes.panels key", errors)
                if not isinstance(panel_numbers, list) or any(
                    isinstance(number, bool) or not isinstance(number, int) or number < 1
                    for number in panel_numbers
                ):
                    errors.append(f"opmodes.panels.{mode} 必须是正整数数组")
    pairs = info.get("pn_pairs")
    if not isinstance(pairs, list):
        errors.append("pn_pairs 必须是数组")
    else:
        for index, pair in enumerate(pairs):
            _validate_pn_pair(pair, f"pn_pairs[{index}]", errors)
    reserved = info.get("reserved")
    if _record(reserved, "reserved", errors):
        if any(not isinstance(value, bool) for value in reserved.values()):
            errors.append("reserved 的所有值必须是布尔值")
    module = info.get("fdi_module")
    if _record(module, "fdi_module", errors):
        _keys(module, {"type", "channels_per_module"}, "fdi_module", errors)
        _text(module.get("type"), "fdi_module.type", errors)
        _integer(module.get("channels_per_module"), "fdi_module.channels_per_module", errors, 1)


def _validate_pn_pair(pair: object, name: str, errors: list[str]) -> None:
    if not _record(pair, name, errors):
        return
    _keys(pair, {"peer_plc", "peer_name", "recv_bytes", "send_bytes", "dp_id"}, name, errors)
    _integer(pair.get("peer_plc"), f"{name}.peer_plc", errors, 1)
    _text(pair.get("peer_name"), f"{name}.peer_name", errors)
    for field in ("recv_bytes", "send_bytes"):
        value = pair.get(field)
        if not isinstance(value, list) or not value or any(
            isinstance(item, bool) or not isinstance(item, int) or item < 1 for item in value
        ):
            errors.append(f"{name}.{field} 必须是非空正整数数组")
    dp_id = pair.get("dp_id")
    if _record(dp_id, f"{name}.dp_id", errors):
        _keys(dp_id, {"recv", "send"}, f"{name}.dp_id", errors)
        _integer(dp_id.get("recv"), f"{name}.dp_id.recv", errors)
        _integer(dp_id.get("send"), f"{name}.dp_id.send", errors)


def validate_relations(info: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    zones = info["zones"]
    stations = info["stations"]
    devices = info["devices"]
    zone_ids = [zone["id"] for zone in zones]
    station_codes = [station["code"] for station in stations]
    device_ids = [device["id"] for device in devices]
    _unique(zone_ids, "安全区编号", errors)
    _unique(station_codes, "工位编号", errors)
    _unique(device_ids, "设备 ID", errors)
    zone_map = {zone["id"]: zone for zone in zones}
    station_map = {station["code"]: station for station in stations}
    device_map = {device["id"]: device for device in devices}
    aliases = [alias for station in stations for alias in station["aliases"]]
    _unique(aliases, "工位别名", errors)
    _check_counts(info, errors)
    _check_adjacency(zone_map, errors)
    _check_zone_device_lists(zones, devices, errors)
    _check_station_devices(stations, devices, zone_map, station_map, errors)
    _check_device_parents(devices, device_map, zone_map, errors)
    _check_device_identifiers(devices, errors)
    _check_io_points(info, device_map, errors)
    _check_collision_zones(info, device_map, errors)
    _check_opmode_membership(info, stations, errors)
    _check_pn_pairs(info, errors)
    return errors


def _unique(values: list[str], label: str, errors: list[str]) -> None:
    repeated = sorted({value for value in values if values.count(value) > 1})
    for value in repeated:
        errors.append(f"{label}重复：{value}")


def _check_counts(info: dict[str, Any], errors: list[str]) -> None:
    counts = info["counts"]
    actual = computed_counts(info)
    for name in COUNT_FIELDS:
        declared = counts.get(name, 0)
        if declared != actual[name]:
            errors.append(f"counts.{name}={declared}，但明细记录为 {actual[name]}")


def _check_adjacency(zone_map: dict[str, dict], errors: list[str]) -> None:
    for zone_id, zone in zone_map.items():
        if zone_id in zone["adjacent"]:
            errors.append(f"安全区 {zone_id} 不能与自身相邻")
        for other in zone["adjacent"]:
            if other not in zone_map:
                errors.append(f"安全区 {zone_id} 的相邻项 {other} 未定义")
            elif zone_id not in zone_map[other]["adjacent"]:
                errors.append(f"相邻关系必须双向填写：{zone_id} ↔ {other}")
        _unique(zone["adjacent"], f"安全区 {zone_id} 相邻项", errors)


def _check_zone_device_lists(
    zones: list[dict], devices: list[dict], errors: list[str]
) -> None:
    for zone in zones:
        expected = sorted(device["id"] for device in devices if device["zone"] == zone["id"])
        listed = sorted(zone["devices"])
        if zone["expected_device_count"] != len(expected):
            errors.append(
                f"安全区 {zone['id']} 设备数量填写 {zone['expected_device_count']}，"
                f"明细为 {len(expected)}")
        if listed != expected:
            errors.append(f"安全区 {zone['id']} devices 与设备清单不一致")


def _check_station_devices(
    stations: list[dict], devices: list[dict], zone_map: dict[str, dict],
    station_map: dict[str, dict], errors: list[str]
) -> None:
    for station in stations:
        code = station["code"]
        if station["zone"] not in zone_map:
            errors.append(f"工位 {code} 引用了未定义安全区 {station['zone']}")
        actual = _device_counts(d for d in devices if d["station"] == code)
        for field in STATION_COUNT_FIELDS:
            expected = station.get("expected_counts", {}).get(field, 0)
            if expected != actual[field]:
                errors.append(
                    f"工位 {code} {field} 填写 {expected}，设备明细为 {actual[field]}")
    for device in devices:
        station_code = device["station"]
        if station_code and station_code not in station_map:
            errors.append(f"设备 {device['id']} 引用了未定义工位 {station_code}")
        if station_code and station_code in station_map \
                and station_map[station_code]["zone"] != device["zone"]:
            errors.append(f"设备 {device['id']} 与工位 {station_code} 的安全区不一致")


def _device_counts(devices) -> dict[str, int]:
    counts = {name: 0 for name in STATION_COUNT_FIELDS}
    mapping = {
        "robot": "robots", "driver": "drivers", "valve_island": "valve_islands",
        "sensor": "sensors", "valve_piece": "valve_pieces", "cylinder": "cylinders",
    }
    for device in devices:
        field = mapping.get(device["type"])
        if field:
            counts[field] += 1
    return counts


def _check_device_parents(
    devices: list[dict], device_map: dict[str, dict], zone_map: dict[str, dict],
    errors: list[str],
) -> None:
    children_by_parent: dict[str, list[dict]] = {}
    for device in devices:
        if device["zone"] not in zone_map:
            errors.append(f"设备 {device['id']} 引用了未定义安全区 {device['zone']}")
        parent_id = device["parent"]
        if parent_id:
            parent = device_map.get(parent_id)
            if parent is None:
                errors.append(f"设备 {device['id']} 的父设备 {parent_id} 未定义")
                continue
            if parent["station"] != device["station"] or parent["zone"] != device["zone"]:
                errors.append(f"设备 {device['id']} 与父设备 {parent_id} 工位/安全区不一致")
            children_by_parent.setdefault(parent_id, []).append(device)
            expected_parent_type = {
                "sensor": "valve_island",
                "valve_piece": "valve_island",
                "cylinder": "valve_piece",
            }.get(device["type"])
            if expected_parent_type and parent["type"] != expected_parent_type:
                errors.append(
                    f"设备 {device['id']} 类型 {device['type']} 的父设备应为 {expected_parent_type}")
        elif device["type"] in ("sensor", "valve_piece", "cylinder"):
            errors.append(f"设备 {device['id']} 必须指定父设备")
    for parent in devices:
        expected = parent["expected_children"]
        children = children_by_parent.get(parent["id"], [])
        for child_type, expected_count in expected.items():
            actual = sum(child["type"] == child_type.rstrip("s") for child in children)
            if child_type == "valve_pieces":
                actual = sum(child["type"] == "valve_piece" for child in children)
            if actual != expected_count:
                errors.append(
                    f"设备 {parent['id']} 下 {child_type} 填写 {expected_count}，明细为 {actual}")


def _check_device_identifiers(devices: list[dict], errors: list[str]) -> None:
    seen: dict[str, str] = {}
    for device in devices:
        hw_id = str(device.get("hw_id") or "").strip().casefold()
        if not hw_id:
            continue
        if hw_id in seen:
            errors.append(
                f"设备 {device['id']} 与 {seen[hw_id]} 的硬件标识符重复：{device['hw_id']}")
        else:
            seen[hw_id] = device["id"]


def _check_io_points(info: dict, device_map: dict[str, dict], errors: list[str]) -> None:
    seen: set[tuple[str, str, str]] = set()
    for index, point in enumerate(info.get("io_points", [])):
        device_id = point["device"]
        if device_id not in device_map:
            errors.append(f"io_points[{index}] 引用了未定义设备 {device_id}")
        key = (device_id, point["direction"], point["address"].replace(" ", "").upper())
        if key in seen:
            errors.append(
                f"IO 点位重复：{device_id} {point['direction']} {point['address']}")
        seen.add(key)


def _check_collision_zones(info: dict, device_map: dict[str, dict], errors: list[str]) -> None:
    robot_ids = {device_id for device_id, device in device_map.items()
                 if device["type"] == "robot"}
    seen: set[tuple[str, int]] = set()
    for index, zone in enumerate(info.get("collision_zones", [])):
        robot = zone["robot"]
        if robot not in device_map:
            errors.append(f"collision_zones[{index}] 引用了未定义机器人 {robot}")
        elif robot not in robot_ids:
            errors.append(f"collision_zones[{index}].robot 必须是机器人设备：{robot}")
        peer = zone.get("peer_robot")
        if peer:
            if peer not in robot_ids:
                errors.append(f"collision_zones[{index}].peer_robot 不是已登记机器人：{peer}")
            elif peer == robot:
                errors.append(f"collision_zones[{index}] 的对手机器人不能是自己：{robot}")
        key = (robot, zone["zone"])
        if key in seen:
            errors.append(f"机器人 {robot} 的干涉区 {zone['zone']} 重复登记")
        seen.add(key)


def computed_counts(info: dict[str, Any]) -> dict[str, int]:
    counts = {name: 0 for name in COUNT_FIELDS}
    counts["zones"] = len(info.get("zones") or [])
    counts["stations"] = len(info.get("stations") or [])
    type_to_count = {
        "robot": "robots",
        "driver": "drivers",
        "valve_island": "valve_islands",
        "sensor": "sensors",
        "valve_piece": "valve_pieces",
        "cylinder": "cylinders",
    }
    for device in info.get("devices") or []:
        count_field = type_to_count.get(device.get("type"))
        if count_field:
            counts[count_field] += 1
    return counts


def _check_opmode_membership(info: dict, stations: list[dict], errors: list[str]) -> None:
    mode_count = info["opmodes"]["count"]
    for station in stations:
        if not station["opmode"]:
            continue
        try:
            mode = int(station["opmode"])
        except ValueError:
            errors.append(f"工位 {station['code']} 的模式编号必须是整数")
            continue
        if not 1 <= mode <= mode_count:
            errors.append(f"工位 {station['code']} 模式 {mode} 超出 1..{mode_count}")
    for mode, panels in info["opmodes"]["panels"].items():
        try:
            number = int(mode)
        except ValueError:
            errors.append(f"面板清单的模式编号必须为整数：{mode}")
            continue
        if not 1 <= number <= mode_count:
            errors.append(f"面板清单模式 {mode} 超出 1..{mode_count}")
        _unique(panels, f"模式 {mode} 面板编号", errors)


def _check_pn_pairs(info: dict, errors: list[str]) -> None:
    _unique(
        [str(pair["peer_plc"]) for pair in info["pn_pairs"]],
        "PN 对端 PLC 编号",
        errors,
    )
    for pair in info["pn_pairs"]:
        if pair["peer_plc"] == info["plc"]["number"]:
            errors.append(f"PN 对端 PLC 编号不能与本 PLC 相同：{pair['peer_plc']}")
        if len(pair["recv_bytes"]) != len(pair["send_bytes"]):
            errors.append(f"PN 对端 PLC{pair['peer_plc']} 收发字节区间数量不一致")
        own = info["plc"]["number"]
        if pair["dp_id"]["recv"] != pair["peer_plc"] * 100 + own:
            errors.append(f"PN 对端 PLC{pair['peer_plc']} 接收 DP_DP_ID 编码错误")
        if pair["dp_id"]["send"] != own * 100 + pair["peer_plc"]:
            errors.append(f"PN 对端 PLC{pair['peer_plc']} 发送 DP_DP_ID 编码错误")


def validate(info: object) -> list[str]:
    if not isinstance(info, dict):
        return ["project-info 必须是 JSON 对象"]
    errors: list[str] = []
    _validate_metadata(info, errors)
    _validate_plc(info.get("plc"), errors)
    _validate_counts(info.get("counts"), errors)
    _validate_zones(info.get("zones"), errors)
    _validate_stations(info.get("stations"), errors)
    _validate_devices(info.get("devices"), errors)
    _validate_io_points(info.get("io_points", []), errors)
    _validate_collision_zones(info.get("collision_zones", []), errors)
    _validate_hardware(info, errors)
    if not errors:
        errors.extend(validate_relations(info))
    return errors


def load(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    try:
        info = json.loads(source.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"项目信息读取失败（{source}）：{exc}") from exc
    normalize(info)
    errors = validate(info)
    if errors:
        raise ValueError("项目信息无效：\n- " + "\n- ".join(errors))
    return info


def load_export_manifest(root: str | Path) -> dict[str, Any] | None:
    path = Path(root) / "manifest.json"
    if not path.is_file():
        return None
    try:
        manifest = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"导出 manifest 读取失败（{path}）：{exc}") from exc
    if not isinstance(manifest, dict):
        raise ValueError(f"导出 manifest 必须是 JSON 对象：{path}")
    return manifest


def reconcile_manifest(info: dict[str, Any], manifest: dict[str, Any] | None) -> list[dict[str, str]]:
    if manifest is None:
        return [{
            "level": "warn",
            "target": "PLC",
            "message": "导出目录缺少 manifest.json，无法自动核对 PLC 程序名称",
            "expected": info["plc"]["name"],
            "actual": "missing manifest",
        }]
    values = manifest.get("plcs") or []
    names = [values] if isinstance(values, str) else values
    if not isinstance(names, list) or any(not isinstance(value, str) for value in names):
        raise ValueError("导出 manifest.plcs 必须是字符串数组")
    if not names:
        return [{
            "level": "warn",
            "target": "PLC",
            "message": "导出 manifest 未记录 PLC 程序名称，无法核对项目身份",
            "expected": info["plc"]["name"],
            "actual": "empty manifest.plcs",
        }]
    if info["plc"]["name"].casefold() not in {name.casefold() for name in names}:
        return [{
            "level": "error",
            "target": "PLC",
            "message": "确认的 PLC 程序名称不在导出 manifest.plcs 中",
            "expected": info["plc"]["name"],
            "actual": "、".join(names),
        }]
    version = manifest.get("tia_version")
    if version and version != info["plc"]["tia_version"]:
        return [{
            "level": "error",
            "target": "PLC",
            "message": "确认的 TIA 版本与导出 manifest 不一致",
            "expected": info["plc"]["tia_version"],
            "actual": str(version),
        }]
    return [{
        "level": "info",
        "target": "PLC",
        "message": "PLC 程序名称与导出 manifest 一致",
        "expected": info["plc"]["name"],
        "actual": info["plc"]["name"],
    }]


def reconcile(
    info: dict[str, Any],
    blocks: list[Any],
    dbs: list[Any] | None = None,
    tags: list[dict] | None = None,
) -> list[dict[str, str]]:
    block_names = {str(getattr(block, "name", "")).casefold() for block in blocks}
    searchable = _export_text(blocks, dbs or [], tags or [])
    assigned_prodiag = {
        str(getattr(db, "assigned_prodiag", "")).casefold()
        for db in dbs or []
        if getattr(db, "assigned_prodiag", "")
    }
    findings: list[dict[str, str]] = []
    actual_zones = _export_zones(blocks)
    declared_zones = {zone["id"] for zone in info["zones"]}
    _reconcile_zone_ids(actual_zones, declared_zones, findings)
    for station in info["stations"]:
        _reconcile_station(station, searchable, findings)
    for device in info["devices"]:
        _reconcile_device(device, block_names, searchable, assigned_prodiag, findings)
    _reconcile_io_points(info, tags or [], findings)
    findings.append({
        "level": "info",
        "target": "全工程",
        "message": f"项目信息对账：{len(declared_zones)} 个安全区、"
                   f"{len(info['stations'])} 个工位、{len(info['devices'])} 个设备明细、"
                   f"{len(info.get('io_points') or [])} 个 IO 点位、"
                   f"{len(info.get('collision_zones') or [])} 条干涉区登记",
        "expected": str(info["counts"]),
        "actual": f"识别安全区 {len(actual_zones)} 个",
    })
    return findings


def _normalized_address(value: object) -> str:
    return str(value or "").replace(" ", "").upper()


def _reconcile_io_points(info: dict[str, Any], tags: list[dict],
                         findings: list[dict[str, str]]) -> None:
    points = info.get("io_points") or []
    if not points:
        return
    addresses = {_normalized_address(tag.get("address")) for tag in tags}
    names = {str(tag.get("name", "")).casefold() for tag in tags}
    missing: list[str] = []
    for point in points:
        address = _normalized_address(point["address"])
        if address in addresses or str(point["signal"]).casefold() in names:
            continue
        missing.append(f"{point['device']} {point['direction']} {point['address']}")
    for item in missing[:20]:
        _add_finding(findings, "warn", item,
                     "项目信息登记的 IO 地址/信号未在变量表中找到",
                     item, "missing")
    if len(missing) > 20:
        _add_finding(findings, "warn", "IO 点位",
                     f"另有 {len(missing) - 20} 个 IO 点位未在变量表中找到",
                     str(len(missing)), "20 shown")
    if not missing:
        _add_finding(findings, "info", "IO 点位",
                     f"{len(points)} 个 IO 点位地址/信号名与变量表一致",
                     str(len(points)), str(len(points)))


def _export_text(blocks: list[Any], dbs: list[Any], tags: list[dict]) -> str:
    values: list[str] = []
    for block in blocks:
        values.extend([str(getattr(block, "name", "")), str(getattr(block, "group_path", ""))])
        for network in getattr(block, "networks", []) or []:
            values.extend(getattr(network, "statements", []) or [])
            values.extend(str(getattr(call, "callee", "")) for call in getattr(network, "calls", []) or [])
    for db in dbs:
        values.extend([str(getattr(db, "name", "")), str(getattr(db, "assigned_prodiag", ""))])
        values.extend(str(member.name) for member in getattr(db, "members", []) or [])
    for tag in tags:
        values.extend(str(tag.get(key, "")) for key in ("name", "group", "table", "comment"))
    return "\n".join(values).casefold()


def _export_zones(blocks: list[Any]) -> set[str]:
    return {
        match.group(1).zfill(2)
        for block in blocks
        if (match := re.fullmatch(r"SafetyZone(\d+)_Out", getattr(block, "name", "") or "", re.I))
    }


def _add_finding(findings: list[dict[str, str]], level: str, target: str, message: str,
                 expected: str = "", actual: str = "") -> None:
    findings.append({
        "level": level, "target": target, "message": message,
        "expected": expected, "actual": actual,
    })


def _reconcile_zone_ids(actual: set[str], declared: set[str],
                        findings: list[dict[str, str]]) -> None:
    for missing in sorted(declared - actual):
        _add_finding(findings, "error", f"SafetyZone{missing}_Out",
                     "项目信息声明了该安全区，但导出中未找到对应输出块",
                     f"Zone{missing}", "missing")
    for extra in sorted(actual - declared):
        _add_finding(findings, "warn", f"SafetyZone{extra}_Out",
                     "导出中存在未登记的安全区", "已登记", f"Zone{extra}")


def _reconcile_station(station: dict, searchable: str,
                       findings: list[dict[str, str]]) -> None:
    tokens = [station["code"], *station["aliases"]]
    found = any(_contains_identifier(searchable, token) for token in tokens if token)
    if not found:
        _add_finding(findings, "error", station["code"],
                     "项目信息声明的工位未在导出块名、组路径或语句中找到",
                     station["code"], "missing")


def _contains_identifier(text: str, identifier: str) -> bool:
    return bool(re.search(
        rf"(?<![a-z0-9]){re.escape(identifier.casefold())}(?![a-z0-9])", text))


def _reconcile_device(device: dict, block_names: set[str], searchable: str,
                      assigned_prodiag: set[str],
                      findings: list[dict[str, str]]) -> None:
    explicit_block = device["block"].casefold()
    found = explicit_block in block_names if explicit_block else (
        _contains_identifier(searchable, device["id"]))
    if not found:
        _add_finding(findings, "error", device["id"],
                     "项目信息声明的设备未在导出块、变量、DB 成员或调用中找到",
                     device["block"] or device["id"], "missing")
        return
    if device["prodiag"]:
        bound = device["prodiag"].casefold() in assigned_prodiag
        if not bound:
            _add_finding(findings, "error", device["id"],
                         "项目信息声明的 ProDiag 绑定未在导出中找到",
                         device["prodiag"], "missing")
