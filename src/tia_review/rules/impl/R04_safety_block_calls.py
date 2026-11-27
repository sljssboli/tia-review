"""R04 安全设备必须调用标准系统块。

依据 Q/ME/BD—GZ013 V1.3：
  * 4.1.1 急停按钮   → 统一调用 `ESTOP1` 系统块
  * 4.2.1 光栅       → 统一调用 `MUT_P`  系统块
  * 4.3.1 扫描仪 / 4.4.1 安全门 → 统一调用 `SFDOOR` 系统块

判定：全工程统计各系统块调用次数（LAD 里以 `Part Name=<块名>` 出现，
     落在网络级 `unsupported_parts`），任一为 0 → error。

不静默：每个系统块都输出一条 info（调用次数），
       否则“没报错”无法区分“合规”与“规则空转”（坑 26）。
"""

from __future__ import annotations

from ..base import Rule, RuleContext
from ...ir import Finding


class R04SafetyBlockCalls(Rule):
    id = "R04"
    title = "安全设备必须调用标准系统块（ESTOP1 / MUT_P / SFDOOR）"
    level = "error"
    checkpoints = [61]
    basis = "Q/ME/BD—GZ013 V1.3：4.1.1 急停→ESTOP1；4.2.1 光栅→MUT_P；4.3.1/4.4.1 扫描仪与安全门→SFDOOR"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("safety_blocks") or {}
        items = cfg.get("blocks") or []
        if not items:
            return []

        # 全工程统计：Part 名 → 次数
        counts: dict[str, int] = {}
        blocks_scanned = 0
        for blk in ctx.blocks:
            blocks_scanned += 1
            for net in getattr(blk, "networks", []) or []:
                for name, n in (net.unsupported_parts or {}).items():
                    counts[name] = counts.get(name, 0) + int(n)

        out: list[Finding] = []
        for it in items:
            name = it.get("name") or ""
            if not name:
                continue
            names = [name] + list(it.get("aliases") or [])
            total = sum(counts.get(n, 0) for n in names)
            device = it.get("device") or name
            clause = it.get("clause") or ""
            if total == 0:
                out.append(self.finding(
                    "全工程",
                    f"未发现 {device} 调用标准系统块 `{name}`（标准 {clause} 要求统一调用）",
                    level="error",
                    evidence=f"已扫描 {blocks_scanned} 个代码块的全部网络",
                ))
            else:
                out.append(self.finding(
                    "全工程",
                    f"{device}：`{name}` 调用 {total} 处",
                    level="info",
                    evidence=f"标准 {clause}",
                ))

        out.append(self.finding(
            "全工程",
            f"扫描 {blocks_scanned} 个代码块，共识别系统块调用 "
            f"{sum(counts.get(n, 0) for it in items for n in [it.get('name')] + list(it.get('aliases') or []))} 处",
            level="info",
        ))
        return out
