"""A02 安全区框架块编号必须与区号对应。

依据《02.SafeOB 安全程序解析》①-2 编号对照表：
    `编号 = 10000 + 区号×1000 + 偏移`（Call 0 / In 1 / Out 2）
    SafetyZone01 → FC11000 / FB11001 / FB11002
    SafetyZone20 → FC30000 / FB30001 / FB30002

口径：缺块由 R08/A01 报，本规则只判“已有块的编号对不对”；一个区一条 error，
      最后一条 info 给出全部编号，避免“通过=空转”。
"""

from __future__ import annotations

from ..base import Rule, RuleContext
from ...ir import Finding
from ..safety_util import zone_map


class A02SafetyBlockNumbers(Rule):
    id = "A02"
    title = "安全区框架块编号必须与区号对应（10000 + 区号×1000 + 偏移）"
    level = "warn"
    checkpoints = [27]
    basis = "《02.SafeOB 安全程序解析》A20：SafetyZoneNN 的 _Call/_In/_Out 编号应为 1NN00/1NN01/1NN02"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("safety_numbers") or {}
        pattern = cfg.get("zone_regex") or r"SafetyZone(\d+)_(Call|In|Out)"
        base = int(cfg.get("block_number_base", 10000))
        step = int(cfg.get("block_number_step", 1000))
        offsets = cfg.get("suffix_offsets") or {"Call": 0, "In": 1, "Out": 2}

        zones = zone_map(ctx.blocks, pattern)
        if not zones:
            return [self.finding(
                "全工程", "未识别到任何安全区块，无法核对编号", level="warn",
                evidence=f"分区正则 {pattern}")]

        out: list[Finding] = []
        checked = bad = 0
        detail: list[str] = []
        for n in sorted(zones):
            expect = {s: base + n * step + int(off) for s, off in offsets.items()}
            row = [f"{n:02d}"]
            for suffix, want in expect.items():
                blk = zones[n].get(suffix)
                if blk is None:
                    row.append(f"{suffix}=缺")
                    continue
                checked += 1
                try:
                    actual = int(getattr(blk, "number", 0))
                except (TypeError, ValueError):
                    actual = -1
                row.append(f"{suffix}={actual}")
                if actual != want:
                    bad += 1
                    out.append(self.finding(
                        getattr(blk, "name", "") or f"SafetyZone{n:02d}_{suffix}",
                        f"编号 {actual} 与区号不对应，应为 {want}",
                        level="error",
                        evidence=f"公式 {base} + {n}×{step} + {offsets[suffix]} = {want}"))
            detail.append("/".join(row))

        out.append(self.finding(
            "全工程",
            f"核对安全区块编号 {checked} 个，符合 {checked - bad} 个",
            level="info", evidence="；".join(detail)))
        return out
