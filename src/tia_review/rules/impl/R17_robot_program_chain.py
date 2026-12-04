"""R17 机器人程序号发送/应答/完成链路。

评审表 60。检查 `05.UserProgram` 下 50–52 机器人块：

  * 控制块 `ActualStyle`（程序号/车型来源）与 `Start_Send_Pgno`（发送触发）已连接；
  * 本块内 `StartSendPgno` 有写入，且不是纯自引用（必须有外部来源）；
  * `ACKFinishServic_Active` 被读取（机器人应答）；
  * `DoFinishSegment` 被读取（完成段）；
  * `JobFinish` / `FinishSeg` 被读取（完成信号存在）。

边界：完成信号的上升沿唯一性归 R06；服务调用归 C02；安全输出归 A13。
程序号允许由 DB/服务块直接给，但 `ActualStyle` 必须有来源，不能为空/`?`。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ..projectinfo import declared_robot_blocks
from ...ir import Finding


class R17RobotProgramChain(Rule):
    id = "R17"
    title = "机器人程序号发送/应答/完成链路必须完整"
    level = "warn"
    checkpoints = [60]
    basis = "评审表 60：机器人程序号发送以及完成信号的逻辑是否完善"
    author = "lead"
    status = "enabled"
    category = "机器人程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("robot_program_chain") or {}
        root = cfg.get("root") or "05.UserProgram"
        block_rx = re.compile(cfg.get("robot_block_regex") or r"^(?:5[0-9])\.\+?(.+)$")
        token_rx = re.compile(cfg.get("robot_token_regex")
                              or r"^(RF\d+)(?:_R\d+)?_(R\d+)$", re.I)
        control_fb = cfg.get("control_fb") or "LQrcar_RobotCtl_YASKAWA"

        declared = declared_robot_blocks(ctx)
        if declared is None:
            robots = []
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
                    "全工程", "项目信息未登记机器人，R17 无适用对象",
                    level="info", evidence="project-info.devices")]
            return [self.finding(
                "全工程", f"未识别到 {root} 下的 50–52 机器人块，R17 无法判定",
                level="warn", evidence=f"块名正则 {block_rx.pattern}")]

        out: list[Finding] = []
        ok_robots = 0
        for blk, canon in robots:
            if blk is None:
                out.append(self.finding(
                    canon, f"项目信息登记的机器人 {canon} 对应块未在导出中找到",
                    level="error", evidence="project-info.devices[].block"))
                continue
            calls = self._calls(blk)
            ctl = [c for c in calls if self._callee(c) == control_fb]
            stmts = [s for n in getattr(blk, "networks", []) or []
                     for s in (getattr(n, "statements", []) or [])]
            if not ctl:
                out.append(self.finding(
                    blk.name, f"机器人 {canon} 没有控制调用，程序号链路无法判定",
                    level="warn", evidence="R17 60"))
                continue
            missing = self._check_chain(blk, canon, ctl[0], stmts, cfg, out)
            if not missing:
                ok_robots += 1
                out.append(self.finding(
                    blk.name, f"机器人 {canon} 程序号/应答/完成链路齐全",
                    level="info"))

        out.append(self.finding(
            "全工程",
            f"机器人程序号链路：{len(robots)} 台机器人，四项齐全 {ok_robots} 台；"
            f"完成信号上升沿由 R06 判",
            level="info", evidence="R17 60"))
        return out

    def _check_chain(self, blk, canon, call, stmts, cfg, out) -> list[str]:
        program_pin = cfg.get("program_pin") or "ActualStyle"
        start_pin = cfg.get("start_pin") or "Start_Send_Pgno"
        start_rx = re.compile(cfg.get("start_var_regex") or r"(?i)StartSendPgno")
        ack_rx = re.compile(cfg.get("ack_regex") or r"(?i)ACKFinishServic_Active")
        finish_rx = re.compile(cfg.get("finish_regex") or r"(?i)DoFinishSegment")
        comp_rx = re.compile(cfg.get("completion_regex") or r"(?i)JobFinish|FinishSeg")
        source_rx = re.compile(cfg.get("program_source_regex")
                               or r"(?i)Pro_Code|ProgNo|PgNO")
        text = "\n".join(stmts)
        missing: list[str] = []

        program = self._pin_source(call, program_pin)
        if not program or program in ("?", "??"):
            missing.append("程序号来源")
            out.append(self.finding(
                blk.name, f"机器人 {canon} 的 `{program_pin}` 未连接/无法判定",
                level="warn", evidence="R17 60 程序号"))
        elif not source_rx.search(program):
            missing.append("程序号来源")
            out.append(self.finding(
                blk.name, f"机器人 {canon} 的 `{program_pin}` 来源 `{program}` "
                          f"不像程序号/车型变量",
                level="warn", evidence="R17 60 程序号"))

        start = self._pin_source(call, start_pin)
        if not start or start in ("?", "??"):
            missing.append("发送触发")
            out.append(self.finding(
                blk.name, f"机器人 {canon} 的 `{start_pin}` 未连接/无法判定",
                level="warn", evidence="R17 60 发送"))

        assigns = self._start_assignments(stmts, start_rx)
        if not assigns:
            missing.append("发送写入")
            out.append(self.finding(
                blk.name, f"机器人 {canon} 未找到 `StartSendPgno` 写入",
                level="warn", evidence="R17 60 发送"))
        elif not any(self._has_external(rhs, start_rx) for _lhs, rhs in assigns):
            missing.append("发送来源")
            out.append(self.finding(
                blk.name, f"机器人 {canon} 的 `StartSendPgno` 只自引用，没有外部来源",
                level="warn", evidence=f"{len(assigns)} 处赋值"))
        elif not start:
            missing.append("发送读取")
            out.append(self.finding(
                blk.name, f"机器人 {canon} 的 `StartSendPgno` 只写不读（控制脚未接）",
                level="warn", evidence="R17 60 发送"))

        for label, rx in (("应答", ack_rx), ("完成段", finish_rx), ("完成信号", comp_rx)):
            if not rx.search(text):
                missing.append(label)
                out.append(self.finding(
                    blk.name, f"机器人 {canon} 缺少{label}读取（{rx.pattern}）",
                    level="warn", evidence="R17 60 链路"))
        return missing

    @staticmethod
    def _start_assignments(stmts, start_rx):
        out = []
        rx = re.compile(r"^\s*([^=;]+?)\s*:=\s*(.*?);?\s*$")
        for st in stmts:
            m = rx.match(st or "")
            if m and start_rx.search(m.group(1)):
                out.append((m.group(1), m.group(2)))
        return out

    @staticmethod
    def _has_external(rhs: str, start_rx) -> bool:
        s = start_rx.sub("", rhs or "")
        s = re.sub(r"(?i)\bNOT\b", "", s)
        return bool(re.search(r"[A-Za-z0-9_\"]", s))

    @staticmethod
    def _calls(block):
        return [c for n in getattr(block, "networks", []) or []
                for c in (getattr(n, "calls", []) or [])]

    @staticmethod
    def _callee(call) -> str:
        return call.get("callee", "") if isinstance(call, dict) else getattr(call, "callee", "")

    @staticmethod
    def _pin_source(call, name: str) -> str:
        pins = call.get("pins") if isinstance(call, dict) else getattr(call, "pins", None)
        pin = (pins or {}).get(name)
        if pin is None:
            return ""
        if isinstance(pin, dict):
            return str(pin.get("source") or "").strip() if pin.get("connected") else ""
        return str(getattr(pin, "source", "") or "").strip() \
            if getattr(pin, "connected", False) else ""
