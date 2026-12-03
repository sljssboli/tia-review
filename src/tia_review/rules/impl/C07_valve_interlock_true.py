"""C07 气缸打开/夹紧互锁不得直接连接 TRUE。

口径：阀岛 FB 调用（`*Valve*`）的互锁输入 `enableWork` / `enableHome`
（打开 / 夹紧）不允许被直接置为 TRUE——既包括调用管脚直连 `TRUE`，
也包括块内 `#实例[n].enableWork := TRUE` 这类赋值。

数据来源：`Network.calls` 的引脚 + `Network.statements`（规则不碰 XML）。
配置见 `standards/valve_checks.json` 的 `valve` 段。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding


class C07ValveInterlockTrue(Rule):
    id = "C07"
    title = "气缸打开/夹紧互锁不得直接连接 TRUE"
    level = "error"
    checkpoints = [51, 52]
    basis = "评审表 51/52：电磁阀打开、夹紧互锁条件必须完善；现场口径：互锁不允许直接接 TRUE"
    author = "lead"
    status = "enabled"
    category = "阀岛/气缸/传感器"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = (ctx.standard.get("valve_checks") or {}).get("valve") or {}
        fb_rx = re.compile(cfg.get("fb_regex") or r"[Vv]alve")
        pins = list(cfg.get("interlock_pins") or ["enableWork", "enableHome"])

        out: list[Finding] = []
        total = 0
        bad = 0
        for blk in getattr(ctx, "blocks", []) or []:
            name = getattr(blk, "name", "") or ""
            valves = [
                (net, call)
                for net in getattr(blk, "networks", []) or []
                for call in getattr(net, "calls", []) or []
                if fb_rx.search(self._callee(call))
            ]
            if not valves:
                continue
            for net, call in valves:
                total += 1
                callee = self._callee(call)
                net_no = getattr(call, "network", None) or getattr(net, "index", None)
                for pin in pins:
                    src = self._pin_source(call, pin)
                    if src and self._is_true(src):
                        bad += 1
                        out.append(self.finding(
                            name, f"阀岛调用 `{callee}` 的互锁 `{pin}` 直接连接 TRUE",
                            level="error", network=net_no,
                            evidence=f"网络 {net_no}；{callee}.{pin} = {src}"))
            bad += self._scan_assignments(blk, name, pins, out)

        if total == 0:
            out.append(self.finding(
                "全工程", "匹配 0 个阀岛气缸调用（*Valve*），C07 无法判定",
                level="warn", evidence="未识别到阀岛调用，不能视为通过"))
        else:
            out.append(self.finding(
                "全工程", f"气缸互锁检查：{total} 个阀岛调用，直接 TRUE {bad} 处",
                level="info", evidence="C07；检查 enableWork/enableHome 管脚与块内赋值"))
        return out

    @staticmethod
    def _scan_assignments(block, name: str, pins: list[str], out: list[Finding]) -> int:
        bad = 0
        pats = [
            re.compile(r'(?P<lhs>(?:"[^"]+"|#[^\s=]+))\.(?P<field>' + re.escape(pin)
                       + r')\s*:=\s*(?P<rhs>[^;]+);')
            for pin in pins
        ]
        for net in getattr(block, "networks", []) or []:
            for stmt in getattr(net, "statements", []) or []:
                for pat in pats:
                    m = pat.search(stmt)
                    if not m or not C07ValveInterlockTrue._is_true(m.group("rhs")):
                        continue
                    bad += 1
                    lhs = m.group("lhs").strip('"')
                    out.append(Finding(
                        rule_id="C07", level="error", block=name,
                        network=getattr(net, "index", None),
                        message=f"气缸互锁 `{lhs}.{m.group('field')}` 被直接赋值为 TRUE",
                        evidence=stmt.strip()[:200],
                        checkpoints=[51, 52],
                    ))
        return bad

    @staticmethod
    def _is_true(text: str) -> bool:
        value = (text or "").strip()
        while value.startswith("(") and value.endswith(")"):
            value = value[1:-1].strip()
        return value.upper() == "TRUE"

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
