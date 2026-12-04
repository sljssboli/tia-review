"""R16 机器人调用块的名称/车型/模式/故障管脚。

评审表 56。检查 `05.UserProgram` 下 50–52 机器人块：

  * 必须调用一次机器人控制块（`LQrcar_RobotCtl_YASKAWA`）；
  * 控制块必填脚：Robot_Name / Input_Mode / ActualStyle / BiwNO /
    Enable_Service / RIPNetAlarm 必须已连接、非空、非 `?`；
  * 必须有故障调用（`RobotFault_YASAKAWA.RobotFaultOutput`、
    `LQrcar_RobotDCPFault.RobotFaultCode` 已连接）和消息调用；
  * 控制调用的背景 DB 实例名必须非空且为局部实例（`#...`）。

边界：服务调用归 C02、安全输出归 A13、Tool_NO 值归 R12、通用调用脚归 C03。
背景 DB 的“类型匹配”需要接口 IR，当前 IR 未导出，因此只查实例名，不伪造类型结论。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ..projectinfo import declared_robot_blocks
from ...ir import Finding


class R16RobotCallPins(Rule):
    id = "R16"
    title = "机器人调用块的名称/车型/模式/故障管脚必须完善"
    level = "warn"
    checkpoints = [56]
    basis = "评审表 56：机器人功能的调用块外部管脚是否完善（名称、车型、模式、故障）"
    author = "lead"
    status = "enabled"
    category = "机器人程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("robot_call_pins") or {}
        root = cfg.get("root") or "05.UserProgram"
        block_rx = re.compile(cfg.get("robot_block_regex") or r"^(?:5[0-9])\.\+?(.+)$")
        token_rx = re.compile(cfg.get("robot_token_regex")
                              or r"^(RF\d+)(?:_R\d+)?_(R\d+)$", re.I)
        control_fb = cfg.get("control_fb") or "LQrcar_RobotCtl_YASKAWA"
        required = list(cfg.get("required_pins") or [])
        fault_calls = cfg.get("fault_calls") or {}
        message_fbs = set(cfg.get("message_fbs") or [])

        declared = declared_robot_blocks(ctx)
        if declared is None:
            robots: list[tuple[object | None, str]] = []
            for blk in getattr(ctx, "blocks", []) or []:
                if not (getattr(blk, "group_path", "") or "").startswith(root):
                    continue
                m = block_rx.match(getattr(blk, "name", "") or "")
                tm = token_rx.match(m.group(1)) if m else None
                if tm:
                    robots.append((blk, f"{tm.group(1)}_{tm.group(2)}".upper()))
        else:
            robots = [(block, identifier) for identifier, block in declared]
        if not robots:
            if declared is not None:
                return [self.finding(
                    "全工程", "项目信息未登记机器人，R16 无适用对象",
                    level="info", evidence="project-info.devices")]
            return [self.finding(
                "全工程", f"未识别到 {root} 下的 50–52 机器人块，R16 无法判定",
                level="warn", evidence=f"块名正则 {block_rx.pattern}")]

        out: list[Finding] = []
        total_ctl = total_fault = total_msg = 0
        for blk, canon in robots:
            if blk is None:
                out.append(self.finding(
                    canon, f"项目信息登记的机器人 {canon} 对应块未在导出中找到",
                    level="error", evidence="project-info.devices[].block"))
                continue
            calls = self._calls(blk)
            ctl = [c for c in calls if self._callee(c) == control_fb]
            total_ctl += len(ctl)
            if not ctl:
                out.append(self.finding(
                    blk.name, f"机器人 {canon} 未调用控制块 `{control_fb}`",
                    level="warn", evidence="R16 56"))
                continue
            if len(ctl) > 1:
                out.append(self.finding(
                    blk.name, f"机器人 {canon} 调用控制块 {len(ctl)} 次（应唯一）",
                    level="warn", evidence="R16 56"))
            for call in ctl:
                self._check_control(blk, canon, call, required, cfg, out)
            total_fault += self._check_faults(blk, canon, calls, fault_calls, out)
            if message_fbs and not any(self._callee(c) in message_fbs for c in calls):
                out.append(self.finding(
                    blk.name, f"机器人 {canon} 缺少机器人消息调用："
                    + "、".join(sorted(message_fbs)),
                    level="warn", evidence="R16 56 故障/消息"))
            total_msg += sum(1 for c in calls if self._callee(c) in message_fbs)
            out.append(self.finding(
                blk.name, f"机器人 {canon}：控制 {len(ctl)} 个、故障调用 "
                f"{sum(1 for c in calls if self._callee(c) in fault_calls)} 个、"
                f"消息 {sum(1 for c in calls if self._callee(c) in message_fbs)} 个",
                level="info"))

        out.append(self.finding(
            "全工程",
            f"机器人调用检查：{len(robots)} 台机器人、{total_ctl} 个控制调用、"
            f"{total_fault} 个故障调用、{total_msg} 个消息调用",
            level="info", evidence="R16 56；服务/安全/工具号归 C02/A13/R12"))
        return out

    def _check_control(self, blk, canon, call, required, cfg, out) -> None:
        inst = self._inst(call)
        if not inst:
            out.append(self.finding(
                blk.name, f"机器人 {canon} 控制调用缺少背景 DB 实例名",
                level="warn", evidence="R16 56"))
        elif not str(inst).startswith("#"):
            out.append(self.finding(
                blk.name, f"机器人 {canon} 控制调用背景 DB `{inst}` 不是局部实例",
                level="warn", evidence="R16 56；类型匹配当前无法判定"))
        for pin in required:
            src = self._pin_source(call, pin)
            if not src or src in ("?", "??"):
                out.append(self.finding(
                    blk.name, f"机器人 {canon} 控制块必填脚 `{pin}` 未连接/无法判定",
                    level="warn", evidence=f"控制块 {self._callee(call)}"))
        name = self._pin_source(call, cfg.get("name_pin") or "Robot_Name")
        if name and (name.startswith("'") or name.startswith('"')) \
                and canon not in name.upper():
            out.append(self.finding(
                blk.name, f"机器人 {canon} 的 Robot_Name=`{name}` 与块名不一致",
                level="warn", evidence="R16 56 名称"))

    def _check_faults(self, blk, canon, calls, fault_calls, out) -> int:
        found = 0
        for fb, pins in (fault_calls or {}).items():
            hits = [c for c in calls if self._callee(c) == fb]
            if not hits:
                out.append(self.finding(
                    blk.name, f"机器人 {canon} 缺少故障调用 `{fb}`",
                    level="warn", evidence="R16 56 故障"))
                continue
            found += len(hits)
            for pin in pins or []:
                if not self._pin_source(hits[0], pin):
                    out.append(self.finding(
                        blk.name, f"机器人 {canon} 的 `{fb}.{pin}` 未连接/无法判定",
                        level="warn", evidence="R16 56 故障"))
        return found

    @staticmethod
    def _calls(block):
        return [c for n in getattr(block, "networks", []) or []
                for c in (getattr(n, "calls", []) or [])]

    @staticmethod
    def _callee(call) -> str:
        return call.get("callee", "") if isinstance(call, dict) else getattr(call, "callee", "")

    @staticmethod
    def _inst(call):
        return call.get("instance_db") if isinstance(call, dict) else getattr(call, "instance_db", None)

    @staticmethod
    def _pin_source(call, name: str) -> str:
        pins = call.get("pins") if isinstance(call, dict) else getattr(call, "pins", None)
        pin = (pins or {}).get(name)
        if pin is None:
            return ""
        if isinstance(pin, dict):
            return str(pin.get("source") or "").strip() if pin.get("connected") else ""
        return str(getattr(pin, "source", "") or "").strip() if getattr(pin, "connected", False) else ""
