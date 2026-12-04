"""A06 安全设备系统块关键常量管脚取值。

依据《02.SafeOB 安全程序解析》③ 常量标准：
    ESTOP1.ACK_NEC = 1（需手动确认）
    SFDOOR.ACK_NEC = 1、OPEN_NEC = 1（标准）—— 现场以 `SafetyMainGlobal.false` 接线，
           故把 `.false` 视为逻辑 0，而不是强求字面常量
    MUT_P.ENABLE = 1、STOP = 0、DISCTIM1/2 = 500ms

口径：
  * 未接线 → 由 A05 报，本规则跳过；
  * 取值是普通变量（非 true/false、非常量）→ warn“无法判定”，不当违规；
  * 明确取反 → warn（A09 级别为警告）。
"""

from __future__ import annotations

import re
from collections import defaultdict

from ..base import Rule, RuleContext
from ...ir import Finding
from ..safety_util import clean_instance, iter_part_pins

_TRUE = {"true", "1", "16#1", "2#1", "8#1"}
_FALSE = {"false", "0", "16#0", "2#0", "8#0"}
_MS = re.compile(r"^(?:t#)?([\d.]+)(ms|s)$")


def _norm(text) -> str:
    return str(text or "").strip().strip('"').strip("'").lower().replace(" ", "")


def _bool_value(text) -> bool | None:
    s = _norm(text)
    if s in _TRUE or s.endswith(".true"):
        return True
    if s in _FALSE or s.endswith(".false"):
        return False
    return None


def _ms_value(text) -> float | None:
    m = _MS.fullmatch(_norm(text))
    if not m:
        return None
    v = float(m.group(1))
    return v * 1000.0 if m.group(2) == "s" else v


class A06SafetyPinValues(Rule):
    id = "A06"
    title = "安全设备系统块关键常量管脚取值与安全门区维度必须符合标准"
    level = "warn"
    checkpoints = [22, 23, 24, 38]
    basis = "《02.SafeOB 安全程序解析》A09：ESTOP1.ACK_NEC / SFDOOR.OPEN_NEC / MUT_P.ENABLE/STOP/DISCTIM 取值；评审表 38：安全门按安全区区分"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("safety_pins") or {}
        value_rules = cfg.get("value_rules") or {}
        if not value_rules:
            return []

        out: list[Finding] = []
        checked = bad = unknown = 0
        for blk in ctx.blocks:
            for net, name, inst, pins in iter_part_pins(blk):
                wants = value_rules.get(name)
                if not wants:
                    continue
                for pin, rule in sorted(wants.items()):
                    src = (pins.get(pin) or {}).get("source")
                    if not src:
                        continue
                    checked += 1
                    expect = str(rule.get("expect", "")).lower()
                    ok: bool | None
                    if expect in ("true", "false"):
                        got = _bool_value(src)
                        ok = None if got is None else (got == (expect == "true"))
                        shown = "1" if expect == "true" else "0"
                    elif expect.endswith("ms"):
                        got_ms = _ms_value(src)
                        ok = None if got_ms is None else abs(got_ms - float(expect[:-2])) < 1e-6
                        shown = expect
                    else:
                        ok = None
                        shown = expect
                    if ok is None:
                        unknown += 1
                        out.append(self.finding(
                            getattr(blk, "name", ""),
                            f"{name} 实例 {clean_instance(inst)} 的 `{pin}`={src} 无法判定（应为 {shown}）",
                            level="warn", network=net, evidence=f"网络 {net}"))
                    elif not ok:
                        bad += 1
                        out.append(self.finding(
                            getattr(blk, "name", ""),
                            f"{name} 实例 {clean_instance(inst)} 的 `{pin}`={src}，标准应为 {shown}",
                            level="warn", network=net, evidence=f"网络 {net}；A09"))

        if checked == 0:
            out.append(self.finding(
                "全工程", "未识别到需核对常量的安全系统块管脚，无法判定",
                level="warn"))
        else:
            out.append(self.finding(
                "全工程",
                f"核对安全系统块常量管脚 {checked} 个，符合 {checked - bad - unknown} 个，"
                f"不符合 {bad} 个，无法判定 {unknown} 个",
                level="info", evidence="按 safety_pins.json 的 value_rules 逐项核对"))
        out.extend(self._zone_scope(ctx, cfg))
        out.extend(self._fdi_module_channels(ctx))
        return out

    def _fdi_module_channels(self, ctx: RuleContext) -> list[Finding]:
        if not ctx.project_info:
            return []
        cfg = (ctx.standard.get("safety_pins") or {}).get("fdi_module_channels") or {}
        device_name = cfg.get("device")
        independent_pins = cfg.get("independent_pins") or []
        if not device_name or len(independent_pins) != 2:
            return []
        module_type = ctx.project_info["fdi_module"]["type"]
        shared_types = {
            str(value).casefold() for value in cfg.get("shared_channel_types", [])
        }
        if module_type.casefold() in shared_types:
            return [self.finding(
                "全工程",
                f"安全 F-DI 为 {module_type}；"
                f"{'/'.join(independent_pins)} 按模块口径可共用",
                level="info", evidence="project-info.fdi_module.type")]
        checked = 0
        out: list[Finding] = []
        for block in ctx.blocks:
            for network, name, instance, pins in iter_part_pins(block):
                if name != device_name:
                    continue
                first = _norm((pins.get(independent_pins[0]) or {}).get("source"))
                second = _norm((pins.get(independent_pins[1]) or {}).get("source"))
                if not first or not second:
                    out.append(self.finding(
                        getattr(block, "name", ""),
                        f"安全 F-DI {module_type} 的 {device_name} {clean_instance(instance)} "
                        f"无法确认 {'/'.join(independent_pins)} 独立",
                        level="warn", network=network, evidence=f"从站类型：{module_type}"))
                    continue
                checked += 1
                if first == second:
                    out.append(self.finding(
                        getattr(block, "name", ""),
                        f"安全 F-DI {module_type} 的 {device_name} {clean_instance(instance)} "
                        f"{'/'.join(independent_pins)} 接入同一信号",
                        level="error", network=network,
                        evidence=f"{independent_pins[0]}={first}；"
                                 f"{independent_pins[1]}={second}"))
        out.append(self.finding(
            "全工程",
            f"安全 F-DI {module_type}：确认 {device_name} "
            f"{'/'.join(independent_pins)} 独立 {checked} 个",
            level="info", evidence="project-info.fdi_module.type"))
        return out

    def _zone_scope(self, ctx: RuleContext, cfg: dict) -> list[Finding]:
        """38 的区维度：安全门 DIAG/ACK/通道不得跨区复用，常量取值要按区一致。"""
        zcfg = cfg.get("zone_scope") or {}
        if not zcfg:
            return []
        device = zcfg.get("device") or "SFDOOR"
        zone_rx = re.compile(zcfg.get("zone_block_regex") or r"^SafetyZone(\d{2})_In$")
        refs = zcfg.get("zone_ref_pins") or {}
        uniq = zcfg.get("unique_pins") or []
        consts = zcfg.get("constant_pins") or []

        out: list[Finding] = []
        doors = 0
        zones: set[str] = set()
        used: dict[tuple[str, str], set[str]] = defaultdict(set)
        values: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
        for blk in getattr(ctx, "blocks", []) or []:
            m = zone_rx.match(getattr(blk, "name", "") or "")
            if not m:
                continue
            zone = m.group(1)
            for net, name, inst, pins in iter_part_pins(blk):
                if name != device:
                    continue
                doors += 1
                zones.add(zone)
                inst_name = clean_instance(inst)
                for pin, pat in refs.items():
                    src = (pins.get(pin) or {}).get("source") or ""
                    ref = re.search(pat, src)
                    if not ref:
                        out.append(self.finding(
                            getattr(blk, "name", ""),
                            f"{device} 实例 {inst_name} 的 `{pin}`={src or '未接线'} 未指向安全区",
                            level="warn", network=net, evidence="38 区维度"))
                    elif ref.group(1) != zone:
                        out.append(self.finding(
                            getattr(blk, "name", ""),
                            f"{device} 实例 {inst_name} 的 `{pin}` 指向 Zone{ref.group(1)}，"
                            f"与所在 Zone{zone} 不一致",
                            level="warn", network=net, evidence=src))
                for pin in uniq:
                    src = (pins.get(pin) or {}).get("source") or ""
                    if src:
                        used[(pin, _norm(src))].add(zone)
                for pin in consts:
                    src = (pins.get(pin) or {}).get("source") or ""
                    if src:
                        values[pin][zone].add(_norm(src))

        if doors == 0:
            return out + [self.finding(
                "全工程", f"未识别到 {device} 安全门实例，区维度无法判定", level="warn")]

        cross = 0
        for (pin, src), zs in sorted(used.items()):
            if len(zs) > 1:
                cross += 1
                out.append(self.finding(
                    "全工程", f"{device}.{pin} 在多个区复用：`{src}` → Zone"
                    + "、Zone".join(sorted(zs)),
                    level="warn", evidence="同一外部管脚不得跨区复用"))
        mismatch = 0
        for pin, by_zone in sorted(values.items()):
            allv = set().union(*by_zone.values()) if by_zone else set()
            if len(allv) > 1:
                mismatch += 1
                out.append(self.finding(
                    "全工程", f"{device}.{pin} 在不同区取值不一致："
                    + "；".join(f"Zone{z}={sorted(v)}" for z, v in sorted(by_zone.items())),
                    level="warn", evidence="38 区维度"))
        out.append(self.finding(
            "全工程",
            f"安全门区维度：{len(zones)} 个区、{doors} 个 {device}；"
            f"跨区复用 {cross} 个、常量区不一致 {mismatch} 个",
            level="info", evidence="按 safety_pins.json 的 zone_scope"))
        return out
