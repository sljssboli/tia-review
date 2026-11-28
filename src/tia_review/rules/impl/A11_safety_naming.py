"""A11 安全系统块实例名、DB 成员名、诊断成员名对应。

自动生成的 QRSICAR 安全程序里，块壳是模板生成的，**实例名/DB 成员/诊断成员是人工填的**。
本规则检查：

  1. 块必须在与区号一致的组里（SafetyZoneNN_In 在 ...\\SafetyZoneNN）；
  2. 每个安全系统块必须有 Q 和 DIAG 接线（漏写直接报 error）；
  3. Q 必须写入本区 DB：`SafetyZoneNN.<成员>.Q`，区号不符报 error；
  4. Q 成员名应与实例名一致（去掉 # 前缀），不一致报 warn；
  5. DIAG 必须是 `InterfaceSafeToStnd.SafetyZoneNNDiag.<Q成员>_Diag`，
     区号或成员不一致报 error/warn；
  6. ESTOP1/SFDOOR 的通道名（E_STOP/IN1）应包含设备号，否则报 warn。

名字不一致不一定影响运行，但会直接影响调试、诊断和后续维护，因此按 warn 提示。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding
from ..naming import normalize_group


class A11SafetyNaming(Rule):
    id = "A11"
    title = "安全系统块实例名、DB 成员名、诊断成员名必须对应"
    level = "warn"
    checkpoints = [22]
    basis = "SICAR 模板：实例名 = SafetyZoneNN.<成员>.Q = SafetyZoneNNDiag.<成员>_Diag；通道名包含设备号"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("safety_naming") or {}
        in_rx = re.compile(cfg.get("in_regex") or r"^SafetyZone(\d{2})_In$")
        q_rx = re.compile(cfg.get("q_regex") or r'^"SafetyZone(\d{2})\.(.+?)\.Q"$')
        diag_rx = re.compile(cfg.get("diag_regex")
                             or r'^"InterfaceSafeToStnd\.SafetyZone(\d{2})Diag\.(.+?)_Diag"$')
        channel_kinds = set(cfg.get("channel_kinds") or ["ESTOP1", "SFDOOR"])
        prefixes = tuple(cfg.get("prefix_strip") or ["Estop_", "Astop_"])

        out: list[Finding] = []
        total = 0
        bad = 0
        for blk in ctx.blocks:
            m = in_rx.match(getattr(blk, "name", "") or "")
            if not m:
                continue
            zone = m.group(1)
            group = normalize_group(getattr(blk, "group_path", "") or "")
            if not group.endswith(f"SafetyZone{zone}"):
                out.append(self.finding(
                    getattr(blk, "name", ""), f"块所在组 `{group}` 与区号 {zone} 不一致",
                    level="error"))
                bad += 1

            n_inst = 0
            for net in getattr(blk, "networks", []) or []:
                for part in ((getattr(net, "facts", {}) or {}).get("part_pins") or {}).values():
                    typ = part.get("name")
                    if typ not in ("ESTOP1", "SFDOOR", "MUT_P"):
                        continue
                    n_inst += 1
                    total += 1
                    pins = part.get("pins") or {}
                    inst = (part.get("instance") or "").lstrip("#")
                    q = (pins.get("Q") or {}).get("source")
                    diag = (pins.get("DIAG") or {}).get("source")
                    net_no = getattr(net, "index", None)

                    if not q:
                        out.append(self.finding(
                            getattr(blk, "name", ""), f"{typ} 实例 `{inst}` 的 Q 未接线",
                            level="error", network=net_no))
                        bad += 1
                        continue
                    qm = q_rx.match(q)
                    if not qm:
                        out.append(self.finding(
                            getattr(blk, "name", ""), f"Q 目标格式异常：{q}",
                            level="warn", network=net_no))
                        continue
                    q_zone, q_member = qm.group(1), qm.group(2)
                    if q_zone != zone:
                        out.append(self.finding(
                            getattr(blk, "name", ""),
                            f"{typ} 实例 `{inst}` 的 Q 写入了其他安全区：{q}",
                            level="error", network=net_no))
                        bad += 1
                    if q_member != inst:
                        out.append(self.finding(
                            getattr(blk, "name", ""),
                            f"实例名 `{inst}` 与 DB 成员 `{q_member}` 不一致",
                            level="warn", network=net_no,
                            evidence=f"Q={q}"))
                        bad += 1

                    if not diag:
                        out.append(self.finding(
                            getattr(blk, "name", ""), f"{typ} 实例 `{inst}` 的 DIAG 未接线",
                            level="error", network=net_no))
                        bad += 1
                    else:
                        dm = diag_rx.match(diag)
                        if not dm:
                            out.append(self.finding(
                                getattr(blk, "name", ""), f"DIAG 目标格式异常：{diag}",
                                level="warn", network=net_no))
                        else:
                            d_zone, d_member = dm.group(1), dm.group(2)
                            if d_zone != zone:
                                out.append(self.finding(
                                    getattr(blk, "name", ""),
                                    f"{typ} 实例 `{inst}` 的 DIAG 写入了其他安全区：{diag}",
                                    level="error", network=net_no))
                                bad += 1
                            if d_member != q_member:
                                out.append(self.finding(
                                    getattr(blk, "name", ""),
                                    f"DIAG 成员 `{d_member}_Diag` 与 Q 成员 `{q_member}` 不对应",
                                    level="warn", network=net_no,
                                    evidence=f"DIAG={diag}"))
                                bad += 1

                    if typ in channel_kinds:
                        ch = (pins.get("E_STOP") or pins.get("IN1") or {}).get("source") or ""
                        key = q_member
                        for p in prefixes:
                            if key.startswith(p):
                                key = key[len(p):]
                                break
                        if ch and not self._contains(ch, key):
                            out.append(self.finding(
                                getattr(blk, "name", ""),
                                f"{typ} 实例 `{inst}` 的通道 `{ch}` 不含设备号 `{key}`",
                                level="warn", network=net_no,
                                evidence="E_STOP/IN1 通道名应与 DB 成员对应"))
                            bad += 1

            out.append(self.finding(
                getattr(blk, "name", ""),
                f"本区安全系统块 {n_inst} 个：命名/对应检查完成",
                level="info"))

        if total == 0:
            out.append(self.finding(
                "全工程", "未识别到 ESTOP1/SFDOOR/MUT_P 实例，命名对应无法判定",
                level="warn"))
        else:
            out.append(self.finding(
                "全工程",
                f"命名对应检查：{total} 个实例，异常 {bad} 处",
                level="info"))
        return out

    @staticmethod
    def _norm(text: str) -> str:
        """去掉引号/下划线/大小写，SC01→SC1（仅“字母+0+1位数字”时）。"""
        body = text.strip('"')
        parts = []
        for tok in body.split("_"):
            m = re.fullmatch(r"([A-Za-z]+)0(\d)", tok)
            parts.append(m.group(1) + m.group(2) if m else tok)
        return "".join(parts).lower()

    def _contains(self, channel: str, key: str) -> bool:
        return self._norm(key) in self._norm(channel)
