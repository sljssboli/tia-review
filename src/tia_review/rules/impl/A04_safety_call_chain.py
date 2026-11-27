"""A04 安全区调用链必须完整。

依据《02.SafeOB 安全程序解析》② 唯一执行链：
    OB10000（FOB_Rtg1 50ms）→ FB10000（SafetyMain_Rtg1）
        → SafetyZoneNN_Call → SafetyZoneNN_In / _Out

判定：
  1. 每个 `_Call` 必须调用**本区** `_In` 与 `_Out`（A15），调错区也报；
  2. `SafetyMain_Rtg1` 必须调用全部 `_Call`（A16），否则该区逻辑不执行；
  3. 有 FOB 时，FOB 必须调用 `SafetyMain_Rtg1`（A18）。
不静默：FOB 属固有导出缺口（TIA 语言限制），缺 FOB 只记 warn 并说明无法判定。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding
from ..safety_util import block_calls, zone_map


class A04SafetyCallChain(Rule):
    id = "A04"
    title = "安全区调用链必须完整（_Call 调本区 In/Out，SafetyMain_Rtg1 调全部 _Call）"
    level = "error"
    checkpoints = [27]
    basis = "《02.SafeOB 安全程序解析》A15/A16/A18：_Call→_In/_Out、SafetyMain_Rtg1→各 _Call、FOB→SafetyMain_Rtg1"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("safety_chain") or {}
        pattern = cfg.get("zone_regex") or r"SafetyZone(\d+)_(Call|In|Out)"
        main_name = cfg.get("main_block") or "SafetyMain_Rtg1"
        fob_rx = re.compile(cfg.get("fob_name_regex") or r"FOB_Rtg")

        zones = zone_map(ctx.blocks, pattern)
        if not zones:
            return [self.finding(
                "全工程", "未识别到任何安全区块，调用链无法判定", level="warn")]

        blocks = {getattr(b, "name", ""): b for b in ctx.blocks}
        out: list[Finding] = []
        zone_ok = 0

        # ① _Call → 本区 _In/_Out
        for n in sorted(zones):
            call_blk = zones[n].get("Call")
            if call_blk is None:
                continue
            callees = {c.callee for c in block_calls(call_blk)}
            miss = [s for s in ("In", "Out")
                    if f"SafetyZone{n:02d}_{s}" not in callees]
            if miss:
                out.append(self.finding(
                    getattr(call_blk, "name", ""),
                    "未调用本区：" + "、".join(f"SafetyZone{n:02d}_{s}" for s in miss),
                    level="error", evidence="A15：_Call 只应做两件事——调本区 _In、_Out"))
            else:
                zone_ok += 1
            wrong = [c for c in callees
                     if re.fullmatch(r"SafetyZone(\d+)_(In|Out)", c or "")
                     and not c.startswith(f"SafetyZone{n:02d}_")]
            if wrong:
                out.append(self.finding(
                    getattr(call_blk, "name", ""),
                    "调用了其他安全区的块：" + "、".join(sorted(wrong)),
                    level="error", evidence="A15：本区 _Call 不应跨区调用"))

        # ② SafetyMain_Rtg1 → 全部 _Call
        main = blocks.get(main_name)
        chain_ok = 0
        if main is None:
            out.append(self.finding(
                "全工程", f"未找到主安全块 `{main_name}`，调用链无法核对",
                level="warn"))
        else:
            main_callees = {c.callee for c in block_calls(main)}
            for n in sorted(zones):
                call_name = f"SafetyZone{n:02d}_Call"
                if call_name not in blocks:
                    continue
                if call_name in main_callees:
                    chain_ok += 1
                else:
                    out.append(self.finding(
                        main_name, f"未调用 `{call_name}`，该区安全逻辑不会执行",
                        level="error", evidence="A16：安全块必须接入 SafetyMain_Rtg1"))

        # ③ FOB → SafetyMain_Rtg1
        fob_required = bool(cfg.get("fob_check", True))
        fobs = [b for b in ctx.blocks if fob_rx.search(getattr(b, "name", "") or "")]
        if not fobs:
            if fob_required:
                out.append(self.finding(
                    "全工程",
                    "未发现 FOB（FOB_Rtg1 50ms / OB10000）导出——属固有导出缺口，执行链入口无法判定",
                    level="warn", evidence="AGENTS.md 坑 2/23：F 运行组 OB 不随块导出"))
            else:
                out.append(self.finding(
                    "全工程",
                    "FOB 不在检查范围（项目口径 fob_check=false），未导出属正常",
                    level="info", evidence="standards/safety_chain.json: fob_check=false"))
        elif main is not None:
            for fob in fobs:
                callees = {c.callee for c in block_calls(fob)}
                if main_name not in callees:
                    out.append(self.finding(
                        getattr(fob, "name", ""),
                        f"FOB 未调用 `{main_name}`，安全程序整体不会执行",
                        level="error", evidence="A18：OB10000 必须调用主安全块"))

        out.append(self.finding(
            "全工程",
            f"安全区 _Call 链路 {zone_ok}/{len(zones)}，SafetyMain_Rtg1 调用安全区 {chain_ok}/{len(zones)}",
            level="info", evidence=f"FOB 识别 {len(fobs)} 个"))
        return out
