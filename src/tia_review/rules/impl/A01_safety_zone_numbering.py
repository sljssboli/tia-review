"""A01 安全区编号连续性与数量。

依据《02.SafeOB 安全程序解析》：
  * 安全区编号必须**从 01 开始连续**（A02）；
  * 数量不得超过模板上限（教材 01~20，模板上限 24，A03）。

口径：
  * 只认块名严格匹配 `SafetyZoneNN_(Call|In|Out)`，三件套完整性由 R08 判，本规则不重复报；
  * 识别不到任何安全区 → warn（不能把“空转”伪装成“通过”，见 AGENTS.md 坑 26）；
  * 每个异常区各报一条，最后一条 info 汇总识别结果。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding
from ..safety_util import zone_map


class A01SafetyZoneNumbering(Rule):
    id = "A01"
    title = "安全区编号必须从 01 开始连续，数量不超过模板上限"
    level = "warn"
    checkpoints = [27]
    basis = "《02.SafeOB 安全程序解析》A02/A03：安全区从 01 连续编号，教材 01~20 / 模板上限 24"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("safety_zones") or {}
        pattern = cfg.get("zone_regex") or r"SafetyZone(\d+)_(Call|In|Out)"
        start = int(cfg.get("zone_start", 1))
        soft_max = int(cfg.get("zone_template_max", 20))
        hard_max = int(cfg.get("zone_hard_max", 24))

        out: list[Finding] = []
        names: dict[str, int] = {}
        for b in ctx.blocks:
            name = getattr(b, "name", "") or ""
            if re.fullmatch(pattern, name):
                names[name] = names.get(name, 0) + 1
        for name, n in sorted(names.items()):
            if n > 1:
                out.append(self.finding(
                    "全工程", f"安全区块名 `{name}` 出现 {n} 次（同类块编号重复）",
                    level="error", evidence="同一安全区同一后缀只应有一个块"))

        zones = zone_map(ctx.blocks, pattern)
        if not zones:
            out.append(self.finding(
                "全工程",
                "未识别到任何安全区块（SafetyZoneNN_Call/In/Out）；可能是未导出安全程序或命名不符，无法判定",
                level="warn", evidence=f"分区正则 {pattern}"))
            return out

        nums = sorted(zones)
        if nums[0] != start:
            out.append(self.finding(
                f"安全区 {nums[0]:02d}",
                f"安全区编号未从 {start:02d} 开始（最小为 {nums[0]:02d}）",
                level="error"))
        missing = [n for n in range(start, nums[-1] + 1) if n not in zones]
        if missing:
            out.append(self.finding(
                "全工程",
                "安全区编号不连续，缺少：" + "、".join(f"{n:02d}" for n in missing),
                level="warn", evidence=f"已识别 {', '.join(f'{n:02d}' for n in nums)}"))

        if len(nums) > hard_max:
            out.append(self.finding(
                "全工程", f"安全区数量 {len(nums)} 超过模板上限 {hard_max}",
                level="error", evidence=f"教材上限 {soft_max} / 模板上限 {hard_max}"))
        elif len(nums) > soft_max:
            out.append(self.finding(
                "全工程", f"安全区数量 {len(nums)} 超过教材上限 {soft_max}（模板上限 {hard_max}）",
                level="warn"))

        out.append(self.finding(
            "全工程",
            f"识别安全区 {len(nums)} 个：" + ", ".join(f"{n:02d}" for n in nums),
            level="info",
            evidence=f"安全区块 {sum(len(v) for v in zones.values())} 个；上限 {soft_max}/{hard_max}"))
        return out
