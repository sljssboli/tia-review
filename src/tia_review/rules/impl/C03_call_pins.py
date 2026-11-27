"""C03 OB / 站 Main 调用完整；被调块必填管脚已连接。

评审项 21 / 43。

口径（待《口径确认单-P0-1》确认，未确认时只出 info）：
  1. **OB 调用完整**：`01.MainOB` 下主循环 OB 必须调用 `05.UserProgram` 的全部站 Main
     （`00.*_Main`），`extra_required` 里登记的其他块也必须被调用；
  2. **必填管脚**：只看 `standards/call_pins.json` 的 `pin_whitelist`（被调块 → 必填 Input 列表）。
     白名单为空时**不判违规**，只报“未启用 + 匹配到 N 个调用点”——
     因为接口「无默认值」不代表必填（SICAR 大量 cfg* 可选脚），必须由确认单给口径；
  3. 范围只到用户程序调用：Graph 调用归 G01、机器人块内部调用归 R16、安全区归 A03/A04/A05，
     本规则跳过并计数。

不静默：白名单为空、找不到主 OB、被调块没有该管脚、覆盖跳过的调用点，都要有 info/warn。
"""

from __future__ import annotations

import re
from collections import Counter

from ..base import Rule, RuleContext
from ...ir import Finding


class C03CallPins(Rule):
    id = "C03"
    title = "OB / 站 Main 调用完整；被调块必填管脚已连接"
    level = "info"           # 首版：未确认口径只出 info；缺 OB 调用单独 warn
    checkpoints = [21, 43]
    basis = "评审表 21：OB 与站 Main 调用完整；评审表 43：调用块外部管脚填写完善"
    author = "lead"
    status = "enabled"
    category = "程序块调用"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("call_pins") or {}
        user_cfg = ctx.standard.get("user_program") or {}
        graph_cfg = ctx.standard.get("graph_call") or {}
        robot_cfg = ctx.standard.get("robot_safety_outputs") or {}
        out: list[Finding] = []

        blocks = list(getattr(ctx, "blocks", []) or [])
        if not blocks:
            return [self.finding("全工程", "未加载任何代码块，C03 无法判定", level="warn")]

        graph_names = {b.name for b in blocks
                       if (getattr(b, "language", "") or "") == "GRAPH"
                       and (getattr(b, "group_path", "") or "").startswith(
                           graph_cfg.get("root") or "05.UserProgram")}
        robot_names = self._robots(blocks, robot_cfg)

        out.extend(self._check_ob(blocks, cfg, user_cfg))
        out.extend(self._check_pins(blocks, cfg, graph_names, robot_names))
        return out

    # ---------------- OB 调用完整（21） ----------------
    def _check_ob(self, blocks, cfg: dict, user_cfg: dict) -> list[Finding]:
        out: list[Finding] = []
        ob_cfg = cfg.get("ob") or {}
        group_rx = re.compile(ob_cfg.get("group_regex") or r"^01\.MainOB")
        name_rx = re.compile(ob_cfg.get("ob_block_name_regex") or r"^Main_OB$")
        root = user_cfg.get("root") or "05.UserProgram"
        prefix = user_cfg.get("main_prefix") or "00."
        suffix = user_cfg.get("main_suffix") or "_Main"
        mains = sorted((b for b in blocks
                        if (getattr(b, "group_path", "") or "").startswith(root)
                        and (getattr(b, "name", "") or "").startswith(prefix)
                        and (getattr(b, "name", "") or "").endswith(suffix)),
                       key=lambda b: b.name)
        required = [m.name for m in mains] + list(ob_cfg.get("extra_required") or [])
        obs = sorted((b for b in blocks if group_rx.search(getattr(b, "group_path", "") or "")),
                     key=lambda b: b.name)
        main_obs = [b for b in obs if name_rx.search(getattr(b, "name", "") or "")]
        if not main_obs:
            # 兜底：调用站 Main 最多的 OB（不同工程主 OB 名可能不同）
            scored = [(len({self._callee(c) for n in b.networks for c in n.calls} & set(required)), b)
                      for b in obs]
            scored = [x for x in scored if x[0] > 0]
            if scored:
                main_obs = [max(scored, key=lambda x: x[0])[1]]
        if not main_obs:
            out.append(self.finding("全工程", "未找到调用站 Main 的主循环 OB，C03 无法判定",
                                    level="warn"))
            return out
        if not mains:
            out.append(self.finding("全工程", f"未识别到 {root} 下的站 Main（{prefix}*{suffix}）",
                                    level="warn"))
            return out
        for ob in main_obs:
            callees = {self._callee(c) for n in ob.networks for c in n.calls}
            missing = [name for name in required if name not in callees]
            if missing:
                called_mains = len({m.name for m in mains} & callees)
                out.append(self.finding(
                    ob.name, f"主循环 OB 未调用 {len(missing)} 个站 Main："
                             + "、".join(missing[:10]) + ("…" if len(missing) > 10 else ""),
                    level="warn",
                    evidence=f"站 Main 共 {len(mains)} 个，已调用 {called_mains} 个"))
            else:
                out.append(self.finding(
                    ob.name, f"OB 调用完整：{len(mains)} 个站 Main 全部被调用", level="info"))
        return out

    # ---------------- 必填管脚（43） ----------------
    def _check_pins(self, blocks, cfg: dict, graph_names: set[str],
                    robot_names: set[str]) -> list[Finding]:
        out: list[Finding] = []
        whitelist = {k: list(v or []) for k, v in (cfg.get("pin_whitelist") or {}).items()}
        sections = set(cfg.get("sections") or ["Input"])
        caller_roots = list(cfg.get("caller_roots") or ["01.MainOB", "05.UserProgram"])
        skip_group_rx = [re.compile(p) for p in (cfg.get("skip_caller_group_regex") or [])]
        per_call_cap = int(cfg.get("max_findings_per_call") or 8)
        total_cap = int(cfg.get("max_findings_total") or 200)

        skipped = Counter()
        matched_calls = 0
        missing_by_call: dict[tuple[str, int, str], list[str]] = {}
        config_errors: set[tuple[str, str]] = set()

        for caller in blocks:
            cname = getattr(caller, "name", "") or ""
            cgroup = getattr(caller, "group_path", "") or ""
            if cname in robot_names:
                skipped["机器人块调用（R16）"] += sum(len(n.calls) for n in caller.networks)
                continue
            if any(rx.search(cgroup) for rx in skip_group_rx):
                skipped["安全区调用（A03/A04/A05）"] += sum(len(n.calls) for n in caller.networks)
                continue
            if not any(cgroup.startswith(r) for r in caller_roots):
                skipped["不在用户程序范围"] += sum(len(n.calls) for n in caller.networks)
                continue
            for net in getattr(caller, "networks", []) or []:
                for call in getattr(net, "calls", []) or []:
                    callee = self._callee(call)
                    if callee in graph_names:
                        skipped["Graph 调用（G01）"] += 1
                        continue
                    if callee not in whitelist:
                        continue
                    matched_calls += 1
                    pins = self._pins(call)
                    for pin_name in whitelist[callee]:
                        pin = pins.get(pin_name)
                        if pin is None:
                            config_errors.add((callee, pin_name))
                            continue
                        section = self._pin_section(pin)
                        if sections and section not in sections:
                            continue
                        if not self._connected(pin):
                            missing_by_call.setdefault(
                                (cname, getattr(net, "index", 0), callee), []).append(pin_name)

        for (callee, pin_name) in sorted(config_errors):
            out.append(self.finding(
                "全工程",
                f"白名单登记了 {callee}.{pin_name}，但调用点没有该管脚（配置疑似过期）",
                level="warn", evidence="standards/call_pins.json"))

        emitted = shown_pins = 0
        for (cname, net_index, callee), pins in sorted(missing_by_call.items()):
            if emitted >= total_cap:
                break
            emitted += 1
            shown = pins[:per_call_cap]
            shown_pins += len(shown)
            more = len(pins) - len(shown)
            out.append(self.finding(
                cname, f"调用 `{callee}` 的必填管脚未连接："
                       + "、".join(f"{p}({','.join(sections)})" for p in shown)
                       + (f" 等 {len(pins)} 个" if more else ""),
                level="warn", network=net_index,
                evidence="standards/call_pins.json ← 口径确认单 P0-1"))
        omitted = sum(len(v) for v in missing_by_call.values()) - shown_pins
        if omitted > 0:
            out.append(self.finding("全工程", f"另有 {omitted} 个必填脚缺失未逐条列出", level="info"))

        if not whitelist:
            out.append(self.finding(
                "全工程",
                "必填脚白名单为空（standards/call_pins.json）：必填脚检查未启用，"
                "不判违规；待《口径确认单-P0-1》确认后填入",
                level="info"))
        covered = (self._count_calls(blocks, caller_roots, robot_names)
                   - skipped.get("Graph 调用（G01）", 0))
        out.append(self.finding(
            "全工程",
            f"调用检查覆盖：用户程序调用点（不含 Graph）{covered} 个，"
            f"命中白名单 {matched_calls} 个；跳过 "
            + "、".join(f"{k} {v} 个" for k, v in sorted(skipped.items())),
            level="info"))
        return out

    # ---------------- helpers ----------------
    @staticmethod
    def _callee(call) -> str:
        return call.get("callee", "") if isinstance(call, dict) else getattr(call, "callee", "")

    @staticmethod
    def _pins(call) -> dict:
        return (call.get("pins") or {}) if isinstance(call, dict) else (getattr(call, "pins", {}) or {})

    @staticmethod
    def _pin_section(pin) -> str:
        return pin.get("section", "") if isinstance(pin, dict) else getattr(pin, "section", "")

    @staticmethod
    def _connected(pin) -> bool:
        if isinstance(pin, dict):
            return bool(pin.get("connected")) and bool(pin.get("source"))
        return bool(getattr(pin, "connected", False)) and bool(getattr(pin, "source", None))

    @staticmethod
    def _count_calls(blocks, roots, robot_names) -> int:
        return sum(len(n.calls or [])
                   for b in blocks
                   if (b.name or "") not in robot_names
                   and any((b.group_path or "").startswith(r) for r in roots)
                   for n in b.networks)

    @staticmethod
    def _robots(blocks, cfg: dict) -> set[str]:
        root = cfg.get("root") or "05.UserProgram"
        brx = re.compile(cfg.get("robot_block_regex") or r"^(?:5[0-9])\.\+?(.+)$")
        trx = re.compile(cfg.get("robot_token_regex") or r"^(RF\d+)(?:_R\d+)?_(R\d+)$", re.I)
        names = set()
        for b in blocks:
            if not (b.group_path or "").startswith(root):
                continue
            m = brx.match(b.name or "")
            if m and trx.match(m.group(1)):
                names.add(b.name)
        return names
