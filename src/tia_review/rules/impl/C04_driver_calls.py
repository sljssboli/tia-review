"""C04 61B/07B 驱动器调用唯一、名称与关键管脚。

评审表 66/70。对象来自标准 `driver_calls.json` 的 families：

  * 每个 family 的 FB 调用必须存在；0 对象必须 warning，不能当“通过”；
  * 同一背景 DB 实例不得被调用多次；
  * 必填管脚（Drive_Name/HW_ID/Enable_Safety/HMI_INTERFACE/状态字等）必须已连接；
  * Mes_Alarm 等 optional_pins 允许空置。

RF-PLC19 没有 61B/07B 对象 → 输出 0 对象 warning；PLC13 第二工程有 07B 对象。
"""

from __future__ import annotations

from ..base import Rule, RuleContext
from ...ir import Finding


class C04DriverCalls(Rule):
    id = "C04"
    title = "61B/07B 驱动器调用唯一，名称与关键管脚必须完善"
    level = "warn"
    checkpoints = [66, 70]
    basis = "评审表 66/70：驱动器调用完整、07B 名称/外部管脚"
    author = "lead"
    status = "enabled"
    category = "输送/驱动器"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("driver_calls") or {}
        families = cfg.get("families") or {}
        calls = self._all_calls(ctx)
        out: list[Finding] = []
        for family, spec in sorted(families.items()):
            fb = spec.get("fb") or ""
            hits = [(blk, net, c) for blk, net, c in calls if self._callee(c) == fb]
            if not hits:
                out.append(self.finding(
                    "全工程", f"{family} 驱动器 `{fb}` 匹配 0 个对象；"
                              f"本工程无法验收，需第二工程/fixture",
                    level="warn", evidence="C04 66/70；0 对象不得当通过"))
                continue
            seen: dict[tuple[str, str], list[str]] = {}
            for blk, net, call in hits:
                inst = self._inst(call)
                if not inst:
                    out.append(self.finding(
                        blk.name, f"{family} 驱动器调用缺少背景 DB 实例名",
                        level="warn", network=getattr(net, "index", None)))
                else:
                    seen.setdefault((blk.name, str(inst)), []).append(blk.name)
                for pin in spec.get("required_pins") or []:
                    if not self._connected(call, pin):
                        out.append(self.finding(
                            blk.name,
                            f"{family} 驱动器 `{fb}` 必填脚 `{pin}` 未连接/无法判定",
                            level="warn", network=getattr(net, "index", None),
                            evidence=f"实例 {inst or '?'}"))
            for (_block, inst), blocks in sorted(seen.items()):
                if len(blocks) > 1:
                    out.append(self.finding(
                        blocks[0], f"{family} 驱动器实例 `{inst}` 被调用 {len(blocks)} 次（应唯一）",
                        level="warn", evidence="、".join(blocks)))
            out.append(self.finding(
                "全工程", f"{family} 驱动器：{len(hits)} 个调用、{len(seen)} 个实例",
                level="info", evidence=f"FB {fb}"))
        if not families:
            out.append(self.finding(
                "全工程", "未配置 driver_calls.families，C04 无法判定", level="warn"))
        return out

    @staticmethod
    def _all_calls(ctx):
        out = []
        for blk in getattr(ctx, "blocks", []) or []:
            for net in getattr(blk, "networks", []) or []:
                for c in getattr(net, "calls", []) or []:
                    out.append((blk, net, c))
        return out

    @staticmethod
    def _callee(call) -> str:
        return call.get("callee", "") if isinstance(call, dict) else getattr(call, "callee", "")

    @staticmethod
    def _inst(call):
        return call.get("instance_db") if isinstance(call, dict) else getattr(call, "instance_db", None)

    @staticmethod
    def _connected(call, name: str) -> bool:
        pins = call.get("pins") if isinstance(call, dict) else getattr(call, "pins", None)
        pin = (pins or {}).get(name)
        if pin is None:
            return False
        if isinstance(pin, dict):
            return bool(pin.get("connected")) and bool(pin.get("source"))
        return bool(getattr(pin, "connected", False)) and bool(getattr(pin, "source", None))
