"""A06 安全设备系统块关键常量管脚取值。

依据《02.SafeOB 安全程序解析》③ 常量标准：
    ESTOP1.ACK_NEC = 1（需手动确认）
    SFDOOR.ACK_NEC = 1、OPEN_NEC = 1（标准）—— 现场以 `SafetyMainGlobal.false` 接线，
           故把 `.false` 视为逻辑 0，而不是强求字面常量
    MUT_P.ENABLE = 1、STOP = 0、DISCTIM1/2 = 500ms

口径：
  * 未接线 → 由 A05 报，本规则跳过；
  * 取值是普通变量（非 true/false、非常量）→ warn“无法判定”，不当违规；
  * 明确取反 → warn（A09 级别为警告）。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding
from ..safety_util import clean_instance, iter_part_pins

_TRUE = {"true", "1", "16#1", "2#1", "8#1"}
_FALSE = {"false", "0", "16#0", "2#0", "8#0"}
_MS = re.compile(r"^(?:t#)?([\d.]+)(ms|s)$")


def _norm(text) -> str:
    return str(text or "").strip().strip('"').strip("'").lower().replace(" ", "")


def _bool_value(text) -> bool | None:
    s = _norm(text)
    if s in _TRUE or s.endswith(".true"):
        return True
    if s in _FALSE or s.endswith(".false"):
        return False
    return None


def _ms_value(text) -> float | None:
    m = _MS.fullmatch(_norm(text))
    if not m:
        return None
    v = float(m.group(1))
    return v * 1000.0 if m.group(2) == "s" else v


class A06SafetyPinValues(Rule):
    id = "A06"
    title = "安全设备系统块关键常量管脚取值必须符合标准"
    level = "warn"
    checkpoints = [22, 23, 24]
    basis = "《02.SafeOB 安全程序解析》A09：ESTOP1.ACK_NEC / SFDOOR.OPEN_NEC / MUT_P.ENABLE/STOP/DISCTIM 的标准取值"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("safety_pins") or {}
        value_rules = cfg.get("value_rules") or {}
        if not value_rules:
            return []

        out: list[Finding] = []
        checked = bad = unknown = 0
        for blk in ctx.blocks:
            for net, name, inst, pins in iter_part_pins(blk):
                wants = value_rules.get(name)
                if not wants:
                    continue
                for pin, rule in sorted(wants.items()):
                    src = (pins.get(pin) or {}).get("source")
                    if not src:
                        continue
                    checked += 1
                    expect = str(rule.get("expect", "")).lower()
                    ok: bool | None
                    if expect in ("true", "false"):
                        got = _bool_value(src)
                        ok = None if got is None else (got == (expect == "true"))
                        shown = "1" if expect == "true" else "0"
                    elif expect.endswith("ms"):
                        got_ms = _ms_value(src)
                        ok = None if got_ms is None else abs(got_ms - float(expect[:-2])) < 1e-6
                        shown = expect
                    else:
                        ok = None
                        shown = expect
                    if ok is None:
                        unknown += 1
                        out.append(self.finding(
                            getattr(blk, "name", ""),
                            f"{name} 实例 {clean_instance(inst)} 的 `{pin}`={src} 无法判定（应为 {shown}）",
                            level="warn", network=net, evidence=f"网络 {net}"))
                    elif not ok:
                        bad += 1
                        out.append(self.finding(
                            getattr(blk, "name", ""),
                            f"{name} 实例 {clean_instance(inst)} 的 `{pin}`={src}，标准应为 {shown}",
                            level="warn", network=net, evidence=f"网络 {net}；A09"))

        if checked == 0:
            out.append(self.finding(
                "全工程", "未识别到需核对常量的安全系统块管脚，无法判定",
                level="warn"))
        else:
            out.append(self.finding(
                "全工程",
                f"核对安全系统块常量管脚 {checked} 个，符合 {checked - bad - unknown} 个，"
                f"不符合 {bad} 个，无法判定 {unknown} 个",
                level="info", evidence="按 safety_pins.json 的 value_rules 逐项核对"))
        return out
