"""A12 安全程序内不得引用通用调试/屏蔽位。

安全程序（02.SafeOB 下的 F 块）只能使用安全相关数据。`UserDebugSafetyDB` 之类
普通 GlobalDB 不是安全数据，一旦参与安全状态判定，就可能被 HMI/在线强制置位，
把“急停未复位/邻机不安全”伪装成 OK。

本规则按块聚合报 warn：列出引用次数、网络号和前几条语句，避免 11 条刷屏。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding


class A12SafetyDebug(Rule):
    id = "A12"
    title = "安全程序内不得引用通用调试/屏蔽位"
    level = "warn"
    checkpoints = [61]
    basis = "安全程序只能使用安全相关数据；通用 DB 不能参与安全状态判定"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("safety_debug") or {}
        group = cfg.get("safety_group") or "02.SafeOB"
        patterns = [re.compile(p) for p in (cfg.get("patterns") or ["UserDebug"])]
        limit = int(cfg.get("max_evidence") or 3)

        out: list[Finding] = []
        blocks_hit = 0
        stmts_hit = 0
        for blk in ctx.blocks:
            if not (getattr(blk, "group_path", "") or "").startswith(group):
                continue
            hits = []
            for net in getattr(blk, "networks", []) or []:
                for st in getattr(net, "statements", []) or []:
                    if any(p.search(st or "") for p in patterns):
                        hits.append((getattr(net, "index", 0), st))
            if not hits:
                continue
            blocks_hit += 1
            stmts_hit += len(hits)
            nets = sorted({n for n, _ in hits})
            out.append(self.finding(
                getattr(blk, "name", ""),
                f"安全块引用通用调试位 {len(hits)} 处（网络 {nets}）",
                level="warn", network=nets[0] if nets else None,
                evidence=" | ".join(s for _, s in hits[:limit]) +
                         (" | …" if len(hits) > limit else "")))

        if blocks_hit == 0:
            out.append(self.finding(
                "全工程", "安全程序内未发现通用调试位引用（通过）", level="info"))
        else:
            out.append(self.finding(
                "全工程", f"安全调试位检查：{blocks_hit} 个安全块、{stmts_hit} 条语句命中",
                level="info"))
        return out
