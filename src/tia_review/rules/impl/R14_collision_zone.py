"""R14 机器人干涉区必须一对一（同一区号不得接多台机器人）。

依据 §5.4：「每台机器人的任意一个干涉区编号只能一对一，不能一对多」，模板预设上限 24 个区。

实测形态：
  * 功能块 `LQrcar_CollisionToCollision`（8 个机器人实例块各调 1 次）
  * 管脚 `Collision_Zon1_IN … Collision_Zon8_IN`，每路接一个**对方机器人**的
    `Robot.Collision_Zone_Out`（UDT `Robot_Collision`）
  * 因此“一对多”= 同一个区号上接了**多台不同的对方机器人**

判定：
  1. 同一机器人同一区号接入 >1 台不同机器人 → error（一对多）
  2. 区号 > 模板上限（默认 24）→ error
  3. 接入的对方机器人 = 自己 → warn（自锁，无意义）
  4. 不静默：输出每个机器人每个区号接的是哪台机器人（info），并汇总计数
"""

from __future__ import annotations

import collections
import re

from ..base import Rule, RuleContext
from ...ir import Finding

ROBOT_RX = re.compile(r"RF\d+[A-Za-z0-9_]*_R\d+|RF\d+[A-Za-z0-9_]*")


class R14CollisionZone(Rule):
    id = "R14"
    title = "机器人干涉区必须一对一（同一区号不得接多台机器人）"
    level = "error"
    checkpoints = [61]
    basis = "Q/ME/BD—GZ013 V1.3 §5.4：同一干涉区编号只能一对一"
    author = "lead"
    status = "enabled"
    category = "机器人程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("collision_zone") or {}
        if not cfg:
            return []
        fn_rx = re.compile(cfg.get("fn_regex") or r"(?i)collisiontocollision")
        pin_rx = re.compile(cfg.get("pin_regex") or r"(?i)Collision_Zon(\d+)_IN")
        max_zone = int(cfg.get("max_zones") or 24)

        out: list[Finding] = []
        calls = 0
        unused = 0
        pairs: dict[str, dict[int, set]] = collections.defaultdict(lambda: collections.defaultdict(set))
        for blk in ctx.blocks:
            own = self._robot_of(blk.name)
            for net in getattr(blk, "networks", []) or []:
                for call in getattr(net, "calls", []) or []:
                    if not fn_rx.search(getattr(call, "callee", "") or ""):
                        continue
                    calls += 1
                    for pin_name, pin in (call.pins or {}).items():
                        m = pin_rx.search(pin_name)
                        if not m:
                            continue
                        zone = int(m.group(1))
                        src = (pin.source or "").strip()
                        other = self._robot_of(src) or src[:40] or "(未连接)"
                        if zone > max_zone:
                            out.append(self.finding(
                                blk.name,
                                f"干涉区号 {zone} 超出模板上限 {max_zone}",
                                level="error", network=net.index,
                                evidence=f"管脚 {pin_name}"))
                        if own and other == own:
                            out.append(self.finding(
                                blk.name,
                                f"区号 {zone} 接的是自己（{own}）",
                                level="warn", network=net.index, evidence=f"管脚 {pin_name}"))
                        pairs[blk.name][zone].add(other)

        for blk_name in sorted(pairs):
            for zone in sorted(pairs[blk_name]):
                others = sorted(pairs[blk_name][zone])
                if len(others) > 1:
                    out.append(self.finding(
                        blk_name,
                        f"干涉区 {zone} 接了 {len(others)} 台不同机器人（一对多）",
                        level="error",
                        evidence="、".join(others)))
                if others == ["(未连接)"]:
                    unused += 1
                    continue
                out.append(self.finding(
                    blk_name,
                    f"干涉区 {zone} → {others[0] if len(others) == 1 else '、'.join(others)}",
                    level="info"))

        out.append(self.finding(
            "全工程",
            f"识别 CollisionToCollision 调用 {calls} 处，涉及机器人 {len(pairs)} 台；未接区号 {unused} 个",
            level="info",
            evidence="若为 0，说明功能块名或管脚名与本工程不符（规则空转）"))
        return out

    def _robot_of(self, text: str) -> str:
        m = ROBOT_RX.search(text or "")
        return m.group(0).rstrip("_") if m else ""
