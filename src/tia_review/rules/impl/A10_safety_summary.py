"""A10 安全汇总逻辑完整性。

QRSICAR 的安全程序骨架是自动生成的，但**管脚、变量、条件**是人工填的。
本规则专门回答“汇总的急停/安全是不是正确”：

  1. 本区每个 ESTOP1 的 Q 必须出现在 `allLocalEstopsOk` 和 `allEStopsOk`；
  2. 本区每个 SFDOOR 的 Q 必须出现在 `allGatesOk`；
  3. 本区每个 MUT_P 的 Q 必须出现在 `allLCOk`；
  4. `allPermOk` 必须包含 `allGatesOk` 与 `allLCOk`；
  5. `powerOn01` 必须包含 `allPermOk` 与 `allEStopsOk`；
  6. 本区 `*_Safety_Power` 输出必须使用 `powerOn01`（不允许只用 allPermOk）。

跨区引用是否合法不在这里判，由安全区相邻关系矩阵（需求池 P-02）判定。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding


class A10SafetySummary(Rule):
    id = "A10"
    title = "安全汇总逻辑必须覆盖本区全部设备，且安全电输出必须使用 powerOn01"
    level = "error"
    checkpoints = [27, 28]
    basis = "SICAR 安全区模板：汇总字段覆盖本区设备；allPermOk=门 AND 光栅；powerOn01=allPermOk AND 急停；安全 24V 用 powerOn01"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("safety_summary") or {}
        in_rx = re.compile(cfg.get("in_regex") or r"^SafetyZone(\d{2})_In$")
        out_rx = re.compile(cfg.get("out_regex") or r"^SafetyZone(\d{2})_Out$")
        device_fields = cfg.get("device_fields") or {
            "ESTOP1": ["allLocalEstopsOk", "allEStopsOk"],
            "SFDOOR": ["allGatesOk"],
            "MUT_P": ["allLCOk"]}
        chain = cfg.get("chain") or {
            "allPermOk": ["allGatesOk", "allLCOk"],
            "powerOn01": ["allPermOk", "allEStopsOk"]}
        out_pat = re.compile(cfg.get("output_regex") or r"(?i)sa(?:fety|ftey)_power")
        want_pred = cfg.get("required_output_predicate") or "powerOn01"
        exempt = set(cfg.get("exempt_outputs") or [])

        ins = {}
        outs = {}
        for blk in ctx.blocks:
            m = in_rx.match(getattr(blk, "name", "") or "")
            if m:
                ins[m.group(1)] = blk
                continue
            m = out_rx.match(getattr(blk, "name", "") or "")
            if m:
                outs[m.group(1)] = blk

        if not ins:
            return [self.finding("全工程", "未识别到 SafetyZoneNN_In 块，汇总逻辑无法判定",
                                 level="warn")]

        out: list[Finding] = []
        zone_ok = 0
        for z in sorted(ins):
            blk = ins[z]
            devices = self._devices(blk)
            assigns = self._summary_exprs(blk, z)
            ok = True
            checked = 0

            for typ, fields in device_fields.items():
                for q in devices.get(typ, []):
                    checked += 1
                    for field in fields:
                        expr = assigns.get(field)
                        if expr is None:
                            out.append(self.finding(
                                getattr(blk, "name", ""),
                                f"缺少 `SafetyZone{z}.generalSafety.{field}` 赋值",
                                level="error", evidence=f"本区 {typ} {q} 需要被汇总"))
                            ok = False
                        elif q not in expr:
                            out.append(self.finding(
                                getattr(blk, "name", ""),
                                f"`{field}` 未包含本区 {typ}：{q}",
                                level="error",
                                evidence=f"当前条件：{expr}"))
                            ok = False

            for field, tokens in chain.items():
                expr = assigns.get(field)
                if expr is None:
                    out.append(self.finding(
                        getattr(blk, "name", ""),
                        f"缺少 `SafetyZone{z}.generalSafety.{field}` 赋值",
                        level="error"))
                    ok = False
                    continue
                miss = [t for t in tokens if t not in expr]
                if miss:
                    out.append(self.finding(
                        getattr(blk, "name", ""),
                        f"`{field}` 未包含：" + "、".join(miss),
                        level="error", evidence=f"当前条件：{expr}"))
                    ok = False
                checked += 1

            if ok:
                zone_ok += 1
            out.append(self.finding(
                getattr(blk, "name", ""),
                f"本区设备覆盖：ESTOP1 {len(devices.get('ESTOP1', []))}、"
                f"SFDOOR {len(devices.get('SFDOOR', []))}、MUT_P {len(devices.get('MUT_P', []))}；"
                f"汇总/链式检查 {checked} 项",
                level="info"))

        for z in sorted(outs):
            blk = outs[z]
            for net in getattr(blk, "networks", []) or []:
                for st in getattr(net, "statements", []) or []:
                    m = re.match(r'^"([^"]+)"\s*:=\s*(.*);$', st or "")
                    if not m:
                        continue
                    target, cond = m.group(1), m.group(2)
                    if not out_pat.search(target) or target in exempt:
                        continue
                    if want_pred not in cond:
                        out.append(self.finding(
                            getattr(blk, "name", ""),
                            f"安全 24V 输出 `{target}` 未使用 {want_pred}（当前：{cond}）",
                            level="error", network=getattr(net, "index", None),
                            evidence="安全电条件必须同时包含 allEStopsOk，不能只用 allPermOk"))
        return out + [self.finding(
            "全工程",
            f"安全汇总检查：{zone_ok}/{len(ins)} 个区的设备覆盖通过（安全电输出条件另计）",
            level="info")]

    @staticmethod
    def _devices(blk) -> dict[str, list[str]]:
        out: dict[str, list[str]] = {}
        for net in getattr(blk, "networks", []) or []:
            for part in ((getattr(net, "facts", {}) or {}).get("part_pins") or {}).values():
                typ = part.get("name")
                if typ not in ("ESTOP1", "SFDOOR", "MUT_P"):
                    continue
                q = (part.get("pins", {}).get("Q") or {}).get("source")
                if q:
                    out.setdefault(typ, []).append(q.strip('"'))
        return out

    @staticmethod
    def _summary_exprs(blk, zone: str) -> dict[str, str]:
        exprs: dict[str, str] = {}
        pat = re.compile(r'^"SafetyZone%s\.generalSafety\.(\w+)"\s*:=\s*(.*);$' % zone)
        for net in getattr(blk, "networks", []) or []:
            for st in getattr(net, "statements", []) or []:
                m = pat.match(st or "")
                if m:
                    exprs[m.group(1)] = m.group(2)
        return exprs
