"""G01 Graph 块必须被调用，且关键管脚已连接。

评审表 61：Graph 块调用完整、调用块外部管脚填写完善。

必填管脚（SICAR Graph 调用模板）：
  * Input：INIT_SQ / SW_MAN / S_SEL / S_SELOK / S_ON / S_OFF / EN_LMODE / opmode
  * Output：ERR_FLT / LMODE_ENABLED
  * InOut：graph / InterfaceHmi
`ACK_EF`、学习阈值、`externalAlarm` 是可选，不判。
"""

from __future__ import annotations

from ..base import Rule, RuleContext
from ...ir import Finding


class G01GraphCall(Rule):
    id = "G01"
    title = "Graph 块必须被调用且关键管脚已连接"
    level = "error"
    checkpoints = [61]
    basis = "评审表 61：Graph 块调用完整、调用块外部管脚填写完善"
    author = "lead"
    status = "enabled"
    category = "Graph程序"
    requires = ("graph", "lad")

    def _connected(self, pins: dict, name: str) -> bool:
        pin = (pins or {}).get(name)
        if pin is None:
            return False
        if isinstance(pin, dict):
            return bool(pin.get("connected"))
        return bool(getattr(pin, "connected", False))

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("graph_call") or {}
        root = cfg.get("root") or "05.UserProgram"
        language = cfg.get("language") or "GRAPH"
        mandatory = (
            [(p, "Input") for p in (cfg.get("mandatory_inputs")
                                    or ["INIT_SQ", "SW_MAN", "S_SEL", "S_SELOK", "S_ON",
                                        "S_OFF", "EN_LMODE", "opmode"])]
            + [(p, "Output") for p in (cfg.get("mandatory_outputs")
                                       or ["ERR_FLT", "LMODE_ENABLED"])]
            + [(p, "InOut") for p in (cfg.get("mandatory_inout")
                                      or ["graph", "InterfaceHmi"])]
        )

        graphs = [b for b in ctx.blocks
                  if (getattr(b, "group_path", "") or "").startswith(root)
                  and (getattr(b, "language", "") or "") == language]
        if not graphs:
            return [self.finding(
                "全工程", f"未识别到 {root} 下的 Graph 块，无法判定",
                level="warn", evidence=f"language={language}")]

        out: list[Finding] = []
        for g in graphs:
            calls = []
            for b in ctx.blocks:
                for net in getattr(b, "networks", []) or []:
                    for c in getattr(net, "calls", []) or []:
                        callee = c.get("callee") if isinstance(c, dict) else getattr(c, "callee", None)
                        if callee == g.name:
                            calls.append((b, net, c))
            if not calls:
                out.append(self.finding(
                    g.name, "Graph 块没有被任何块调用", level="error"))
                continue
            for caller, net, c in calls:
                pins = c.get("pins") if isinstance(c, dict) else getattr(c, "pins", {}) or {}
                missing = [f"{n}({sec})" for n, sec in mandatory if not self._connected(pins, n)]
                if missing:
                    out.append(self.finding(
                        caller.name,
                        f"Graph 调用 `{g.name}` 缺少/未连接管脚：" + "、".join(missing),
                        level="error", network=getattr(net, "index", None),
                        evidence=f"调用块 {caller.name}"))
            out.append(self.finding(
                g.name,
                f"Graph 调用检查：{len(calls)} 处调用，必填管脚 {len(mandatory)} 个",
                level="info",
                evidence="调用块：" + "、".join(sorted({b.name for b, _, _ in calls}))))

        out.append(self.finding(
            "全工程", f"Graph 调用检查：{len(graphs)} 个 Graph 块",
            level="info"))
        return out
