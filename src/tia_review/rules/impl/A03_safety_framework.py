"""A03 安全框架块与接口数据块必须齐全。

依据《02.SafeOB 安全程序解析》目录骨架：
  * SafetyInterface：FC9900 / FC9901 / FC10005 / FB10000（A10）
  * 接口 DB：DB9900 / DB9901 / DB10002 / DB10005（A14）
  * 主安全块背景 DB：InstSafetyMain1（A22）

口径：块不存在 → error；存在但类型/编号不符 → error；
      完全没有 02.SafeOB 组 → 只报一条 warn（数据不足，不刷 9 条假违规）。
"""

from __future__ import annotations

from ..base import Rule, RuleContext
from ...ir import Finding


class A03SafetyFramework(Rule):
    id = "A03"
    title = "安全框架块与接口数据块必须齐全"
    level = "error"
    checkpoints = [21, 29]
    basis = "《02.SafeOB 安全程序解析》A10/A14/A22：FC9900/FC9901/FC10005/FB10000 + DB9900/9901/10002/10005 + InstSafetyMain1"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("safety_framework") or {}
        groups = list(cfg.get("safe_groups") or [cfg.get("safe_group") or "02.SafeOB"])
        want_blocks = cfg.get("blocks") or []
        want_dbs = cfg.get("dbs") or []
        want_idb = cfg.get("main_instance_db") or {}

        blocks = {getattr(b, "name", ""): b for b in ctx.blocks}
        dbs = {getattr(d, "name", ""): d for d in ctx.dbs}

        def _in_group(b) -> bool:
            path = (getattr(b, "group_path", "") or "").lower()
            return any(g.lower() in path for g in groups)

        in_group = [b for b in ctx.blocks if _in_group(b)]
        if not in_group and not any(name in blocks for name in [w.get("name") for w in want_blocks]):
            return [self.finding(
                "全工程",
                "未识别到安全程序组 `" + "/".join(groups) + "`（可能只导出了用户程序），无法判定框架是否齐全",
                level="warn")]

        out: list[Finding] = []
        ok = 0
        for want in want_blocks:
            name = want.get("name") or ""
            blk = blocks.get(name)
            if blk is None:
                out.append(self.finding(
                    "全工程", f"缺少安全框架块 `{name}`（{want.get('clause', '')}）",
                    level="error", evidence=f"应为 {want.get('type')} {want.get('number')}"))
                continue
            ok += 1
            if (getattr(blk, "block_type", "") or "").upper() != (want.get("type") or "").upper():
                out.append(self.finding(
                    name, f"块类型为 {getattr(blk, 'block_type', '')}，应为 {want.get('type')}",
                    level="error"))
            if str(getattr(blk, "number", "")) != str(want.get("number")):
                out.append(self.finding(
                    name, f"块编号为 {getattr(blk, 'number', '')}，应为 {want.get('number')}",
                    level="error"))

        for want in want_dbs:
            name = want.get("name") or ""
            db = dbs.get(name)
            if db is None:
                out.append(self.finding(
                    "全工程", f"缺少安全接口数据块 `{name}`",
                    level="error", evidence=f"应为 {want.get('tag')} DB{want.get('number')}"))
                continue
            ok += 1
            if str(getattr(db, "number", "")) != str(want.get("number")):
                out.append(self.finding(
                    name, f"DB 编号为 {getattr(db, 'number', '')}，应为 {want.get('number')}",
                    level="error"))
            tag = getattr(db, "tag", "") or ""
            if (want.get("tag") or "") and not tag.endswith(want["tag"]):
                out.append(self.finding(
                    name, f"DB 类型为 {tag}，应为 {want['tag']}", level="error"))

        idb_name = want_idb.get("name") or ""
        if idb_name:
            idb = dbs.get(idb_name)
            if idb is None:
                out.append(self.finding(
                    "全工程", f"缺少主安全块背景 DB `{idb_name}`（A22）",
                    level="error", evidence=f"应为 DB{want_idb.get('number')}"))
            else:
                ok += 1
                if str(getattr(idb, "number", "")) != str(want_idb.get("number")):
                    out.append(self.finding(
                        idb_name, f"背景 DB 编号为 {getattr(idb, 'number', '')}，应为 {want_idb.get('number')}",
                        level="error"))

        total = len(want_blocks) + len(want_dbs) + (1 if idb_name else 0)
        out.append(self.finding(
            "全工程", f"安全框架检查对象 {total} 项，齐全 {ok} 项",
            level="info", evidence=f"安全程序组内块 {len(in_group)} 个"))
        return out
