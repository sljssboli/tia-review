"""从已导出的 SimaticML 反向推导项目信息草稿。

定位：**预填**，不是结论。能从程序里稳定识别的机器人、驱动器、阀岛、传感器、
阀片、干涉区与 IO 会写入草稿；无法可靠推断的项（如气缸归属、安全区归属、
硬件标识符、PN 字节区间、F-DI 模块型号）留空并写入 gaps，提醒工程师补齐。
推导结果仍需在网页逐项确认、与导出对账后才能用于静态检查。

识别规则尽量取自 `standards/`（阀岛组名、传感器/阀岛 FB、干涉区函数与管脚、
驱动器 FB family），标准文件缺失或损坏时退回内置默认值；工位号优先采用机器人
块中已出现的编号，再退回通用 `字母+3 位数字` 前缀并排除硬件型号噪声。
"""

from __future__ import annotations

import collections
import json
import re
from typing import Any

from .projectinfo import empty_info
from .projectinfo_tables import recount

ROBOT_RX = re.compile(r"([A-Z]{2,3}\d{3})_R\d+", re.I)
STATION_FALLBACK_RX = re.compile(r"([A-Z]{2,3}\d{3})(?![0-9])", re.I)
STATION_NOISE_PREFIXES = {
    "ET", "IM", "SM", "CP", "PS", "PM", "CM", "CPU", "TM", "DI", "DO", "AI", "AO",
    "SMC", "SC", "SL", "RL", "KA", "QF", "FU", "SB", "HL", "XS", "XT", "XP", "BN",
}
ROBOT_NORMALIZE = re.compile(r"_R0*(\d+)", re.I)
OPMODE_RX = re.compile(r"OPMODE\s*(\d+)", re.I)
ZONE_BLOCK_RX = re.compile(r"SafetyZone(\d+)_Out", re.I)
DEFAULT_COLLISION_FN = r"(?i)collisiontocollision"
DEFAULT_COLLISION_PIN = r"(?i)Collision_Zon(\d+)_IN"
DEFAULT_SENSOR_FB = r"(?i)^LSicar_PartPresent"
DEFAULT_VALVE_FB = r"(?i)valve"
DEFAULT_VALVE_GROUP = "Valve"
PLC_NUMBER_RX = re.compile(r"PLC\s*(\d+)", re.I)
TIA_DLL_RX = re.compile(r"Portal V(\d+)", re.I)
VU_KEY_RX = re.compile(r"RF(\d{3}).*?VU(\d{2})", re.I)


def _vu_key(text: str) -> str:
    """提取 工位+VU 编号（如 RF010 + VU01 -> '010|01'），用于阀岛与子设备匹配。"""
    compact = re.sub(r"[^A-Za-z0-9]", "", _normalize_robot_ids(text or ""))
    match = VU_KEY_RX.search(compact)
    return f"{match.group(1)}|{match.group(2)}" if match else ""


def _text(value: object) -> str:
    return "" if value is None else str(value).strip()


def _load_standard(name: str) -> dict:
    try:
        from . import frameworks

        path = frameworks.standards_dir("sicar") / f"{name}.json"
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError):
        return {}


def _compile(pattern: str, flags: int = 0) -> re.Pattern:
    try:
        return re.compile(pattern or "", flags)
    except re.error:
        return re.compile(r"(?!)")


def _attr(call: Any, name: str, default=None):
    return call.get(name, default) if isinstance(call, dict) else getattr(call, name, default)


def _pin_source(call: Any, name: str) -> str:
    pins = _attr(call, "pins", None) or {}
    if not isinstance(pins, dict):
        return ""
    pin = pins.get(name)
    if pin is None:
        return ""
    if isinstance(pin, dict):
        return _text(pin.get("source")) if pin.get("connected") else ""
    return _text(getattr(pin, "source", "")) if getattr(pin, "connected", False) else ""


def _first_pin(call: Any, names: list[str]) -> str:
    for name in names:
        value = _pin_source(call, name).strip().strip('"')
        if value:
            return value
    return ""


def _robot_id(text: str) -> str:
    match = ROBOT_RX.search(_text(text))
    return match.group(0).upper() if match else ""


def _station_of(text: str, known: set[str] | None = None) -> str:
    """优先用已识别的工位号匹配；否则退回通用前缀，并排除硬件型号噪声。"""
    value = _text(text)
    upper = value.upper()
    for code in sorted(known or (), key=len, reverse=True):
        if re.search(rf"(?<![A-Z0-9]){re.escape(code)}(?![0-9])", upper):
            return code
    for match in STATION_FALLBACK_RX.finditer(value):
        token = match.group(1).upper()
        prefix = re.match(r"[A-Z]+", token)
        if prefix and prefix.group(0) in STATION_NOISE_PREFIXES:
            continue
        return token
    return ""


def _normalize_robot_ids(text: str) -> str:
    return ROBOT_NORMALIZE.sub(r"_R\1", text or "")


def _contains_identifier(text: str, identifier: str) -> bool:
    if not identifier:
        return False
    return bool(re.search(
        rf"(?<![A-Za-z0-9]){re.escape(_normalize_robot_ids(identifier).casefold())}"
        r"(?![A-Za-z0-9])",
        _normalize_robot_ids(text).casefold()))


def _direction(address: str) -> str:
    value = _text(address).upper().replace(" ", "")
    if value.startswith(("%IW", "%AI")):
        return "AI"
    if value.startswith(("%QW", "%AQ")):
        return "AO"
    if value.startswith("%I"):
        return "DI"
    if value.startswith("%Q"):
        return "DO"
    return ""


def _all_calls(blocks: list[Any]):
    for block in blocks or []:
        if block is None:
            continue
        for network in getattr(block, "networks", []) or []:
            for call in getattr(network, "calls", []) or []:
                if call is not None:
                    yield block, network, call


def _zone_texts(blocks: list[Any]) -> dict[str, str]:
    zones: dict[str, list[str]] = collections.defaultdict(list)
    for block in blocks or []:
        match = ZONE_BLOCK_RX.fullmatch(_text(getattr(block, "name", "")))
        if not match:
            continue
        zone_id = match.group(1).zfill(2)
        for network in getattr(block, "networks", []) or []:
            for statement in getattr(network, "statements", []) or []:
                if isinstance(statement, str):
                    zones[zone_id].append(statement)
    return {zone: "\n".join(lines) for zone, lines in zones.items()}


def _opmode_of(text: str) -> str:
    match = OPMODE_RX.search(text or "")
    return str(int(match.group(1))) if match else ""


def derive(
    blocks: list[Any],
    dbs: list[Any] | None = None,
    tags: list[dict] | None = None,
    manifest: dict[str, Any] | None = None,
) -> tuple[dict, list[str], list[str]]:
    """返回 (project_info 草稿, notes, gaps)。"""
    info = empty_info()
    info["draft"] = True
    info["profile"] = "auto"
    notes: list[str] = []
    gaps: list[str] = []

    valve_cfg = _load_standard("valve_checks")
    collision_cfg = _load_standard("collision_zone")
    driver_cfg = _load_standard("driver_calls")
    sensor_rx = _compile(
        (valve_cfg.get("sensor") or {}).get("fb_regex") or DEFAULT_SENSOR_FB)
    valve_rx = _compile(
        (valve_cfg.get("valve") or {}).get("fb_regex") or DEFAULT_VALVE_FB)
    collision_fn = _compile(collision_cfg.get("fn_regex") or DEFAULT_COLLISION_FN)
    collision_pin = _compile(collision_cfg.get("pin_regex") or DEFAULT_COLLISION_PIN)
    valve_group_hint = _text(
        valve_cfg.get("valve_group_contains") or DEFAULT_VALVE_GROUP).casefold()
    driver_families = driver_cfg.get("families") or {}
    family_by_fb = {
        _text(spec.get("fb")): (family, spec)
        for family, spec in driver_families.items()
        if isinstance(spec, dict) and _text(spec.get("fb"))
    }

    if isinstance(manifest, dict):
        plcs = manifest.get("plcs") or []
        if isinstance(plcs, str):
            plcs = [plcs]
        if isinstance(plcs, list) and plcs:
            info["plc"]["name"] = _text(plcs[0])
        tia_version = _text(manifest.get("tia_version"))
        if not tia_version:
            match = TIA_DLL_RX.search(_text(manifest.get("dll")))
            if match:
                tia_version = f"V{match.group(1)}"
        info["plc"]["tia_version"] = tia_version
    number_match = PLC_NUMBER_RX.search(info["plc"]["name"])
    if number_match:
        info["plc"]["number"] = int(number_match.group(1))
    if not info["plc"]["name"]:
        gaps.append("未能从 manifest.json 读取 PLC 名称，请手工填写")
    if not info["plc"]["tia_version"]:
        gaps.append("未能从导出文件读取 TIA 版本，请手工选择")

    known_stations = {
        match.group(1).upper()
        for block in blocks or []
        if (match := ROBOT_RX.search(_text(getattr(block, "name", ""))))
    }

    def station_of(text: str) -> str:
        return _station_of(text, known_stations)

    modes = sorted({
        int(match.group(1))
        for block in blocks or []
        for match in [OPMODE_RX.search(
            f"{getattr(block, 'name', '')} {getattr(block, 'group_path', '')}")]
        if match
    })
    if modes:
        info["opmodes"]["count"] = max(modes)
        notes.append(f"从 OPMODE 块识别模式编号：{modes[0]}..{modes[-1]}")
    else:
        info["opmodes"]["count"] = 0
        gaps.append("未识别到 OPMODE 块/组，OPMODE 数量需手工填写")
    gaps.append("OPMODE 面板清单无法从程序推断，请按 HMI/图纸补全")

    zone_texts = _zone_texts(blocks)
    for zone_id in sorted(zone_texts):
        info["zones"].append({
            "id": zone_id,
            "name": f"Zone{zone_id}",
            "adjacent": [],
            "expected_device_count": 0,
            "devices": [],
        })
    if not info["zones"]:
        gaps.append("未找到 SafetyZoneNN_Out 块，安全区需手工登记")
    else:
        gaps.append("安全区名称与相邻关系未从程序推断，请按图纸复核")

    devices: dict[str, dict] = {}

    def add_device(device_id: str, device_type: str, **fields) -> dict | None:
        device_id = _text(device_id)
        if not device_id:
            return None
        existing = devices.get(device_id)
        if existing:
            if existing["type"] != device_type:
                gaps.append(
                    f"设备 ID {device_id} 同时匹配到 {existing['type']} 和 {device_type}，"
                    "已保留前者；请手工确认设备类型")
                return existing
            for key, value in fields.items():
                if value and not existing.get(key):
                    existing[key] = value
            return existing
        device = {
            "id": device_id,
            "type": device_type,
            "station": "",
            "zone": "",
            "parent": "",
            "block": "",
            "prodiag": "",
            "hw_id": "",
            "slot": None,
            "channel": "",
            "safety_outputs": [],
            "expected_children": {},
        }
        device.update({key: value for key, value in fields.items() if value not in (None, "")})
        devices[device_id] = device
        return device

    for block in blocks or []:
        match = ROBOT_RX.search(_text(getattr(block, "name", "")))
        if not match:
            continue
        add_device(
            match.group(0).upper(), "robot",
            station=match.group(1).upper(),
            block=_text(getattr(block, "name", "")),
        )

    tag_list = [tag for tag in (tags or []) if isinstance(tag, dict)]
    valve_islands: list[str] = []
    seen_tables: set[str] = set()
    for tag in tag_list:
        if valve_group_hint not in _text(tag.get("group")).casefold():
            continue
        table = _text(tag.get("table"))
        if not table or table in seen_tables:
            continue
        seen_tables.add(table)
        valve_islands.append(table)
        add_device(table, "valve_island", station=station_of(table))
    if valve_islands:
        notes.append(f"从阀岛变量表识别阀岛 {len(valve_islands)} 个")
    else:
        gaps.append("未找到阀岛变量表，阀岛需手工登记")

    def match_parent(text: str, station: str) -> str:
        for island in valve_islands:
            if _contains_identifier(text, island):
                return island
        vu_tokens = {token.upper() for token in re.findall(r"VU\d+", text, re.I)}
        candidates = [
            island for island in valve_islands
            if station and station_of(island) == station
            and vu_tokens & {token.upper() for token in re.findall(r"VU\d+", island, re.I)}
        ]
        if len(candidates) == 1:
            return candidates[0]
        candidates = [
            island for island in valve_islands
            if station and station_of(island) == station
        ]
        return candidates[0] if len(candidates) == 1 else ""

    sensor_count = 0
    piece_count = 0
    block_local: dict[tuple[str, str], int] = collections.Counter()
    for block, _network, call in _all_calls(blocks):
        callee = _text(_attr(call, "callee", ""))
        block_name = _text(getattr(block, "name", ""))
        if sensor_rx.search(callee):
            sensor_count += 1
            sensor_id = _text(_attr(call, "instance_db", "")) or _first_pin(
                call, ["interface", "Interface"])
            if not sensor_id or sensor_id.startswith("#"):
                key = (block_name, "sensor")
                block_local[key] += 1
                sensor_id = f"{block_name}_S{block_local[key]}"
            station = station_of(block_name) or station_of(sensor_id)
            parent = match_parent(f"{block_name} {sensor_id}", station)
            add_device(sensor_id, "sensor", station=station, parent=parent,
                       block=block_name)
        elif valve_rx.search(callee):
            piece_count += 1
            piece_id = _text(_attr(call, "instance_db", "")) or _first_pin(
                call, ["interface", "Interface"])
            if not piece_id or piece_id.startswith("#"):
                key = (block_name, "valve_piece")
                block_local[key] += 1
                piece_id = f"{block_name}_V{block_local[key]}"
            station = station_of(block_name) or station_of(piece_id)
            parent = match_parent(f"{block_name} {piece_id}", station)
            add_device(piece_id, "valve_piece", station=station, parent=parent,
                       block=block_name)
    if sensor_count:
        notes.append(f"从传感器 FB 调用识别传感器 {sensor_count} 个")
    else:
        gaps.append("未识别到传感器调用，传感器需手工登记")
    if piece_count:
        notes.append(f"从阀岛/气缸 FB 调用识别阀片/气缸控制 {piece_count} 个")
    else:
        gaps.append("未识别到阀片/气缸 FB 调用，阀片需手工登记")
    gaps.append("气缸归属与数量无法从程序可靠推断，请在设备表中补全气缸行")

    driver_count = 0
    for block, _network, call in _all_calls(blocks):
        callee = _text(_attr(call, "callee", ""))
        matched = family_by_fb.get(callee)
        if matched is None:
            continue
        family, _spec = matched
        driver_count += 1
        block_name = _text(getattr(block, "name", ""))
        drive_name = _first_pin(call, ["Drive_Name"])
        hw_id = _first_pin(call, ["HW_ID", "DriveIO_Adress"])
        driver_id = _text(_attr(call, "instance_db", "")) or drive_name or hw_id
        if not driver_id or driver_id.startswith("#"):
            key = (block_name, "driver")
            block_local[key] += 1
            driver_id = f"{block_name}_DRV{block_local[key]}"
        add_device(
            driver_id, "driver", station=station_of(block_name),
            block=block_name, hw_id=hw_id, channel=family)
    if driver_count:
        notes.append(f"从 07B/61B 驱动器 FB 调用识别驱动器 {driver_count} 个")
    elif driver_families:
        gaps.append("未识别到配置的 07B/61B 驱动器调用，如有变频器请手工登记")

    # ---- 父设备：优先按 工位+VU 编号 匹配阀岛；无法唯一匹配时按工位回退 ----
    islands_by_key: dict[str, list[str]] = collections.defaultdict(list)
    islands_by_station: dict[str, list[str]] = collections.defaultdict(list)
    for island_id, island in devices.items():
        if island["type"] != "valve_island":
            continue
        key = _vu_key(island_id)
        if key:
            islands_by_key[key].append(island_id)
        islands_by_station[island.get("station", "")].append(island_id)
    for ids in islands_by_station.values():
        ids.sort()

    parent_by_key = 0
    parent_by_station = 0
    for device_id, device in devices.items():
        if device["type"] not in ("sensor", "valve_piece") or device.get("parent"):
            continue
        key = _vu_key(device_id)
        candidates = [
            island for island in islands_by_key.get(key, [])
            if devices[island].get("station") == device.get("station")
        ]
        if len(candidates) == 1:
            device["parent"] = candidates[0]
            parent_by_key += 1
            continue
        station_islands = islands_by_station.get(device.get("station", ""), [])
        if station_islands:
            device["parent"] = station_islands[0]
            parent_by_station += 1
    for device in devices.values():
        if device.get("parent") and not device.get("station"):
            parent = devices.get(device["parent"])
            if parent:
                device["station"] = parent.get("station", "")

    # ---- 安全区：先按 SafetyZoneNN_Out 文本匹配，再按工位/父设备/首区回退 ----
    station_codes = sorted({
        device["station"] for device in devices.values() if device["station"]
    })
    station_zone_hint: dict[str, str] = {}
    for code in station_codes:
        counts: collections.Counter[str] = collections.Counter()
        for zone_id, text in zone_texts.items():
            hits = len(re.findall(
                rf"(?<![A-Za-z0-9]){re.escape(code)}(?![0-9])", text, re.I))
            if hits:
                counts[zone_id] += hits
        if counts:
            station_zone_hint[code] = counts.most_common(1)[0][0]
    first_zone = min(zone_texts) if zone_texts else ""

    def match_zone(device_id: str) -> str:
        for zone_id, text in zone_texts.items():
            if _contains_identifier(text, device_id):
                return zone_id
        return ""

    zone_by_text = 0
    zone_by_parent = 0
    zone_by_hint = 0
    zone_by_fallback = 0
    for device_id, device in devices.items():
        if device["type"] in ("sensor", "valve_piece"):
            continue
        zone = match_zone(device_id)
        if zone:
            zone_by_text += 1
        elif device.get("station") and station_zone_hint.get(device["station"]):
            zone = station_zone_hint[device["station"]]
            zone_by_hint += 1
        elif first_zone:
            zone = first_zone
            zone_by_fallback += 1
        device["zone"] = zone
    for device_id, device in devices.items():
        if device["type"] not in ("sensor", "valve_piece"):
            continue
        zone = match_zone(device_id)
        if zone:
            zone_by_text += 1
        else:
            parent = devices.get(device.get("parent") or "")
            if parent and parent.get("zone"):
                zone = parent["zone"]
                zone_by_parent += 1
            elif device.get("station") and station_zone_hint.get(device["station"]):
                zone = station_zone_hint[device["station"]]
                zone_by_hint += 1
            elif first_zone:
                zone = first_zone
                zone_by_fallback += 1
        device["zone"] = zone

    if parent_by_station:
        gaps.append(
            f"{parent_by_station} 个传感器/阀片无法唯一匹配阀岛，已按工位启发式分配父设备，"
            "请按图纸复核")
    if parent_by_key:
        notes.append(f"按 工位+VU 编号 匹配到 {parent_by_key} 个传感器/阀片的父阀岛")
    zone_heuristic = zone_by_hint + zone_by_fallback
    if zone_heuristic:
        gaps.append(
            f"{zone_heuristic} 个设备的安全区无法从 SafetyZoneNN_Out 直接匹配，"
            f"已按工位/父设备/首区（Zone{first_zone}）启发式分配，请按图纸复核")
    if zone_by_text:
        notes.append(f"从 SafetyZoneNN_Out 直接匹配到 {zone_by_text} 个设备的安全区")

    for device in devices.values():
        if device["type"] == "robot" and not device["block"]:
            device["block"] = ""

    station_codes = sorted({device["station"] for device in devices.values() if device["station"]})
    block_by_station: dict[str, list[Any]] = collections.defaultdict(list)
    for block in blocks or []:
        station = station_of(_text(getattr(block, "name", "")))
        if station:
            block_by_station[station].append(block)
    for code in station_codes:
        station_devices = [device for device in devices.values() if device["station"] == code]
        zone_counts = collections.Counter(
            device["zone"] for device in station_devices if device["zone"])
        zone = zone_counts.most_common(1)[0][0] if zone_counts else ""
        opmodes = collections.Counter(
            _opmode_of(f"{getattr(block, 'name', '')} {getattr(block, 'group_path', '')}")
            for block in block_by_station.get(code, []))
        opmodes.pop("", None)
        block_numbers = [
            getattr(block, "number", 0) for block in block_by_station.get(code, [])
            if isinstance(getattr(block, "number", 0), int) and getattr(block, "number", 0) > 0
        ]
        info["stations"].append({
            "code": code,
            "zone": zone,
            "opmode": opmodes.most_common(1)[0][0] if opmodes else "",
            "block_base": min(block_numbers) if block_numbers else 1,
            "aliases": [],
            "kind": "robot" if any(d["type"] == "robot" for d in station_devices) else "other",
            "expected_counts": {"robots": 0, "drivers": 0, "valve_islands": 0,
                                "sensors": 0, "valve_pieces": 0, "cylinders": 0},
        })
    if not info["stations"]:
        gaps.append("未识别到工位编号，工位需手工登记")
    else:
        gaps.append("程序块号基址（block_base）按工序块号推定，请按项目规范核对")
        for station in info["stations"]:
            if not station["zone"]:
                gaps.append(f"工位 {station['code']} 未能确定安全区，请手工选择")

    io_seen: set[tuple[str, str, str]] = set()
    robot_ids = [device_id for device_id, device in devices.items() if device["type"] == "robot"]
    driver_ids = [device_id for device_id, device in devices.items() if device["type"] == "driver"]
    for tag in tag_list:
        address = _text(tag.get("address"))
        direction = _direction(address)
        if not direction:
            continue
        group = _text(tag.get("group"))
        table = _text(tag.get("table"))
        name = _text(tag.get("name"))
        device_id = ""
        if valve_group_hint in group.casefold() and table in devices:
            device_id = table
        else:
            for candidate in robot_ids + driver_ids:
                if _contains_identifier(f"{group} {table} {name}", candidate):
                    device_id = candidate
                    break
        if not device_id:
            continue
        key = (device_id, direction, address.replace(" ", "").upper())
        if key in io_seen:
            continue
        io_seen.add(key)
        info["io_points"].append({
            "device": device_id,
            "direction": direction,
            "address": address,
            "signal": name,
            "description": _text(tag.get("comment")),
        })
    if info["io_points"]:
        notes.append(f"从变量表识别 {len(info['io_points'])} 个机器人/驱动器/阀岛 IO 点位")
    else:
        gaps.append("未识别到机器人/阀岛 IO 点位，请手工登记或导入图纸点位表")
    gaps.append("设备硬件标识符（hw_id）与 PN 字节区间需按图纸补全")

    collision_seen: set[tuple[str, int, str]] = set()
    robot_lookup = {_normalize_robot_ids(robot).upper(): robot for robot in robot_ids}

    def resolve_robot(robot_id: str) -> str:
        return robot_lookup.get(
            _normalize_robot_ids(robot_id).upper(), robot_id)

    for block, _network, call in _all_calls(blocks):
        if not collision_fn.search(_text(_attr(call, "callee", ""))):
            continue
        robot = resolve_robot(_robot_id(_text(getattr(block, "name", ""))))
        if not robot:
            continue
        pins = _attr(call, "pins", None)
        if not isinstance(pins, dict):
            continue
        for pin_name, pin in pins.items():
            match = collision_pin.search(pin_name)
            if not match:
                continue
            zone = int(match.group(1))
            source = pin.get("source") if isinstance(pin, dict) else getattr(pin, "source", "")
            peer = resolve_robot(_robot_id(_text(source)))
            key = (robot, zone, peer)
            if key in collision_seen:
                continue
            collision_seen.add(key)
            info["collision_zones"].append({
                "robot": robot,
                "zone": zone,
                "peer_robot": peer,
                "note": "" if peer else "程序内该区未解析到对手机器人",
            })
    if info["collision_zones"]:
        notes.append(f"从 CollisionToCollision 调用识别干涉区登记 {len(info['collision_zones'])} 条")
    else:
        gaps.append("未识别到机器人干涉区调用，干涉区需手工登记")

    if not info["fdi_module"]["type"]:
        info["fdi_module"] = {"type": "未配置（自动草稿）", "channels_per_module": 1}
        gaps.append("F-DI 模块型号与通道数无法从程序推断，已填占位值，请按硬件图确认")

    info["devices"] = sorted(
        devices.values(),
        key=lambda device: (device["station"], device["zone"], device["id"]))
    gaps.extend(recount(info))
    if not info["counts"]["cylinders"]:
        gaps.append("气缸数量为 0（无法从程序推断），请确认是否确实没有气缸")
    if not info["fdi_module"]["channels_per_module"]:
        gaps.append("F-DI 模块类型与通道数未推断，请手工填写")
    return info, notes, gaps
