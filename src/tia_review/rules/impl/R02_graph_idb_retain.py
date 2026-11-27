"""R02 Graph 背景 DB 除标准白名单外必须勾选断电保持。

依据：断电保持勾选清单 DB1881 段（`Inst81.+MB540_Graph01`）
  - 未勾选（白名单，7 项）：learningModeThresholdWarn / learningModeThresholdMax /
    opmode / externalAlarm / graph / InterfaceHmi / statExtendedBlock
  - 其余 Input / Output / Static 全部勾选
识别：`SW.Blocks.InstanceDB` 且 `InstanceOfType` 含 "Graph"
口径：只查顶层成员，只报"该勾没勾"（不多报多勾）。
"""

from __future__ import annotations

from ..base import Rule, RuleContext
from ...ir import Finding


class R02GraphIdbRetain(Rule):
    id = "R02"
    title = "Graph 背景 DB 除 7 项白名单外必须勾选断电保持"
    level = "error"
    checkpoints = [61, 65]
    basis = "断电保持勾选清单 DB1881 段：7 项未勾选，其余全部勾选"
    author = "lead"
    status = "enabled"
    category = "断电保持"
    requires = ("db",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.retention("graph_idb")
        if not cfg:
            return []
        exempt = set(cfg.get("exempt_members", []))
        match = cfg.get("match", {})
        tag = match.get("tag", "SW.Blocks.InstanceDB")
        name_kw = match.get("name_contains", "_Graph")
        of_type = match.get("instance_of_type_contains", "")

        out: list[Finding] = []
        matched = 0
        for db in ctx.dbs:
            if db.tag != tag:
                continue
            if name_kw and name_kw not in db.name:
                continue
            if of_type and of_type not in (db.instance_of_type or ""):
                continue
            matched += 1
            missing = [m for m in db.members if m.name not in exempt and not m.retained]
            if not missing:
                continue
            names = ", ".join(f"{m.name}({m.remanence})" for m in missing[:8])
            out.append(self.finding(
                db.name,
                f"{len(missing)} 个成员未勾选断电保持（应保持，且不在白名单内）",
                evidence=names + (" …" if len(missing) > 8 else ""),
            ))
        # 不静默：匹配到 0 个对象必须说出来，否则"没报错"会被误读成"全部通过"
        out.append(self.finding(
            "全工程",
            f"匹配到 Graph 背景 DB {matched} 个，其中 {matched - len([x for x in out if x.level == 'error'])} 个通过",
            level="info",
            evidence=f"识别条件：tag={tag}，名字含 {name_kw}",
        ))
        return out
