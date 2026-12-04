"""C01 用户程序（05.UserProgram）站结构完整性。

每个 OPMode 站都是“模板骨架 + 人工增删块”。本规则检查：

  1. 必备块：00.*_Main / 01.*_Diag / 02.*_Status / 90.*_UserDefine；
  2. Main 必须调用本组全部块（共享块可多次调用，不算缺失）；
  3. 无孤儿块：本组每个块都必须至少被调用一次；
  4. 块号 = 站基号 + 名称前缀（如 1100 + 11 = 1111）；
  5. 汇总结论，避免“0 个对象也算通过”。
"""

from __future__ import annotations

import re
from collections import defaultdict

from ..base import Rule, RuleContext
from ...ir import Finding


class C01UserProgramStructure(Rule):
    id = "C01"
    title = "用户程序站结构：Main 调用本组全部块、无孤儿块、编号对应"
    level = "error"
    checkpoints = [18]
    basis = "SICAR 用户程序：每站 00.Main/01.Diag/02.Status/90.UserDefine；Main 调本组全部块；块号=基号+前缀"
    author = "lead"
    status = "enabled"
    category = "程序块调用"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("user_program") or {}
        root = cfg.get("root") or "05.UserProgram"
        main_prefix = cfg.get("main_prefix") or "00."
        main_suffix = cfg.get("main_suffix") or "_Main"
        required = cfg.get("required") or {"00": "_Main", "01": "_Diag",
                                           "02": "_Status", "90": "_UserDefine"}

        blocks = list(ctx.blocks)
        groups: dict[str, list] = defaultdict(list)
        for b in blocks:
            if (getattr(b, "group_path", "") or "").startswith(root):
                groups[getattr(b, "group_path", "")].append(b)

        callers: dict[str, list[str]] = defaultdict(list)
        for b in blocks:
            for net in getattr(b, "networks", []) or []:
                for c in getattr(net, "calls", []) or []:
                    callee = c.get("callee") if isinstance(c, dict) else getattr(c, "callee", None)
                    if callee:
                        callers[callee].append(getattr(b, "name", ""))

        out: list[Finding] = []
        stations = 0
        total_blocks = 0
        for group, bs in sorted(groups.items()):
            mains = [b for b in bs if (getattr(b, "name", "") or "").startswith(main_prefix)
                     and (getattr(b, "name", "") or "").endswith(main_suffix)]
            if not mains:
                continue
            stations += 1
            total_blocks += len(bs)
            gname = group.split("\\")[-1]
            if len(mains) > 1:
                out.append(self.finding(
                    gname, f"站内有多于一个 Main：{[m.name for m in mains]}", level="error"))
            main = mains[0]
            names = {getattr(b, "name", "") for b in bs}
            callees = [c for net in getattr(main, "networks", []) or []
                       for c in (getattr(net, "calls", []) or [])
                       for c in [c.get("callee") if isinstance(c, dict) else getattr(c, "callee", None)]
                       if c]

            # 1. 必备块
            for prefix, suffix in required.items():
                hit = [n for n in names
                       if n.startswith(f"{prefix}.") and suffix and n.endswith(suffix)]
                if not hit:
                    out.append(self.finding(
                        main.name, f"缺少必备块 `{prefix}.*{suffix}`", level="error",
                        evidence=f"组：{gname}"))

            # 2. Main 调本组全部块
            missing = sorted(names - {main.name} - set(callees))
            if missing:
                out.append(self.finding(
                    main.name, "Main 未调用本组块：" + "、".join(missing), level="error",
                    evidence=f"组：{gname}；共 {len(names)} 块"))

            # 3. 孤儿块
            for b in bs:
                if not callers.get(b.name):
                    out.append(self.finding(
                        b.name, "孤儿块：全工程没有任何调用者", level="error",
                        evidence=f"组：{gname}"))

            # 4. 编号 = 基号 + 名称前缀
            project_station = self._project_station(ctx, group)
            base = (
                project_station["block_base"] if project_station
                else min(getattr(b, "number", 0) for b in bs)
            )
            for b in bs:
                m = re.match(r"(\d+)\.", getattr(b, "name", "") or "")
                if not m:
                    out.append(self.finding(
                        b.name, "块名没有数字前缀（如 00./11./50.）", level="error"))
                    continue
                prefix = int(m.group(1))
                if getattr(b, "number", 0) - base != prefix:
                    out.append(self.finding(
                        b.name,
                        f"块号与名称前缀不对应：块号 {b.number}，基号 {base}，前缀 {prefix}",
                        level="warn",
                        evidence="项目确认的工位块号基址" if project_station else "按组内最小块号推定"))

            out.append(self.finding(
                gname, f"站结构检查：{len(bs)} 个块，Main={main.name}", level="info"))

        if stations == 0:
            out.append(self.finding(
                "全工程", f"未识别到 {root} 下的站（Main 块），无法判定", level="warn"))
        else:
            out.append(self.finding(
                "全工程", f"用户程序站结构检查：{stations} 个站、{total_blocks} 个块",
                level="info"))
        if ctx.project_info:
            expected = ctx.project_info["stations"]
            actual_text = "\n".join(
                f"{getattr(block, 'name', '')} {getattr(block, 'group_path', '')}"
                for block in blocks
            ).casefold()
            missing = [
                station["code"] for station in expected
                if station["code"].casefold() not in actual_text
                and not any(alias.casefold() in actual_text for alias in station["aliases"])
            ]
            if missing:
                out.append(self.finding(
                    "全工程", "项目信息登记的工位未匹配到程序块：" + "、".join(missing),
                    level="error", evidence="project-info.stations"))
            out.append(self.finding(
                "全工程", f"项目信息登记工位 {len(expected)} 个；程序结构识别 {stations} 个",
                level="info", evidence="project-info.stations"))
        return out

    @staticmethod
    def _project_station(ctx: RuleContext, group: str) -> dict | None:
        if not ctx.project_info:
            return None
        text = group.casefold()
        for station in ctx.project_info["stations"]:
            aliases = [station["code"], *station["aliases"]]
            if any(value.casefold() in text for value in aliases if value):
                return station
        return None
