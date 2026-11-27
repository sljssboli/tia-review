"""A08 安全区输出块必须包含安全 24V 输出。

依据《02.SafeOB 安全程序解析》A11 / 标准 8.12 要求1：
  每个 `SafetyZoneNN_Out` 必须把本区的安全电（`*_Safety_Power`）送出去，
  否则该区阀岛/驱动器没有受安全逻辑控制的 24V。

口径：
  * 只看 `_Out` 块里的赋值语句（`目标 := 条件;`），目标名匹配 `safe?ty_power`
    （兼容现场拼写 `Saftey`）；
  * 某区一个安全电输出都没有 → error；
  * 每区一条 info（输出个数），避免“通过=空转”。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding
from ..safety_util import zone_map


class A08SafetyZoneOutputs(Rule):
    id = "A08"
    title = "安全区输出块必须包含安全 24V 输出（*_Safety_Power）"
    level = "error"
    checkpoints = [28]
    basis = "《02.SafeOB 安全程序解析》A11：安全区输出块缺少安全电/安全启动输出；标准 8.12 要求1"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("safety_out") or {}
        pattern = cfg.get("zone_regex") or r"SafetyZone(\d+)_(Call|In|Out)"
        suffix = cfg.get("out_suffix") or "Out"
        signal_rx = re.compile(cfg.get("signal_regex") or r"(?i)sa(?:fety|ftey)_power")

        zones = zone_map(ctx.blocks, pattern)
        outs = {n: z.get(suffix) for n, z in zones.items() if z.get(suffix) is not None}
        if not outs:
            return [self.finding(
                "全工程", "未识别到任何安全区输出块（SafetyZoneNN_Out），无法判定",
                level="warn", evidence=f"分区正则 {pattern}")]

        out: list[Finding] = []
        total = 0
        for n in sorted(outs):
            blk = outs[n]
            hits = 0
            for net in getattr(blk, "networks", []) or []:
                for st in getattr(net, "statements", []) or []:
                    if ":=" not in st:
                        continue
                    head = st.split(":=", 1)[0]
                    if signal_rx.search(head):
                        hits += 1
            total += hits
            name = getattr(blk, "name", "") or f"SafetyZone{n:02d}_{suffix}"
            if hits == 0:
                out.append(self.finding(
                    name, "该区输出块未见安全 24V 输出（*_Safety_Power）",
                    level="error", evidence="A11：安全电未送出，阀岛/驱动器不受安全逻辑控制"))
            out.append(self.finding(
                name, f"安全 24V 输出 {hits} 个", level="info"))

        out.append(self.finding(
            "全工程", f"安全区 {len(outs)} 个，安全 24V 输出合计 {total} 个",
            level="info", evidence="按语句目标名匹配 safe?ty_power"))
        return out
