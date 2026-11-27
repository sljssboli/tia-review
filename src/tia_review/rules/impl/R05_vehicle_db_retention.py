"""R05 车型相关数据块必须设置断电保持。

依据 Q/ME/BD—GZ013 V1.3 §8.13-2：
  「车型相关的全局数据块必须设置断电保持功能……APC 堆栈等数据块相关数据也需勾选保持」

判定口径（对照实测结构校准过）：
  1. **DB 级**：车型相关 DB 必须**至少有一个成员** `Remanence = Retain`，否则 error；
     ——标准担心的是"整个块没勾"，而不是"每个成员都勾"。
  2. **比例提示**：成员数 ≥ 10 且保持比例 < 10% 时给 warn，提示人工核对是否漏勾；
     不判 error，因为 HMI 面板结构、FB 实例、按钮/定时器**本就不该保持**。
  3. **不静默**：每个车型 DB 都输出一条 info（保持数 / 总数），
     避免"没报错"被误读成"规则跑过了"（坑 26）。

实测样本（RF-PLC19）：`LineStyleConveyConfig` 5/11（5 个数据成员保持，6 个 HMI 面板不保持）；
`Inst44.Style_Local_Plan_QUEUE_DB` 5/51（队列与 IN_STYLE 保持，FB 实例不保持）——均属正常。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding


class R05VehicleDbRetention(Rule):
    id = "R05"
    title = "车型相关数据块必须设置断电保持"
    level = "error"
    checkpoints = [65]
    basis = "Q/ME/BD—GZ013 V1.3 §8.13-2：车型相关全局数据块必须设置断电保持"
    author = "lead"
    status = "enabled"
    category = "断电保持"
    requires = ("db",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("vehicle_retention") or {}
        if not cfg:
            return []
        rx = re.compile(cfg.get("match", {}).get("name_regex") or r"(?i)style")
        tags = set(cfg.get("match", {}).get("tags") or ["SW.Blocks.GlobalDB", "SW.Blocks.InstanceDB"])
        ratio_floor = float(cfg.get("warn_retain_ratio_below") or 0.1)
        min_members = int(cfg.get("warn_min_members") or 10)

        out: list[Finding] = []
        matched = 0
        for db in ctx.dbs:
            if db.tag not in tags or not rx.search(db.name):
                continue
            matched += 1
            total = len(db.members)
            kept = sum(1 for m in db.members if m.retained)
            ratio = (kept / total) if total else 0.0

            if total == 0:
                out.append(self.finding(
                    db.name, "车型相关 DB 没有任何成员，无法判定", level="warn",
                    evidence=f"DB{db.number}"))
                continue

            if kept == 0:
                out.append(self.finding(
                    db.name,
                    f"车型相关 DB 未设置断电保持（{total} 个成员全部未勾选）",
                    level="error",
                    evidence="标准 8.13-2 要求车型相关数据块必须设置断电保持"))
                continue

            if total >= min_members and ratio < ratio_floor:
                out.append(self.finding(
                    db.name,
                    f"保持比例偏低：{kept}/{total}（{ratio * 100:.0f}%），建议人工核对是否漏勾",
                    level="warn",
                    evidence="仅提示，不判错：HMI 面板结构 / FB 实例 / 按钮定时器本就不该保持"))
            else:
                out.append(self.finding(
                    db.name, f"已设置断电保持：{kept}/{total} 个成员",
                    level="info", evidence=f"DB{db.number}"))

        out.append(self.finding(
            "全工程",
            f"车型相关 DB 识别到 {matched} 个",
            level="info",
            evidence=f"识别条件：名称匹配 {rx.pattern}"))
        return out
