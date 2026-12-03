"""C06 传感器必须配置 checkON 与 checkOFF 条件。

口径：阀岛 FB 中的传感器调用（`LSicar_PartPresent*`）必须在本块内为
`interface.checkON` 与 `interface.checkOFF` 赋值；缺任一条件 → error。

数据来源：`RuleContext.blocks` 的 `Network.calls` + `Network.statements`
（规则不碰 XML）。配置见 `standards/valve_checks.json` 的 `sensor` 段。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding


class C06SensorCheckConditions(Rule):
    id = "C06"
    title = "传感器必须配置 checkON 与 checkOFF 条件"
    level = "error"
    checkpoints = [50, 51]
    basis = "评审表 50/51：感应器信号映射与阀岛程序条件；现场口径：所有传感器都要有 CheckON/CheckOff 条件"
    author = "lead"
    status = "enabled"
    category = "阀岛/气缸/传感器"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = (ctx.standard.get("valve_checks") or {}).get("sensor") or {}
        fb_rx = re.compile(cfg.get("fb_regex") or r"^LSicar_PartPresent")
        iface_pin = cfg.get("interface_pin") or "interface"
        fields = list(cfg.get("required_fields") or ["checkON", "checkOFF"])

        out: list[Finding] = []
        total = 0
        missing: dict[str, int] = {f: 0 for f in fields}
        for blk in getattr(ctx, "blocks", []) or []:
            name = getattr(blk, "name", "") or ""
            assigned = self._assignments(blk)
            for net in getattr(blk, "networks", []) or []:
                for call in getattr(net, "calls", []) or []:
                    callee = self._callee(call)
                    if not fb_rx.search(callee):
                        continue
                    total += 1
                    net_no = getattr(call, "network", None) or getattr(net, "index", None)
                    src = self._pin_source(call, iface_pin)
                    if not src:
                        out.append(self.finding(
                            name, f"传感器 `{callee}` 未绑定 {iface_pin}，无法检查 check 条件",
                            level="warn", network=net_no,
                            evidence=f"网络 {net_no}；块 {name}"))
                        continue
                    iface = src.strip().strip('"')
                    for field in fields:
                        if f"{iface}.{field}" in assigned:
                            continue
                        missing[field] = missing.get(field, 0) + 1
                        out.append(self.finding(
                            name, f"传感器 `{iface}` 缺少 {field} 条件",
                            level="error", network=net_no,
                            evidence=f"{callee} 调用；未找到 `{iface}.{field} := …`"))

        if total == 0:
            out.append(self.finding(
                "全工程", "匹配 0 个传感器调用（LSicar_PartPresent*），C06 无法判定",
                level="warn", evidence="未识别到传感器调用，不能视为通过"))
        else:
            detail = " / ".join(f"{f} 缺 {missing.get(f, 0)}" for f in fields)
            out.append(self.finding(
                "全工程", f"传感器 check 条件检查：{total} 个调用，{detail}",
                level="info", evidence="C06；按 interface 绑定路径匹配 checkON/checkOFF 赋值"))
        return out

    @staticmethod
    def _assignments(block) -> dict[str, str]:
        rx = re.compile(r'^\s*(?P<lhs>"[^"]+"|#[^\s=]+)\s*:=\s*(?P<rhs>.+?);\s*$')
        out: dict[str, str] = {}
        for net in getattr(block, "networks", []) or []:
            for stmt in getattr(net, "statements", []) or []:
                m = rx.match(stmt)
                if m:
                    out[m.group("lhs").strip('"')] = m.group("rhs")
        return out

    @staticmethod
    def _callee(call) -> str:
        return str(call.get("callee", "")) if isinstance(call, dict) else str(getattr(call, "callee", ""))

    @staticmethod
    def _pin_source(call, name: str) -> str:
        pins = call.get("pins") if isinstance(call, dict) else getattr(call, "pins", None)
        pin = (pins or {}).get(name)
        if pin is None:
            return ""
        if isinstance(pin, dict):
            return str(pin.get("source") or "").strip() if pin.get("connected") else ""
        return str(getattr(pin, "source", "") or "").strip() if getattr(pin, "connected", False) else ""
