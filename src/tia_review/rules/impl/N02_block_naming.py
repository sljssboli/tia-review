"""N02 用户程序块名必须含本站/设备标识。

评审表 18：UserProgram 组中块名称按工位和设备名称细分；
评审表 45：阀岛程序必须改成本工位名称。

站标识从 `00.*_Main` 提取：
  * `00.+RF020_Main`    → `RF020`
  * `00.+RF030_R1_Main` → `RF030_R1`
  * `00.+RF010_FL_Main` → `RF010_FL`

组内每个块（含 Main 自己、阀岛 30.*）都必须含该标识；防止从别的站复制块后只改内容、不改名。
"""

from __future__ import annotations

import re
from collections import defaultdict

from ..base import Rule, RuleContext
from ...ir import Finding
from ..naming import station_matches


class N02BlockNaming(Rule):
    id = "N02"
    title = "用户程序块名必须含本站/设备标识"
    level = "error"
    checkpoints = [18, 45]
    basis = "评审表 18/45：块名按工位和设备名称细分，阀岛必须改成本工位名称"
    author = "lead"
    status = "enabled"
    category = "命名与结构"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("user_program_naming") or {}
        root = cfg.get("root") or "05.UserProgram"
        main_prefix = cfg.get("main_prefix") or "00."
        main_suffix = cfg.get("main_suffix") or "_Main"
        valve_prefixes = tuple(cfg.get("valve_prefixes") or ["30."])
        aliases = cfg.get("station_aliases") or {}

        groups: dict[str, list] = defaultdict(list)
        for b in ctx.blocks:
            if (getattr(b, "group_path", "") or "").startswith(root):
                groups[getattr(b, "group_path", "")].append(b)

        out: list[Finding] = []
        stations = 0
        valve_blocks = 0
        for group, bs in sorted(groups.items()):
            mains = [b for b in bs
                     if (getattr(b, "name", "") or "").startswith(main_prefix)
                     and (getattr(b, "name", "") or "").endswith(main_suffix)]
            if not mains:
                continue
            main = mains[0]
            m = re.match(r"^00\.\+?(.+?)_Main$", getattr(main, "name", "") or "")
            if not m:
                continue
            token = m.group(1)
            stations += 1
            gname = group.split("\\")[-1]
            bad = [b for b in bs if not station_matches(getattr(b, "name", "") or "", token, aliases)]
            for b in bad:
                out.append(self.finding(
                    b.name, f"块名不含本站标识 `{token}`（组：{gname}）",
                    level="error", evidence=f"Main={main.name}"))
            valves = [b for b in bs
                      if (getattr(b, "name", "") or "").startswith(valve_prefixes)]
            valve_blocks += len(valves)
            out.append(self.finding(
                main.name,
                f"站名检查：{len(bs)} 个块，阀岛块 {len(valves)} 个，站标识 `{token}`",
                level="info", evidence=f"组：{gname}"))

        if stations == 0:
            out.append(self.finding(
                "全工程", f"未识别到 {root} 下的站（00.*_Main），无法判定", level="warn"))
        else:
            out.append(self.finding(
                "全工程", f"用户程序块名检查：{stations} 个站、{valve_blocks} 个阀岛块",
                level="info"))
        return out
