"""D02 ProDiag 按 OPMODE 细分、IDB 命名与报警类别。

评审表 17。ProDiag 的 FB 内容本身不导出（24 个固有失败），本规则只查可验证的：

  * 实例 DB 名 `InstOpmodeNN_...PD1` / `...ROBPD1` 的 OPMODE 号与组路径 `OPModeNN`
    一致；
  * 实例 DB 类型必须是 FB，DB 号非空；
  * 每个 OPMODE 必须有阀岛 PD1 + 机器人 ROBPD1 成对；
  * 阀岛 PD1 至少要有 Merr 与 Mtxt 两类报警成员（机器人 ROBPD1 只有 PC_Flags/State，
    不强制报警类别）；
  * 被绑定的 ProDiag 目标必须能对应到 `Inst{target}` 实例 DB，且 OPMODE 号与绑定者一致。

报警文本内容、报警类别语义仍需人工，规则不伪造。
"""

from __future__ import annotations

import re
from collections import defaultdict

from ..base import Rule, RuleContext
from ...ir import Finding


class D02ProdiagModes(Rule):
    id = "D02"
    title = "ProDiag 按 OPMODE 细分、IDB 命名与报警类别"
    level = "warn"
    checkpoints = [17]
    basis = "评审表 17：ProDiag 按 OPMODE 细分，FB/IDB 编号及命名正确，报警类别划分正确"
    author = "lead"
    status = "enabled"
    category = "报警与ProDiag"
    requires = ("db",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("prodiag_d02") or {}
        db_rx = re.compile(cfg.get("db_regex") or r"^InstOpmode(\d{2})_(.+?)(ROB)?PD1$")
        path_rx = re.compile(r"OPMode(\d+)", re.I)
        mode_count = int(cfg.get("mode_count") or 10)
        cats = list(cfg.get("valve_categories") or ["_Merr_", "_Mtxt_"])
        require_pairs = bool(cfg.get("require_mode_pairs", True))
        dbs = list(getattr(ctx, "dbs", []) or [])

        prodiag = []
        for db in dbs:
            m = db_rx.match(getattr(db, "name", "") or "")
            if m:
                prodiag.append((db, int(m.group(1)), "ROB" if m.group(3) else "VALVE"))
        if not prodiag:
            return [self.finding(
                "全工程", "未识别到 ProDiag 实例 DB（InstOpmode…PD1），D02 无法判定",
                level="warn", evidence="D02 17")]

        out: list[Finding] = []
        by_mode: dict[int, set[str]] = defaultdict(set)
        names = {getattr(db, "name", "") for db in dbs}
        for db, mode, kind in prodiag:
            by_mode[mode].add(kind)
            name = getattr(db, "name", "") or ""
            pm = path_rx.search(getattr(db, "path", "") or "")
            if pm and int(pm.group(1)) != mode:
                out.append(self.finding(
                    name, f"ProDiag 实例名 Opmode{mode:02d} 与路径 OPMode{pm.group(1)} 不一致",
                    level="warn", evidence="D02 17"))
            if getattr(db, "instance_of_type", "") != "FB":
                out.append(self.finding(
                    name, f"ProDiag 实例类型为 `{getattr(db, 'instance_of_type', '') or '空'}`，应为 FB",
                    level="warn", evidence="D02 17"))
            if not getattr(db, "number", ""):
                out.append(self.finding(name, "ProDiag 实例 DB 号为空", level="warn",
                                        evidence="D02 17"))
            if kind == "VALVE":
                for cat in cats:
                    if not any(cat in m.name for m in (getattr(db, "members", []) or [])):
                        out.append(self.finding(
                            name, f"阀岛 ProDiag 缺少报警类别 `{cat}` 成员",
                            level="warn", evidence="D02 17；FB 内容未导出，只查成员名"))
        if require_pairs:
            for mode in range(1, mode_count + 1):
                got = by_mode.get(mode, set())
                for kind, label in (("VALVE", "PD1"), ("ROB", "ROBPD1")):
                    if kind not in got:
                        out.append(self.finding(
                            f"OPMode{mode:02d}", f"缺少 ProDiag {label} 实例",
                            level="warn", evidence="D02 17"))

        for db in dbs:
            target = getattr(db, "assigned_prodiag", "") or ""
            if not target:
                continue
            if f"Inst{target}" not in names:
                out.append(self.finding(
                    db.name, f"绑定的 ProDiag `{target}` 没有对应实例 DB `Inst{target}`",
                    level="warn", evidence="D02 17"))
                continue
            tm = re.search(r"Opmode(\d+)", target, re.I)
            pm = path_rx.search(getattr(db, "path", "") or "")
            if tm and pm and int(tm.group(1)) != int(pm.group(1)):
                out.append(self.finding(
                    db.name, f"绑定目标 `{target}` 的 OPMODE 与所在组 OPMode{pm.group(1)} 不一致",
                    level="warn", evidence="D02 17"))

        out.append(self.finding(
            "全工程",
            f"ProDiag 实例 {len(prodiag)} 个；覆盖 OPMODE "
            + "、".join(f"{m:02d}" for m in sorted(by_mode))
            + f"；阀岛类别 {cats}；FB 内容/报警语义人工",
            level="info", evidence="D02 17"))
        return out
