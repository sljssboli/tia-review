"""D01 已人工确认无需检查项（豁免清单）。

背景：解析器对少数元件只记录 `unsupported_parts` 计数（CONCAT/S_Move/BLKMOV 等）。
其中一部分已经人工确认“不需要检查”，如果继续作为缺口报出，会长期产生噪声。
本规则把人工确认落成**可审计的静态清单**：

  * `standards/confirmed_ignore.json` 每项必须写 `elements`、`confirmed`、`reason`；
  * 已确认项：逐项输出 info（数量、涉及块数、确认依据），**不是静默跳过**；
  * 未列入清单的未支持元件：仍报 warn，要求人工确认或补入清单；
  * 清单按 `scope`（默认 05.UserProgram）生效，避免把别处的元件一并豁免。

2026-11-28 用户确认：
  * BLKMOV 已在 TIA 中人工检查，无需再查；
  * CONCAT/S_Move 用于故障报警/诊断名拼接，无需检查；
  * Graph marker 属设计内（语句在 Block.graph）。
"""

from __future__ import annotations

from collections import defaultdict

from ..base import Rule, RuleContext
from ...ir import Finding


class D01ConfirmedIgnore(Rule):
    id = "D01"
    title = "已人工确认无需检查项（豁免清单）"
    level = "warn"
    checkpoints = [61]
    basis = "人工确认记录：BLKMOV、CONCAT/S_Move、Graph marker；未列入清单的未支持元件仍报警告"
    author = "lead"
    status = "enabled"
    category = "调试与屏蔽"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("confirmed_ignore") or {}
        scope = cfg.get("scope") or "05.UserProgram"
        items = cfg.get("items") or []
        if not items:
            return [self.finding(
                "全工程", "未配置已确认豁免清单（standards/confirmed_ignore.json）",
                level="warn")]

        counts: dict[str, int] = defaultdict(int)
        blocks: dict[str, set[str]] = defaultdict(set)
        scoped = 0
        for blk in ctx.blocks:
            if not (getattr(blk, "group_path", "") or "").startswith(scope):
                continue
            scoped += 1
            name = getattr(blk, "name", "") or "?"
            for net in getattr(blk, "networks", []) or []:
                for key, n in (getattr(net, "unsupported_parts", {}) or {}).items():
                    counts[key] += n
                    blocks[key].add(name)

        if scoped == 0:
            return [self.finding(
                "全工程", f"未找到 scope={scope} 的块，豁免清单无法判定", level="warn")]

        out: list[Finding] = []
        covered: set[str] = set()
        for item in items:
            els = [e for e in (item.get("elements") or []) if e]
            if not els:
                continue
            n = sum(counts.get(e, 0) for e in els)
            where: set[str] = set()
            for e in els:
                where |= blocks.get(e, set())
            covered.update(els)
            out.append(self.finding(
                "全工程" if n else scope,
                f"已人工确认无需检查：{item.get('name') or item.get('key')}"
                f"（{'、'.join(els)}）共 {n} 处 / {len(where)} 块",
                level="info",
                evidence=f"确认人/时间：{item.get('confirmed', '?')}；原因：{item.get('reason', '')}"))

        uncovered = {k: v for k, v in counts.items() if k not in covered and v}
        if uncovered:
            detail = "、".join(f"{k} {v} 处" for k, v in sorted(uncovered.items()))
            out.append(self.finding(
                "全工程",
                f"仍有未确认的未支持元件：{detail}",
                level="warn",
                evidence="请人工确认后补入 standards/confirmed_ignore.json，或修正解析器"))
        else:
            out.append(self.finding(
                "全工程", "所有未支持元件均已在豁免清单中确认", level="info"))

        out.append(self.finding(
            "全工程",
            f"豁免清单检查：{scoped} 个块、{len(items)} 项确认、已覆盖 {len(covered)} 类元件",
            level="info"))
        return out
