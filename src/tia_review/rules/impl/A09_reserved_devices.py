"""A09 模板预留安全设备开关。

奇瑞焊装现场并不使用 SICAR 模板里的全部预留位（例如滑门 AllSlideDoorOk）。
预留位默认 **不检查**；现场真正使用后，把 `standards/reserved_devices.json` 里
对应设备的 `enabled` 改为 true，本规则才要求它必须被实现。

口径：
  * enabled=false → info（明确写出“跳过”，不能静默通过）；
  * enabled=true  → 用 detect_regex 在全部安全块语句里找实现；找不到报 error；
  * 汇总输出“启用 N / 跳过 M”，避免空转。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding


class A09ReservedDevices(Rule):
    id = "A09"
    title = "模板预留安全设备开关：未启用不检查，启用后必须实现"
    level = "info"
    checkpoints = [28]
    basis = "SICAR 模板预留位（滑门 AllSlideDoorOk、机器人急停/安全门输出）；用户口径：无此设备时默认关闭"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("reserved_devices") or {}
        devices = cfg.get("devices") or []
        if not devices:
            return [self.finding(
                "全工程",
                "未配置模板预留设备清单（standards/reserved_devices.json），无法判定",
                level="warn")]

        statements: list[tuple[str, int, str]] = []
        for blk in ctx.blocks:
            name = getattr(blk, "name", "") or ""
            for net in getattr(blk, "networks", []) or []:
                for st in getattr(net, "statements", []) or []:
                    statements.append((name, getattr(net, "index", 0), st))

        out: list[Finding] = []
        skipped: list[str] = []
        enabled_n = 0
        for dev in devices:
            title = dev.get("name") or dev.get("key") or "?"
            if not dev.get("enabled"):
                skipped.append(title)
                continue
            enabled_n += 1
            pattern = dev.get("detect_regex") or ""
            if not pattern:
                out.append(self.finding(
                    "全工程", f"预留设备 `{title}` 已启用，但未配置 detect_regex",
                    level="warn"))
                continue
            rx = re.compile(pattern)
            hits = [(b, n, s) for b, n, s in statements if rx.search(s)]
            if not hits:
                out.append(self.finding(
                    "全工程",
                    f"模板预留设备 `{title}` 已启用，但全工程未发现任何实现",
                    level="error",
                    evidence=f"位置：{dev.get('where', '')}；正则：{pattern}"))
            else:
                b0, n0, _ = hits[0]
                out.append(self.finding(
                    "全工程", f"模板预留设备 `{title}` 已启用，已实现 {len(hits)} 处",
                    level="info", evidence=f"首处：{b0} 网络 {n0}"))

        if skipped:
            out.append(self.finding(
                "全工程",
                "模板预留设备开关关闭（不检查）：" + "、".join(skipped),
                level="info",
                evidence="现场使用后把 standards/reserved_devices.json 的 enabled 改为 true"))
        out.append(self.finding(
            "全工程",
            f"模板预留设备 {len(devices)} 项：启用 {enabled_n}，跳过 {len(skipped)}",
            level="info"))
        return out
