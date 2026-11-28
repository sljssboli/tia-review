"""T02 车型最大数量/工位名与阀岛 IO 映射。

评审表 41/50。数据来自 `ctx.dbs`（dbview 顶层成员）和 `ctx.tags`（PLC tags）：

  * 车型：LineStyleConveyConfig 必须含 StyleConvey_No_Max / WorkStyle_No_Max /
    Name_StyleConvey / StyleConvey；类型与数组上界要一致；
  * 阀岛：PLC tags 的 04.Valve 分组，每张阀岛表必须有 %I、%Q 和 V 阀输出；
    工位名取阀岛表名，空名/重名报警；
  * 地址与图纸一致性仍需人工，规则不伪造“已对图”。
"""

from __future__ import annotations

import re
from collections import defaultdict

from ..base import Rule, RuleContext
from ...ir import Finding


class T02StyleValveMapping(Rule):
    id = "T02"
    title = "车型最大数量/工位名与阀岛 IO 映射"
    level = "warn"
    checkpoints = [41, 50]
    basis = "评审表 41/50：车型最大数量/工位名、阀岛 IO 映射"
    author = "lead"
    status = "enabled"
    category = "阀岛/气缸/传感器"
    requires = ("tags", "db")

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("valve_style") or {}
        out: list[Finding] = []
        out.extend(self._vehicle(ctx, cfg))
        out.extend(self._valves(ctx, cfg))
        return out

    def _vehicle(self, ctx, cfg) -> list[Finding]:
        db_name = cfg.get("vehicle_db") or "LineStyleConveyConfig"
        dbs = {getattr(d, "name", ""): d for d in (getattr(ctx, "dbs", []) or [])}
        db = dbs.get(db_name)
        if db is None:
            return [self.finding(
                "全工程", f"未找到车型配置 DB `{db_name}`，T02 车型部分无法判定",
                level="warn", evidence="T02 41")]

        out: list[Finding] = []
        req = cfg.get("vehicle_required") or {}
        for name, typ in req.items():
            member = db.top(name)
            if member is None:
                out.append(self.finding(
                    db_name, f"车型配置缺少成员 `{name}`", level="warn",
                    evidence="T02 41"))
                continue
            if typ.lower() not in (member.datatype or "").lower():
                out.append(self.finding(
                    db_name, f"车型成员 `{name}` 类型为 `{member.datatype}`，期望 {typ}",
                    level="warn", evidence="T02 41"))

        bounds: dict[int, list[str]] = defaultdict(list)
        for name in cfg.get("array_dbs") or [db_name]:
            d = dbs.get(name)
            if d is None:
                continue
            for mname in cfg.get("array_members") or []:
                m = d.top(mname)
                if m is None:
                    continue
                b = self._array_upper(m.datatype)
                if b is not None:
                    bounds[b].append(f"{name}.{mname}")
        if not bounds:
            out.append(self.finding(
                db_name, "未找到可比较的车型数组上界（Name_StyleConvey/StyleConvey）",
                level="warn", evidence="T02 41"))
        elif len(bounds) > 1:
            out.append(self.finding(
                db_name, "车型数组上界不一致：" + "；".join(
                    f"[0..{k}]={v}" for k, v in sorted(bounds.items())),
                level="warn", evidence="T02 41"))
        else:
            upper = next(iter(bounds))
            out.append(self.finding(
                db_name, f"车型数组上界一致：[0..{upper}]（{len(next(iter(bounds.values())))} 个成员）",
                level="info", evidence="T02 41"))
        return out

    def _valves(self, ctx, cfg) -> list[Finding]:
        needle = cfg.get("valve_group_contains") or "04.Valve"
        tags = [t for t in (getattr(ctx, "tags", []) or [])
                if needle.lower() in str(t.get("group", "")).lower()]
        if not tags:
            return [self.finding(
                "全工程", f"未找到 `{needle}` 阀岛变量表，T02 阀岛部分无法判定",
                level="warn", evidence="T02 50")]
        groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
        for t in tags:
            groups[(t.get("group", ""), t.get("table", ""))].append(t)

        out: list[Finding] = []
        names: dict[str, list[str]] = defaultdict(list)
        for (group, table), ts in sorted(groups.items()):
            names[table].append(group)
            ins = [t for t in ts if str(t.get("address", "")).upper().startswith("%I")]
            outs = [t for t in ts if str(t.get("address", "")).upper().startswith("%Q")]
            vouts = [t for t in outs
                     if re.search(cfg.get("valve_output_regex") or r"(?i)V\d+",
                                  str(t.get("name", "")))]
            if len(ins) < int(cfg.get("valve_min_inputs") or 1):
                out.append(self.finding(
                    table or group, f"阀岛 `{table}` 缺少 %I 输入（当前 {len(ins)}）",
                    level="warn", evidence="T02 50"))
            if len(outs) < int(cfg.get("valve_min_outputs") or 1):
                out.append(self.finding(
                    table or group, f"阀岛 `{table}` 缺少 %Q 输出（当前 {len(outs)}）",
                    level="warn", evidence="T02 50"))
            if not vouts:
                out.append(self.finding(
                    table or group, f"阀岛 `{table}` 没有 V 阀输出", level="warn",
                    evidence="T02 50"))
            if not table.strip():
                out.append(self.finding(
                    group, "阀岛表名为空，工位名无法判定", level="warn",
                    evidence="T02 41"))
        for table, gs in sorted(names.items()):
            if len(gs) > 1:
                out.append(self.finding(
                    "全工程", f"阀岛工位名重复 `{table}`：{len(gs)} 个分组",
                    level="warn", evidence="、".join(sorted(set(gs)))))
        out.append(self.finding(
            "全工程",
            f"阀岛映射：{len(groups)} 张表、{len(tags)} 个变量；"
            f"%I/%Q/V 输出结构检查完成；地址与图纸一致性人工",
            level="info", evidence="T02 50"))
        return out

    @staticmethod
    def _array_upper(datatype: str):
        m = re.search(r"\[\s*[^.\]]*\.\.\s*(\d+)\s*\]", datatype or "")
        return int(m.group(1)) if m else None
