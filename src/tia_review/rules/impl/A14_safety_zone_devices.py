"""A14 区域安全必须按安全区区分机器人/驱动器/阀岛的安全输出。

评审项 28。口径（2026-11-28 用户确认，见口径确认单 P0-2）：

  * 区—设备映射由**工程师按项目确认资料输入**，
    规则与标准文件都不写死任何项目的数据；SICAR 全量检查缺少项目信息时由 CLI 拦截；
  * 每个 `SafetyZoneNN_Out` 的 `*_ESTOP_OutPut` 必须使用本区 `allEStopsOk`，
    `*_SafetyDoor_OutPut` 必须使用本区 `allPermOk`；
  * 条件里出现其他 `SafetyZoneXX` 即 **跨区**，按用户口径判 error，不设例外；
  * 同一设备的同一安全输出不得出现在两个区；映射要求但没找到赋值，也判 error
    （仅在提供了映射时检查）。

RF-PLC19 没有驱动器/阀岛安全输出对象，规则只覆盖机器人；PLC13 第二工程再补。
不静默：没有输出对象、条件为 `?`、对象未登记映射，都要有 warning/info。
"""

from __future__ import annotations

import re
from collections import defaultdict

from ..base import Rule, RuleContext
from ...ir import Finding


class A14SafetyZoneDevices(Rule):
    id = "A14"
    title = "区域安全必须按安全区区分机器人/驱动器/阀岛的安全输出"
    level = "error"
    checkpoints = [28]
    basis = "评审表 28：区域安全给相应区域的机器人、驱动器、电磁阀的安全必须区分"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("safety_zone_devices") or {}
        zone_rx = re.compile(cfg.get("zone_regex") or r"^SafetyZone(\d{2})_Out$")
        out_rx = re.compile(cfg.get("device_output_regex")
                            or r"(?i)^(.+?)_(ESTOP_OutPut|SafetyDoor_OutPut)$")
        fields = cfg.get("required_fields") or {
            "ESTOP_OutPut": "allEStopsOk",
            "SafetyDoor_OutPut": "allPermOk"}
        allowed = {tuple(x) for x in (cfg.get("allowed_cross_zone") or [])}
        zone_neighbors = None
        expected_outputs = None
        zone_devices = cfg.get("zone_devices") or {}
        if ctx.project_info:
            zone_neighbors = {
                zone["id"]: set(zone["adjacent"])
                for zone in ctx.project_info["zones"]
            }
            expected_outputs = {}
            zone_devices = {}
            for device in ctx.project_info["devices"]:
                if not device["safety_outputs"]:
                    continue
                zone = device["zone"]
                zone_devices.setdefault(zone, []).append(device["id"])
                expected_outputs.setdefault(zone, {})[device["id"].upper()] = set(
                    device["safety_outputs"])
        robot_rx = re.compile(cfg.get("robot_device_regex") or r"^RF\d+_R\d+$")

        rows, zones = self._collect(ctx, zone_rx, out_rx)
        if not rows:
            return [self.finding(
                "全工程", "未识别到 SafetyZoneNN_Out 的机器人安全输出，A14 无法判定",
                level="warn", evidence=f"区块正则 {zone_rx.pattern}")]

        out: list[Finding] = []
        if not zone_devices:
            out.append(self.finding(
                "全工程",
                "项目信息未登记安全输出设备，跳过映射校验；"
                "本区字段/跨区引用/重复赋值仍照常检查"
                if ctx.project_info else
                "未提供区—设备映射（项目信息登记），跳过映射校验；"
                "本区字段/跨区引用/重复赋值仍照常检查",
                level="info",
                evidence="由 project-info.devices.safety_outputs 确认"
                if ctx.project_info else
                "SICAR 检查需通过已确认的 project-info 提供映射"))
        out.extend(self._cross_zone(rows, fields, allowed, zone_neighbors))
        out.extend(self._duplicates(rows))
        out.extend(self._expected(rows, zone_devices, fields, expected_outputs))
        out.extend(self._unregistered(rows, zone_devices))
        out.append(self._coverage(rows, zones, robot_rx, cfg))
        return out

    @staticmethod
    def _collect(ctx: RuleContext, zone_rx, out_rx):
        rows: list[dict] = []
        zones: set[str] = set()
        for blk in getattr(ctx, "blocks", []) or []:
            name = getattr(blk, "name", "") or ""
            m = zone_rx.match(name)
            if not m:
                continue
            zone = m.group(1)
            zones.add(zone)
            for net in getattr(blk, "networks", []) or []:
                for st in getattr(net, "statements", []) or []:
                    mm = re.match(r'^"([^"]+)"\s*:=\s*(.*);$', st or "")
                    if not mm:
                        continue
                    target, cond = mm.group(1), mm.group(2).strip()
                    mo = out_rx.match(target)
                    if not mo:
                        continue
                    suffix = mo.group(2)
                    if suffix.lower().startswith("estop"):
                        suffix = "ESTOP_OutPut"
                    elif suffix.lower().startswith("safetydoor"):
                        suffix = "SafetyDoor_OutPut"
                    rows.append({
                        "zone": zone,
                        "device": mo.group(1).strip().upper(),
                        "suffix": suffix,
                        "cond": cond,
                        "block": name,
                        "network": getattr(net, "index", None),
                    })
        return rows, zones

    def _cross_zone(self, rows, fields, allowed, zone_neighbors=None) -> list[Finding]:
        out: list[Finding] = []
        for r in rows:
            cond = r["cond"]
            if cond in ("", "?", "??"):
                out.append(self.finding(
                    r["block"], f"安全输出 `{r['device']}_{r['suffix']}` 条件未解析（{cond or '空'}）",
                    level="warn", network=r["network"], evidence="无法判定跨区/字段"))
                continue
            refs = set(re.findall(r"SafetyZone(\d{2})\.", cond))
            others = sorted(refs - {r["zone"]})
            unauthorized = (
                bool(others) if zone_neighbors is not None
                else bool(others and (r["zone"], r["device"], r["suffix"]) not in allowed)
            )
            if unauthorized:
                adjacency = sorted(zone_neighbors.get(r["zone"], set())) \
                    if zone_neighbors is not None else []
                out.append(self.finding(
                    r["block"],
                    f"安全输出 `{r['device']}_{r['suffix']}` 跨区引用 SafetyZone"
                    + "、SafetyZone".join(others),
                    level="error", network=r["network"],
                    evidence=(
                        f"本区 Zone{r['zone']}；已登记相邻区 {adjacency}（不豁免跨区限制）；"
                        f"当前条件：{cond}"
                        if zone_neighbors is not None else f"当前条件：{cond}")))
            need = fields.get(r["suffix"])
            if need and f"SafetyZone{r['zone']}.generalSafety.{need}" not in cond:
                out.append(self.finding(
                    r["block"],
                    f"安全输出 `{r['device']}_{r['suffix']}` 未使用本区 "
                    f"`SafetyZone{r['zone']}.generalSafety.{need}`",
                    level="error", network=r["network"],
                    evidence=f"当前条件：{cond}"))
        return out

    def _duplicates(self, rows) -> list[Finding]:
        by_key: dict[tuple[str, str], list[dict]] = defaultdict(list)
        for r in rows:
            by_key[(r["device"], r["suffix"])].append(r)
        out: list[Finding] = []
        for (device, suffix), rs in sorted(by_key.items()):
            zones = sorted({r["zone"] for r in rs})
            if len(zones) > 1:
                out.append(self.finding(
                    rs[0]["block"],
                    f"安全输出 `{device}_{suffix}` 同时出现在 Zone" + "、Zone".join(zones),
                    level="error",
                    evidence="同一设备的安全输出只能由一个区给"))
            elif len(rs) > 1:
                out.append(self.finding(
                    rs[0]["block"],
                    f"安全输出 `{device}_{suffix}` 在本区重复赋值 {len(rs)} 次",
                    level="warn", evidence="检查是否有意覆盖"))
        return out

    def _expected(self, rows, zone_devices, fields, expected_outputs=None) -> list[Finding]:
        if not zone_devices:
            return []
        actual = {(r["zone"], r["device"], r["suffix"]) for r in rows}
        out: list[Finding] = []
        for zone in sorted(zone_devices):
            for device in zone_devices.get(zone) or []:
                dev = device.upper()
                required = (expected_outputs or {}).get(zone, {}).get(dev, set(fields))
                for suffix in sorted(required):
                    if (zone, dev, suffix) not in actual:
                        out.append(self.finding(
                            f"SafetyZone{zone}_Out",
                            f"确认映射要求 Zone{zone} 包含 `{dev}_{suffix}`，但未找到赋值",
                            level="error",
                            evidence="standards/safety_zone_devices.json 的 zone_devices"))
        return out

    def _unregistered(self, rows, zone_devices) -> list[Finding]:
        if not zone_devices:
            return []
        mapped = {device.upper() for devices in zone_devices.values() for device in devices}
        out: list[Finding] = []
        for device in sorted({r["device"] for r in rows} - mapped):
            out.append(self.finding(
                "全工程", f"安全输出设备 `{device}` 未在 zone_devices 登记",
                level="warn", evidence="可能是新增设备，需补确认单"))
        return out

    def _coverage(self, rows, zones, robot_rx, cfg) -> Finding:
        devices = {r["device"] for r in rows}
        cross = sum(1 for r in rows
                    if set(re.findall(r"SafetyZone(\d{2})\.", r["cond"])) - {r["zone"]})
        non_robot = [d for d in devices if not robot_rx.match(d)]
        msg = (f"区域安全区分：{len(zones)} 个区、{len(devices)} 台设备、"
               f"{len(rows)} 个安全输出对象；跨区引用 {cross} 条；"
               f"非机器人输出 {len(non_robot)} 个")
        if not non_robot and not cfg.get("non_robot_coverage"):
            msg += "（本工程只覆盖机器人）"
        return self.finding("全工程", msg, level="info")
