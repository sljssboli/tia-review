"""R07 完工信号必须由 MemoryDisplay FC 产生（检查 MemoryDisplay 的覆盖）。

业主定义（决定规则方向）：
  「完工信号在当前标准里就是**使用 MemoryDisplay 这个 FC 块写的**才算是完工信号。」

因此不能反过来查“名字像完工的置位有没有经过 MD”，那是把定义搞拧了；
正确做法是查 **MemoryDisplay 的覆盖**：
  1. 全工程一次调用都没有       → error（等于没有任何标准完工信号）
  2. 某个工位（以 `*MainDB` 界定）没有任何 MD 调用 → warn（该工位缺完工信号）
  3. 其他名字含 finish 的置位   → 按定义不算完工信号，**不判**
  4. 不静默：输出调用数 / 覆盖块数 / 覆盖工位数（坑 26）

MemoryDisplay 是 FC，调用以 `<Call>` 出现（记在 `net.calls`）；同时兼容 `<Part>` 形式。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding


class R07MemoryDisplay(Rule):
    id = "R07"
    title = "完工信号必须由 MemoryDisplay FC 产生（每工位都要有调用）"
    level = "error"
    checkpoints = [65]
    basis = "Q/ME/BD—GZ013 V1.3 §8.7（业主定义：完工信号即由 MemoryDisplay FC 写出的信号）"
    author = "lead"
    status = "enabled"
    category = "完成信号"
    requires = ("lad",)

    STATION = re.compile(r"RF\d+[A-Za-z0-9_]*")

    def _stations(self, *texts) -> set[str]:
        out: set[str] = set()
        for t in texts:
            for m in self.STATION.finditer(t or ""):
                out.add(m.group(0).rstrip("_"))
        return out

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("memory_display") or {}
        if not cfg:
            return []
        rx = re.compile(cfg.get("fc_name_regex") or r"(?i)memorydisplay")

        def has_md(net) -> bool:
            for c in getattr(net, "calls", []) or []:
                if rx.search(getattr(c, "callee", "") or ""):
                    return True
            return any(rx.search(n) for n in (net.unsupported_parts or {}))

        md_calls = 0
        md_blocks: set[str] = set()
        md_stations: set[str] = set()
        for blk in ctx.blocks:
            hit = 0
            for net in getattr(blk, "networks", []) or []:
                if has_md(net):
                    hit += 1
            if hit:
                md_calls += hit
                md_blocks.add(blk.name)
                md_stations |= self._stations(blk.name, getattr(blk, "group_path", ""))

        out: list[Finding] = []
        if md_calls == 0:
            out.append(self.finding(
                "全工程",
                "未发现 MemoryDisplay FC 的调用——按标准定义，等于没有任何完工信号",
                level="error",
                evidence=f"识别条件 {rx.pattern}；已扫描 {len(ctx.blocks)} 个代码块"))

        # 以 MainDB 界定“工位”，逐个看是否有 MD 调用
        stations: set[str] = set()
        for db in ctx.dbs:
            if "MainDB" in db.name:
                stations |= self._stations(db.name, db.path or "")
        missing = sorted(s for s in stations if not any(s in m or m in s for m in md_stations))
        for s in missing:
            out.append(self.finding(
                f"工位 {s}",
                "该工位未发现 MemoryDisplay 调用（按标准即缺完工信号）",
                level="warn",
                evidence="完工信号必须由 MemoryDisplay FC 写出"))

        out.append(self.finding(
            "全工程",
            f"MemoryDisplay 调用 {md_calls} 处，覆盖 {len(md_blocks)} 个块、{len(md_stations)} 个工位；"
            f"MainDB 工位 {len(stations)} 个，缺 MD 的 {len(missing)} 个",
            level="info",
            evidence=f"识别条件 {rx.pattern}"))
        return out
