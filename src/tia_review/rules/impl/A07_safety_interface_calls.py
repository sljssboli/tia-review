"""A07 安全接口转换块必须被调用。

依据《02.SafeOB 安全程序解析》：
  * FC9900 CallInterfaceSafeToStnd：安全 → 普通（触摸屏显示 / 报警）；
  * FC9901 CallInterfaceStndToSafe：普通 → 安全（普通信号进安全逻辑前必须转换）。
  * A19：安全接口转换块未被调用（建了不调度 = 等于没写）。

口径：块本身缺失由 A03 报；本规则只判“存在但没人调用”，级别 warn（A19）。
"""

from __future__ import annotations

from ..base import Rule, RuleContext
from ...ir import Finding
from ..safety_util import call_counts


class A07SafetyInterfaceCalls(Rule):
    id = "A07"
    title = "安全接口转换块（FC9900/FC9901）必须被调用"
    level = "warn"
    checkpoints = [29]
    basis = "《02.SafeOB 安全程序解析》A19：CallInterfaceSafeToStnd / CallInterfaceStndToSafe 必须被调用"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("safety_chain") or {}
        wanted = list(cfg.get("interface_blocks") or [])
        if not wanted:
            return []

        blocks = {getattr(b, "name", ""): b for b in ctx.blocks}
        counts = call_counts(ctx.blocks)
        out: list[Finding] = []
        called = 0
        for name in wanted:
            if name not in blocks:
                out.append(self.finding(
                    "全工程", f"安全接口块 `{name}` 不存在，无法核对调用（见 A03）",
                    level="warn"))
                continue
            callers = counts.get(name) or []
            if callers:
                called += 1
                out.append(self.finding(
                    "全工程", f"`{name}` 被调用 {len(callers)} 处",
                    level="info", evidence="调用者：" + "、".join(sorted(set(callers)))))
            else:
                out.append(self.finding(
                    name, f"安全接口转换块 `{name}` 未被任何块调用（安全↔普通信号不会转换）",
                    level="warn", evidence="A19：建了块但未调度"))

        out.append(self.finding(
            "全工程", f"安全接口块调用检查 {called}/{len(wanted)} 通过",
            level="info", evidence="FC9900 安全→普通 / FC9901 普通→安全"))
        return out
