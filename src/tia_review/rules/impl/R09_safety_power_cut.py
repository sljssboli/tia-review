"""R09 阀岛安全24V输出：安全不满足必须立即切断。

依据 §8.12 要求1/要求3（业主口径：规则就是一句话——安全不满足，安全电立刻切断）：
  * 要求1：安全设备信号必须串入该工位**安全24V电**的控制逻辑；
  * 要求3：所有阀动作逻辑里不允许延时接通。

判定（对每个 `*_Safety_Power` 输出的赋值语句）：
  1. 驱动条件里**没有任何安全信号** → error（安全不满足也不会切断，如 `:= TRUE`）
  2. 驱动条件里出现**定时器/延时**       → error（不能立刻切断）
  3. 不静默：每个输出一条 info（含/不含安全信号、是否带延时），并汇总计数
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding


class R09SafetyPowerCut(Rule):
    id = "R09"
    title = "阀岛安全24V输出：安全不满足必须立即切断"
    level = "error"
    checkpoints = [61]
    basis = "Q/ME/BD—GZ013 V1.3 §8.12-要求1（安全信号须串入安全24V）与要求3（不允许延时接通）"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("safety_power") or {}
        if not cfg:
            return []
        trx = re.compile(cfg.get("target_regex") or r"_Safety_Power")
        srx = re.compile(cfg.get("safety_signal_regex") or r"(?i)powerOn")
        drx = re.compile(cfg.get("delay_regex") or r"(?i)TON")
        allow_true = bool(cfg.get("allow_constant_true"))

        out: list[Finding] = []
        total = with_safety = zero_safety = delayed = 0
        for blk in ctx.blocks:
            for net in getattr(blk, "networks", []) or []:
                for st in getattr(net, "statements", []) or []:
                    if st.startswith("//") or ":=" not in st:
                        continue
                    head, cond = st.split(":=", 1)
                    if not trx.search(head):
                        continue
                    total += 1
                    cond = cond.rsplit(";", 1)[0].strip()
                    if cond.strip() in ("?",) or "未解析" in st:
                        out.append(self.finding(
                            blk.name,
                            f"安全电输出 {head.strip()} 的驱动条件**未解析**，无法判定（不是违规）",
                            level="warn", network=net.index,
                            evidence="解析器没能还原该 Coil 的输入条件"))
                        continue
                    has_safety = bool(srx.search(cond))
                    has_delay = bool(drx.search(cond))
                    const_true = cond.strip().upper() in ("TRUE", "1")
                    if has_safety:
                        with_safety += 1
                    else:
                        zero_safety += 1
                    if has_delay:
                        delayed += 1

                    where = f"{blk.name} / 网络 {net.index}"
                    if const_true and not allow_true:
                        out.append(self.finding(
                            blk.name,
                            f"安全电输出 {head.strip()} 恒为 TRUE：驱动条件里没有任何安全信号，安全不满足也不会切断",
                            level="error", network=net.index, evidence=where))
                    elif not has_safety:
                        out.append(self.finding(
                            blk.name,
                            f"安全电输出 {head.strip()} 的驱动条件里没有安全信号，安全不满足时无法切断",
                            level="error", network=net.index,
                            evidence=f"{where}；条件：{cond[:80]}"))
                    if has_delay:
                        out.append(self.finding(
                            blk.name,
                            f"安全电输出 {head.strip()} 的驱动条件里存在延时元件，无法“立刻切断”",
                            level="error", network=net.index,
                            evidence=f"{where}；条件：{cond[:80]}"))
                    if has_safety and not has_delay:
                        out.append(self.finding(
                            blk.name,
                            f"安全电输出 {head.strip()}：条件含安全信号、无延时",
                            level="info", network=net.index))

        out.append(self.finding(
            "全工程",
            f"识别安全电输出 {total} 个；含安全信号 {with_safety}，无安全信号 {zero_safety}，带延时 {delayed}",
            level="info",
            evidence=f"识别条件 {trx.pattern}"))
        return out
