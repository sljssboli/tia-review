"""机器人工艺位 RobotTechnology 必须符合位定义

依据 Q/ME/BD—GZ013 V1.3 5.7：
调用机器人块时按功能定义填写 RobotTechnology（bit0 点焊、bit1 视觉、bit2 视觉引导、bit3 螺柱焊、bit4 一体式水气排、bit5 气压检测）

判定（由 lad 记录在 `Network.facts["pinc"]` 的管脚常量驱动）：
  * 常量二进制中**出现位定义表以外的高位** → warn（标准未定义，需人工确认）
  * 常量 == 0                             → info（“0 代表无”，合法）
  * 其余                                  → info（按位表解码输出，便于人工核对）
  * 全工程一个该管脚都没找到              → warn（防空转，坑 26）
"""

from __future__ import annotations

from ..base import Rule, RuleContext
from ...ir import Finding
from ..consts import to_int



class R11RobotTechnology(Rule):
    id = "R11"
    title = "机器人工艺位 RobotTechnology 必须符合位定义"
    level = "warn"
    checkpoints = [65]
    basis = "Q/ME/BD—GZ013 V1.3 5.7"
    author = "lead"
    status = "enabled"
    category = "机器人程序"
    requires = ("lad",)

    PIN = "RobotTechnology"

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("robot_pins") or {}
        spec = (cfg.get("pins") or {}).get(self.PIN) or {}
        bits = {int(k): v for k, v in (spec.get("bits") or {}).items()}
        if not bits:
            return []
        max_bit = max(bits)
        mask = (1 << (max_bit + 1)) - 1

        out: list[Finding] = []
        found = over = 0
        for blk in ctx.blocks:
            for net in getattr(blk, "networks", []) or []:
                pinc = (net.facts or {}).get("pinc") or {}
                for value in pinc.get(self.PIN, []):
                    found += 1
                    try:
                        iv = to_int(value)
                    except Exception:
                        out.append(self.finding(
                            blk.name, f"`{self.PIN}` 的值 {value!r} 无法解析为整数",
                            level="warn", network=net.index))
                        continue
                    on = [bits[b] for b in sorted(bits) if iv >> b & 1]
                    weird = [b for b in range(32) if b > max_bit and iv >> b & 1]
                    if weird:
                        over += 1
                        out.append(self.finding(
                            blk.name,
                            f"`{self.PIN}` = {iv} 置了位定义表以外的位 {weird}",
                            level="warn", network=net.index,
                            evidence=f"已定义位 0..{max_bit}；已置位含义：{on or '无'}"))
                    else:
                        out.append(self.finding(
                            blk.name,
                            f"`{self.PIN}` = {iv}（{'、'.join(on) if on else '全部为 0'}）",
                            level="info", network=net.index))

        if found == 0:
            out.append(self.finding(
                "全工程", f"未找到 `{self.PIN}` 管脚的常量赋值（规则空转）",
                level="warn", evidence=f"管脚名 {self.PIN}"))
        else:
            out.append(self.finding(
                "全工程",
                f"`{self.PIN}` 共 {found} 处，其中越界 {over} 处",
                level="info"))
        return out
