"""R10 完工信号必须使用置位/复位指令，且不得与普通线圈混用。

依据 §6.1.2：「Job_Finish 信号使用置复位指令」。

判定（由 lad 记录的 `set:<目标>` 事实驱动，含 `kind`）：
  1. 同一完工信号**既用普通线圈又用 S/R** → error（两种写法互相覆盖，逻辑必然冲突）
  2. 同一完工信号全部用普通线圈           → info（标准只对 Job_Finish 明确要求 S/R，交由人工确认）
  3. 同一完工信号全部用 S/R               → info（合规）
  4. 匹配到 0 个                           → info（防空转，坑 26）
"""

from __future__ import annotations

import collections
import re

from ..base import Rule, RuleContext
from ...ir import Finding


class R10FinishInstruction(Rule):
    id = "R10"
    title = "完工信号必须使用置位/复位指令，且不得与普通线圈混用"
    level = "error"
    checkpoints = [44, 65]
    basis = "Q/ME/BD—GZ013 V1.3 §6.1.2：Job_Finish 信号使用置复位指令"
    author = "lead"
    status = "enabled"
    category = "完成信号"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("finish_instruction") or {}
        if not cfg:
            return []
        trx = re.compile(cfg.get("target_regex") or r"(?i)job_?finish")
        set_kinds = set(cfg.get("set_kinds") or ["SCoil", "RCoil"])
        coil_kinds = set(cfg.get("coil_kinds") or ["Coil"])

        usage: dict[str, collections.Counter] = {}
        place: dict[str, list[str]] = {}
        for blk in ctx.blocks:
            for net in getattr(blk, "networks", []) or []:
                for key, v in (net.facts or {}).items():
                    if not key.startswith("set:"):
                        continue
                    target = key[4:]
                    if not trx.search(target):
                        continue
                    kind = v.get("kind") or "?"
                    usage.setdefault(target, collections.Counter())[kind] += 1
                    place.setdefault(target, []).append(f"{blk.name}#{net.index}")

        out: list[Finding] = []
        for target in sorted(usage):
            c = usage[target]
            kinds = set(c)
            has_coil = bool(kinds & coil_kinds)
            has_set = bool(kinds & set_kinds)
            detail = "、".join(f"{k}×{v}" for k, v in sorted(c.items()))
            where = "；".join(place[target][:4])
            if has_coil and has_set:
                out.append(self.finding(
                    target,
                    f"完工信号同时使用普通线圈与置复位指令（{detail}），两种写法会互相覆盖",
                    level="error",
                    evidence=where))
            elif has_coil:
                out.append(self.finding(
                    target,
                    f"完工信号仅使用普通线圈（{detail}），标准 6.1.2 要求使用置复位指令",
                    level="info",
                    evidence=where))
            else:
                out.append(self.finding(
                    target, f"完工信号使用置复位指令（{detail}）", level="info", evidence=where))

        out.append(self.finding(
            "全工程",
            f"完工类信号 {len(usage)} 个；其中混用 {sum(1 for t in usage if (set(usage[t]) & coil_kinds) and (set(usage[t]) & set_kinds))} 个",
            level="info",
            evidence=f"识别条件 {trx.pattern}"))
        return out
