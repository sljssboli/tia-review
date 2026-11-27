"""R01 工位 MainDB 的完成记忆保持信号必须勾选断电保持。

依据：断电保持勾选清单 DB1800 段（`00.+MB540MainDB`）
  - 勾选：`Robot`（以机器人为 Graph 的完工信号）、`Station`
  - 其余 9 项明确"不要勾选"（按口径只查一个方向，不报多勾）
口径：
  - 只查顶层成员；`Station`/`Robot` 不存在 → "无法判定"，不算违规（选项 A）
  - `Remanence == "Retain"` 才算勾选；`SetInIDB` 也算未勾（保持由 IDB 决定）
"""

from __future__ import annotations

from ..base import Rule, RuleContext
from ...ir import Finding


class R01MainDbFinishRetain(Rule):
    id = "R01"
    title = "工位 MainDB 的完成记忆保持信号（Station / Robot）必须勾选断电保持"
    level = "error"
    checkpoints = [65]
    basis = "断电保持勾选清单 DB1800 段：Robot（机器人工完信号）、Station 为勾选项"
    author = "lead"
    status = "enabled"
    category = "断电保持"
    requires = ("db",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.retention("maindb")
        if not cfg:
            return []
        required = list(cfg.get("require_retain", []))
        if_present = list(cfg.get("also_check_if_present", []))
        optional = set(cfg.get("optional_members", []))
        on_missing = cfg.get("on_missing", "skip")
        key = cfg.get("match", {}).get("name_contains", "MainDB")

        out: list[Finding] = []
        for db in ctx.dbs:
            if key not in db.name:
                continue

            # ① required：不存在要记"无法判定"
            for member in required:
                m = db.top(member)
                if m is None:
                    if on_missing == "skip":
                        out.append(self.finding(
                            db.name,
                            f"成员 `{member}` 不存在，无法判定（不算违规）",
                            level="info",
                            evidence=f"{db.name}（DB{db.number}）顶层成员 {len(db.members)} 个",
                        ))
                    else:
                        out.append(self.finding(
                            db.name, f"成员 `{member}` 不存在（按配置应判违规）", level="error"))
                    continue
                if not m.retained:
                    out.append(self.finding(
                        db.name,
                        f"`{member}` 未勾选断电保持（Remanence={m.remanence}）",
                        level="error" if member not in optional else "warn",
                        evidence=f"{m.section} / {m.datatype}",
                    ))

            # ② 有则查：不存在不产生任何提示（避免噪音）
            for member in if_present:
                m = db.top(member)
                if m is not None and not m.retained:
                    out.append(self.finding(
                        db.name,
                        f"`{member}` 存在但未勾选断电保持（Remanence={m.remanence}）",
                        level="warn",
                        evidence=f"{m.section} / {m.datatype}",
                    ))
        return out
