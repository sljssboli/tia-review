"""R08 安全程序结构检查。

依据 Q/ME/BD—GZ013 V1.3 第 4 章：安全设备（急停/光栅/扫描仪/安全门）必须由
**安全程序**统一采集，并按安全区汇总。

三条判定：
  1. **分区三件套完整**：`SafetyZoneNN_In` / `_Out` / `_Call` 缺一即 error
  2. **系统块只能在安全程序内调用**：ESTOP1 / MUT_P / SFDOOR 若出现在非安全块
     （标准程序或普通 LAD）→ error（安全信号不该由标准程序采集）
  3. **每区 _In 必须有急停采集**：某区 `_In` 里没有 ESTOP1 → error

不静默：输出识别到的安全区数、各区系统块计数、安全块总数（坑 26）。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding


class R08SafetyProgram(Rule):
    id = "R08"
    title = "安全程序结构检查：分区三件套齐全 + 系统块只在安全程序内调用"
    level = "error"
    checkpoints = [61]
    basis = "Q/ME/BD—GZ013 V1.3 第 4 章：安全设备由安全程序统一采集，按安全区汇总"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("safety_program") or {}
        if not cfg:
            return []
        zrx = re.compile(cfg.get("zone_regex") or r"SafetyZone(\d+)_(In|Out|Call)")
        suffixes = list(cfg.get("zone_suffixes") or ["In", "Out", "Call"])
        sysblks = set(cfg.get("system_blocks") or ["ESTOP1", "MUT_P", "SFDOOR"])
        srx = re.compile(cfg.get("safety_block_regex") or r"(?i)safety")
        per_zone = list(cfg.get("require_per_zone") or [])

        zones: dict[str, dict[str, object]] = {}
        safety_blocks = 0
        out: list[Finding] = []

        # 归集分区与系统块位置
        for blk in ctx.blocks:
            lang = (getattr(blk, "language", "") or "")
            is_safe = lang.upper().startswith("F_") or bool(srx.search(blk.name or ""))
            if is_safe:
                safety_blocks += 1
            zone = None
            m = zrx.search(blk.name or "")
            if m:
                zone = m.group(1)
                zones.setdefault(zone, {})[m.group(2)] = blk

            counts: dict[str, int] = {}
            for net in getattr(blk, "networks", []) or []:
                for name, n in (net.unsupported_parts or {}).items():
                    if name in sysblks:
                        counts[name] = counts.get(name, 0) + int(n)
            if not counts:
                continue
            if not is_safe:
                out.append(self.finding(
                    blk.name,
                    "系统块 " + "/".join(sorted(counts)) + " 出现在非安全块中",
                    level="error",
                    evidence="安全设备信号应由安全程序采集（第 4 章）"))
            if zone:
                slot = zones[zone].get("counts")
                if not isinstance(slot, dict):
                    slot = {}
                    zones[zone]["counts"] = slot
                for k, v in counts.items():
                    slot[k] = slot.get(k, 0) + v

        # ① 三件套完整性
        for z in sorted(zones):
            have = zones[z]
            miss = [s for s in suffixes if s not in have]
            if miss:
                out.append(self.finding(
                    f"安全区 {z}",
                    "缺少块：" + "、".join(f"SafetyZone{z}_{s}" for s in miss),
                    level="error",
                    evidence="每个安全区应有 In / Out / Call 三件套"))

        # ② 每区 _In 必须有指定系统块
        for z in sorted(zones):
            counts = zones[z].get("counts") or {}
            for sb in per_zone:
                if not counts.get(sb):
                    out.append(self.finding(
                        f"安全区 {z}",
                        f"该区未见 `{sb}` 调用（急停采集缺失）",
                        level="error",
                        evidence=f"SafetyZone{z}_In / _Out / _Call 内均未统计到"))

        # ③ 事实输出
        for z in sorted(zones):
            counts = zones[z].get("counts") or {}
            detail = "、".join(f"{k} {v}" for k, v in sorted(counts.items())) or "无系统块"
            out.append(self.finding(
                f"安全区 {z}",
                f"三件套齐全；系统块：{detail}",
                level="info"))
        out.append(self.finding(
            "全工程",
            f"识别安全区 {len(zones)} 个，安全块 {safety_blocks} 个",
            level="info",
            evidence=f"分区正则 {zrx.pattern}"))
        return out
