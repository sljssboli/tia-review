"""G02 Graph 步数/空步/步号/分支结构。

评审表 63。结构项复用解析层已经写入 `Block.warnings` 的 `W-GRAPH:W0xx`：

  * W010 端点、W011 孤立步、W012 分支基数、W013 步→步、W014 未知限定符；
  * 步号连续：从 1 到最大步号不得缺号；
  * 空步：无动作且无监控/互锁 = 完全空步（warn）；只有监控/互锁 = 只监控步（info，
    是否允许由工艺确认，`allow_monitor_only_steps` 默认 true）；
  * 步数范围：只认 `graph_steps.json` 的 `step_ranges`/`default_range`；未配置时只输出
    实测步数 info，**不拍脑袋用 5–40**。
"""

from __future__ import annotations

from ..base import Rule, RuleContext
from ...ir import Finding


class G02GraphSteps(Rule):
    id = "G02"
    title = "Graph 步数、空步、步号连续性与分支结构"
    level = "warn"
    checkpoints = [63]
    basis = "评审表 63：Graph 步数量和分配是否符合标准（特殊工艺除外）"
    author = "lead"
    status = "enabled"
    category = "Graph程序"
    requires = ("graph",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("graph_steps") or {}
        root = cfg.get("root") or "05.UserProgram"
        language = cfg.get("language") or "GRAPH"
        ranges = cfg.get("step_ranges") or {}
        default_range = cfg.get("default_range")
        exceptions = set(cfg.get("exceptions") or {})
        allow_monitor_only = bool(cfg.get("allow_monitor_only_steps", True))
        check_numbers = bool(cfg.get("check_step_numbers", True))

        graphs = [b for b in getattr(ctx, "blocks", []) or []
                  if (getattr(b, "group_path", "") or "").startswith(root)
                  and (getattr(b, "language", "") or "") == language
                  and getattr(b, "graph", None) is not None]
        if not graphs:
            return [self.finding(
                "全工程", f"未识别到 {root} 下的 {language} 块，G02 无法判定",
                level="warn", evidence=f"language={language}")]

        out: list[Finding] = []
        issue_total = 0
        ranged = 0
        for blk in graphs:
            g = blk.graph
            steps = list(getattr(g, "steps", []) or [])
            nums = sorted(s.number for s in steps)
            actionless = [s.number for s in steps if not s.actions]
            empty = [s.number for s in steps
                     if not s.actions and not s.supervisions and not s.interlocks]

            issues = [w[len("W-GRAPH:"):] for w in (getattr(blk, "warnings", []) or [])
                      if w.startswith("W-GRAPH:W0")]
            for issue in issues:
                issue_total += 1
                out.append(self.finding(
                    blk.name, f"Graph 结构问题：{issue}", level="warn",
                    evidence="复用 parse/graph.validate 的 W-GRAPH"))
            for w in (getattr(blk, "warnings", []) or []):
                if w.startswith("W-GRAPH-PARSE-FAIL"):
                    issue_total += 1
                    out.append(self.finding(
                        blk.name, f"Graph 解析失败：{w}", level="warn"))

            if check_numbers and steps:
                gaps = [n for n in range(1, max(nums) + 1) if n not in nums]
                if nums[0] != 1 or gaps:
                    issue_total += 1
                    out.append(self.finding(
                        blk.name, f"Graph 步号不连续：起始 {nums[0]}，缺号 {gaps}",
                        level="warn", evidence=f"步号 {nums}"))

            if empty:
                issue_total += 1
                shown = empty[:20]
                out.append(self.finding(
                    blk.name,
                    f"Graph 有 {len(empty)} 个完全空步（无动作/监控/互锁）：{shown}"
                    + ("…" if len(empty) > 20 else ""),
                    level="warn", evidence="空步定义：无动作且无监控/互锁"))

            if actionless and not empty:
                out.append(self.finding(
                    blk.name,
                    f"Graph 有 {len(actionless)} 个无动作步，但含监控/互锁：{actionless[:20]}",
                    level="info", evidence="只监控步是否算空步待工艺确认"))
            elif actionless and empty and allow_monitor_only:
                out.append(self.finding(
                    blk.name,
                    f"Graph 另有 {len(actionless) - len(empty)} 个只监控步（含监控/互锁）",
                    level="info"))

            rng = ranges.get(blk.name) or default_range
            if rng and blk.name not in exceptions:
                ranged += 1
                lo, hi = int(rng[0]), int(rng[1])
                if not (lo <= len(steps) <= hi):
                    issue_total += 1
                    out.append(self.finding(
                        blk.name, f"Graph 步数 {len(steps)} 不在确认范围 {lo}–{hi}",
                        level="warn", evidence="standards/graph_steps.json"))

            out.append(self.finding(
                blk.name,
                f"Graph 结构：{len(steps)} 步、{len(getattr(g, 'transitions', []) or [])} 转换、"
                f"{len(getattr(g, 'branches', []) or [])} 分支、"
                f"{len(getattr(g, 'edges', []) or [])} 边；无动作 {len(actionless)}、"
                f"完全空 {len(empty)}；步数标准 {'已配置' if rng and blk.name not in exceptions else '未配置'}",
                level="info"))

        out.append(self.finding(
            "全工程",
            f"Graph 步数检查：{len(graphs)} 块；结构问题 {issue_total} 条；"
            f"步数范围已配置 {ranged} 块。"
            + ("（step_ranges 为空：只做结构检查，不判 5–40）" if not ranges and not default_range else ""),
            level="info", evidence="评审表 63；步数标准待 P0-4 口径"))
        return out
