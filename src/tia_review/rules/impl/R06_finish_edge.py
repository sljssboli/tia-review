"""R06 机器人相关完工信号：置位条件里必须有且只有一个上升沿，且位于最后。

依据 §8.7-1，并按业主口径修正：
  * **只有机器人相关**的完工信号必须有上升沿；
  * 其他完工类置位语句可按实际情况不加（标准原文“所有工位完工信号”描述不准确）。

判定（由 lad 采集的 `set:<目标>` 事实驱动）：
  * 目标匹配机器人模式，且 `edge_count == 0`        → error（缺上升沿）
  * 目标匹配机器人模式，且 `edge_count > 1`          → error（多个上升沿）
  * 目标匹配机器人模式，且 `terms_after_edge > 0`    → error（上升沿后还有条件）
  * 非机器人目标                                     → 完全不判，只计数
  * 匹配到 0 个机器人目标                            → info（防“空转”，坑 26）
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding


class R06FinishEdge(Rule):
    id = "R06"
    title = "机器人相关完工信号置位：上升沿唯一且在最后"
    level = "error"
    checkpoints = [65]
    basis = "Q/ME/BD—GZ013 V1.3 §8.7-1（按业主确认：仅机器人相关完工信号必须有上升沿）"
    author = "lead"
    status = "enabled"
    category = "机器人程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("finish_edge") or {}
        if not cfg:
            return []
        rx = re.compile(cfg.get("match", {}).get("target_regex") or r"(?i)robot")
        exempt = set(cfg.get("exempt_targets") or [])
        finish_rx = re.compile(r"(?i)finish")
        strict = bool(cfg.get("strict_edge_required", True))

        out: list[Finding] = []
        robot_targets = 0
        other_finish = 0
        for blk in ctx.blocks:
            for net in getattr(blk, "networks", []) or []:
                for key, v in (net.facts or {}).items():
                    if not key.startswith("set:"):
                        continue
                    target = key[4:]
                    if not finish_rx.search(target):
                        continue
                    if not rx.search(target):
                        other_finish += 1          # 非机器人：不判
                        continue
                    if target in exempt:
                        continue
                    robot_targets += 1
                    edges = int(v.get("edge_count") or 0)
                    after = int(v.get("terms_after_edge") or 0)
                    terms = int(v.get("terms") or 0)
                    where = f"{blk.name} / 网络 {net.index}"

                    if edges == 0:
                        level = "error" if strict else "info"
                        out.append(self.finding(
                            blk.name, f"机器人完工信号 `{target}` 的置位条件里没有上升沿",
                            level=level, network=net.index,
                            evidence=f"{where}；条件项 {terms}"))
                    elif edges > 1:
                        out.append(self.finding(
                            blk.name,
                            f"机器人完工信号 `{target}` 有 {edges} 个上升沿（应只有 1 个且在最末）",
                            level="error", network=net.index,
                            evidence=f"{where}；条件项 {terms}"))
                    elif after > 0:
                        out.append(self.finding(
                            blk.name,
                            f"机器人完工信号 `{target}` 的上升沿之后还有 {after} 个条件",
                            level="error", network=net.index,
                            evidence=f"{where}；条件项 {terms}"))

        out.append(self.finding(
            "全工程",
            f"机器人完工信号 {robot_targets} 条（受本规则约束）；"
            f"其他完工类置位 {other_finish} 条（按标准不判）",
            level="info",
            evidence=f"机器人识别条件：{rx.pattern}"))
        return out
