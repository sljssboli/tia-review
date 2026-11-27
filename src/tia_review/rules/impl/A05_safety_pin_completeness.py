"""A05 安全设备系统块必填管脚必须完整。

依据《02.SafeOB 安全程序解析》③ 管脚标准：
    ESTOP1：E_STOP / ACK_NEC / ACK / TIME_DEL
    SFDOOR：IN1 / IN2 / QBAD_IN1 / QBAD_IN2 / OPEN_NEC / ACK_NEC / ACK
    MUT_P ：FREE / ENABLE / QBAD_MUT / ACK / DISCTIM1 / DISCTIM2 / STOP

口径：管脚数据由解析层落入 `Network.facts["part_pins"]`（规则不碰 XML）；
      未接线的必填管脚 → error；一个实例一条，实例名 + 网络号进证据。
"""

from __future__ import annotations

from ..base import Rule, RuleContext
from ...ir import Finding
from ..safety_util import clean_instance, iter_part_pins


class A05SafetyPinCompleteness(Rule):
    id = "A05"
    title = "安全设备系统块（ESTOP1/SFDOOR/MUT_P）必填管脚必须完整"
    level = "error"
    checkpoints = [22, 23, 24]
    basis = "《02.SafeOB 安全程序解析》A05/A06/A07/A08：ESTOP1、SFDOOR、MUT_P 必填管脚与 ACK 复位管脚"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("safety_pins") or {}
        spec = cfg.get("system_blocks") or {}
        if not spec:
            return []

        out: list[Finding] = []
        counts: dict[str, int] = {}
        bad = 0
        for blk in ctx.blocks:
            for net, name, inst, pins in iter_part_pins(blk):
                rule = spec.get(name)
                if not rule:
                    continue
                counts[name] = counts.get(name, 0) + 1
                missing = [p for p in (rule.get("required") or [])
                           if not (pins.get(p) or {}).get("source")]
                if missing:
                    bad += 1
                    out.append(self.finding(
                        getattr(blk, "name", ""),
                        f"{name} 实例 {clean_instance(inst)} 缺少必填管脚：" + "、".join(missing),
                        level="error", network=net,
                        evidence=f"网络 {net}；已接 {len(pins)} 个管脚"))

        total = sum(counts.values())
        if total == 0:
            out.append(self.finding(
                "全工程", "未识别到任何 ESTOP1/SFDOOR/MUT_P 实例，管脚完整性无法判定",
                level="warn", evidence="解析结果中无对应 Part；可能是未导出安全程序"))
        else:
            detail = "、".join(f"{k} {v}" for k, v in sorted(counts.items()))
            out.append(self.finding(
                "全工程",
                f"检查安全系统块 {total} 个实例，管脚齐全 {total - bad} 个",
                level="info", evidence=detail + f"；必填管脚类型 {len(spec)} 种"))
        return out
