"""R03 工位程序下的阀岛与机器人实例必须绑定对应 ProDiag 块。

口径（用户明确）：
  * ProDiag 的 FB/DB 内容**不检查**（按工位手工创建）；
  * 要查的是：工位程序下**阀岛**、**机器人**的 FB/DB 实例，**不能有空着没绑定的**；
  * 绑定与工位**一一对应**（不能绑到别的工位）；
  * 早期遗留的 ProDiag 块（如 `Opmode02_RF020ROBPD1`，机器人已挪到 03）**不算问题**，
    所以**不做**“ProDiag 块建了没被绑定”的反向检查。

绑定证据：实例 DB 的 `AttributeList/AssignedProDiagFB`（实测全工程 80 处非空）。
  - 阀岛：`Inst11.+RF010_FL_VU01` → `Opmode01_RF010_FLPD1`
  - 机器人：`Inst50.+RF020_R01` → `Opmode03_RF020ROBPD1`
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding


class R03ProDiagBinding(Rule):
    id = "R03"
    title = "工位程序下的阀岛与机器人实例必须绑定对应 ProDiag 块（一一对应）"
    level = "error"
    checkpoints = [61]
    basis = "SICAR 标准：每工位阀岛 ProDiag(…PD1) 与机器人 ProDiag(…ROBPD1) 必须完成绑定"
    author = "lead"
    status = "enabled"
    category = "报警与ProDiag"
    requires = ("db",)

    def _stations_in(self, text: str, rx: re.Pattern | None = None) -> list[str]:
        """抽出工位标识。优先用标准的 station_regex（非贪婪、带边界），避免把 _VU01 吃进去。"""
        out: list[str] = []
        if rx is not None:
            for m in rx.finditer(text or ""):
                v = (m.group(1) or "").rstrip("_")
                if v:
                    out.append(v)
        # 兜底：路径里常见的 RFxxx[_YY]
        for m in re.finditer(r"RF\d+(?:_[A-Z0-9]+)*", text or ""):
            v = m.group(0).rstrip("_")
            if v and v not in out:
                out.append(v)
        return out

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("prodiag") or {}
        if not cfg:
            return []
        rx = re.compile(cfg.get("station_regex") or r"\+(.+?)(?:_VU\d|_MKG|_M3_|_R0\d)")
        kinds = [("valve", cfg.get("valve") or {}), ("robot", cfg.get("robot") or {})]

        out: list[Finding] = []
        checked = bound = 0
        for db in ctx.dbs:
            kind_name, kind_cfg = "", {}
            for key, k in kinds:
                if any(tok in db.name for tok in (k.get("owner_contains") or [])):
                    kind_name, kind_cfg = k.get("label") or key, k
                    break
            if not kind_name:
                continue
            # 只看“工位程序下”的实例：名字或路径里必须带工位标识；Global_* 是全局共享块，不在范围
            if db.name.startswith("Global_"):
                continue
            if not (self._stations_in(db.name) or self._stations_in(db.path or "")):
                continue
            checked += 1
            label = kind_cfg.get("label") or kind_name
            suffix = kind_cfg.get("expect_suffix") or ""

            if not db.assigned_prodiag:
                out.append(self.finding(
                    db.name,
                    f"{label}实例未绑定 ProDiag（AssignedProDiagFB 为空）",
                    level="error",
                    evidence=f"应绑定 …{suffix}",
                ))
                continue
            bound += 1

            # 一一对应：绑定的 ProDiag 必须属于本工位
            own = self._stations_in(db.name, rx) + self._stations_in(db.path or "", rx)
            tgt = self._stations_in(db.assigned_prodiag)
            if not tgt:
                out.append(self.finding(
                    db.name,
                    f"绑定的 ProDiag 名不含工位标识：`{db.assigned_prodiag}`",
                    level="warn",
                    evidence=f"应包含 …{suffix}",
                ))
                continue
            if own and not any(o in t for o in own for t in tgt):
                # 组路径里的 Opmode 号与绑定目标一致 → 判为「块名遗留」，只提示；否则判绑错
                m_path = re.search(r"OPMode(\d+)", db.path or "", re.I)
                m_tgt = re.search(r"Opmode(\d+)", db.assigned_prodiag or "", re.I)
                same_opmode = bool(m_path and m_tgt and m_path.group(1) == m_tgt.group(1))
                out.append(self.finding(
                    db.name,
                    ("疑似块名遗留：绑定到 " + repr(db.assigned_prodiag))
                    if same_opmode else ("绑定了其它工位的 ProDiag：" + repr(db.assigned_prodiag)),
                    level="warn" if same_opmode else "error",
                    evidence=("\u6240\u5c5e\u7ec4 " + (m_path.group(0) if m_path else "?")
                              + "\uff0c\u7ed1\u5b9a\u76ee\u6807 " + (m_tgt.group(0) if m_tgt else "?")),
                ))
                continue
            if suffix and not db.assigned_prodiag.endswith(suffix):
                out.append(self.finding(
                    db.name,
                    f"{label}绑定的 ProDiag 类型不符：`{db.assigned_prodiag}`（应以 {suffix} 结尾）",
                    level="warn",
                    evidence="",
                ))

        out.append(self.finding(
            "全工程",
            f"阀岛/机器人实例 {checked} 个，已绑定 {bound} 个",
            level="info",
        ))
        return out
