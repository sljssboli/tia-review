"""T01 PLC 变量分类 / 数据类型完整性 / 地址重复。

评审表 19/20。数据来自 `parse/tags.py` 解析的 `PLC tags/*.xml`，规则只消费
`ctx.tags`（纯 dict），不碰 XML。

判定：
  * 分类按逻辑地址区：%I=DI、%Q=DO、%M=M、%T=T、%C=C；
  * 本工程无 FDI/FDO 安全变量表 → 只输出 0 对象 info，不伪造；
  * 名称/地址/数据类型缺失 → warn；
  * 数据类型不在白名单且不是带引号 UDT → warn；
  * 完全相同的 LogicalAddress 重复 → warn；
  * 同名变量重复 → warn；
  * 无变量表 → warn（防“0 对象当通过”）。
"""

from __future__ import annotations

import re
from collections import Counter

from ..base import Rule, RuleContext
from ...ir import Finding


class T01TagClassification(Rule):
    id = "T01"
    title = "PLC 变量分类、数据类型完整性与地址重复"
    level = "warn"
    checkpoints = [19, 20]
    basis = "评审表 19/20：DI/DO/FDI/FDO/T/M 分类、数据类型完整、地址重复"
    author = "lead"
    status = "enabled"
    category = "PLC变量"
    requires = ("tags",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("tag_rules") or {}
        allowed = {str(x).lower() for x in (cfg.get("allowed_types") or [])}
        area_map = {k.upper(): v for k, v in (cfg.get("area_map") or {}).items()}
        expected = list(cfg.get("expected_categories") or [])
        cap = int(cfg.get("max_findings") or 100)
        tags = list(getattr(ctx, "tags", []) or [])
        if not tags:
            return [self.finding(
                "全工程", "未解析到 PLC 变量表（PLC tags/*.xml），T01 无法判定",
                level="warn", evidence="parse/tags.py 返回 0 条")]

        out: list[Finding] = []
        cats: Counter = Counter()
        addr_seen: dict[str, list[str]] = {}
        name_seen: dict[str, list[str]] = {}
        unknown_type = missing = 0

        for tag in tags:
            name = self._get(tag, "name")
            address = self._get(tag, "address")
            datatype = self._get(tag, "datatype")
            where = self._get(tag, "table") or self._get(tag, "group") or "PLC tags"
            if not name or not address or not datatype:
                missing += 1
                if len(out) < cap:
                    out.append(self.finding(
                        where, f"变量 `{name or '?'}` 缺少名称/地址/数据类型："
                               f"address={address or '空'} datatype={datatype or '空'}",
                        level="warn", evidence="T01 19/20"))
                continue

            m = re.match(r"^%([A-Za-z])", address.strip())
            cat = area_map.get(m.group(1).upper()) if m else None
            if cat:
                cats[cat] += 1
            else:
                if len(out) < cap:
                    out.append(self.finding(
                        where, f"变量 `{name}` 的地址 `{address}` 无法归类",
                        level="warn", evidence="T01 19"))

            typ = datatype.strip()
            if not ((typ.startswith('"') and typ.endswith('"'))
                    or typ.lower() in allowed):
                unknown_type += 1
                if len(out) < cap:
                    out.append(self.finding(
                        where, f"变量 `{name}` 的数据类型 `{datatype}` 不在白名单",
                        level="warn", evidence="T01 20"))

            addr_seen.setdefault(address.strip().upper(), []).append(name)
            name_seen.setdefault(name, []).append(address)

        dup_addr = {k: v for k, v in addr_seen.items() if len(v) > 1}
        dup_name = {k: v for k, v in name_seen.items() if len(v) > 1}
        for addr, names in sorted(dup_addr.items()):
            if len(out) < cap:
                out.append(self.finding(
                    "全工程", f"地址重复 `{addr}`：{len(names)} 个变量（"
                    + "、".join(names[:8]) + ("…" if len(names) > 8 else "") + "）",
                    level="warn", evidence="T01 20"))
        for name, addrs in sorted(dup_name.items()):
            if len(out) < cap:
                out.append(self.finding(
                    "全工程", f"变量名重复 `{name}`：{len(addrs)} 处（"
                    + "、".join(addrs[:8]) + ("…" if len(addrs) > 8 else "") + "）",
                    level="warn", evidence="T01 19"))

        if len(out) >= cap:
            out.append(self.finding(
                "全工程", f"另有变量问题未逐条列出（报告上限 {cap}）", level="info"))

        zero = [c for c in expected if cats.get(c, 0) == 0]
        out.append(self.finding(
            "全工程",
            f"变量表 {len(tags)} 个；分类 "
            + "、".join(f"{k} {v}" for k, v in sorted(cats.items()))
            + f"；缺失 {missing}、未知类型 {unknown_type}、"
              f"重复地址 {len(dup_addr)}、重复名称 {len(dup_name)}"
            + (f"；0 对象分类：{zero}" if zero else ""),
            level="info", evidence="T01 19/20；FDI/FDO 需安全变量表"))
        return out

    @staticmethod
    def _get(tag, key: str) -> str:
        v = tag.get(key) if isinstance(tag, dict) else getattr(tag, key, None)
        return str(v or "").strip()
