"""A13 机器人急停/安全门安全输出必须成对且已赋值。

依据评审表 26：PLC 给线体以及机器人的急停安全输出必须填写。

口径（项目实测）：
  * 机器人块在 `05.UserProgram` 下，块名 `50–52.+RFxxx_Rxx`；
  * 站号可能带 `_R1`，输出名不带：`50.+RF030_R1_R01` → `RF030_R01_ESTOP_OutPut`；
  * 每个机器人必须同时有 `_ESTOP_OutPut` 和 `_SafetyDoor_OutPut`；
  * 输出语句必须是 `目标 := 条件`，RHS 为空/`?` 判“无法判定”；
  * 输出没有对应机器人块 → warn（防止复制残留）。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ..projectinfo import declared_robot_blocks
from ...ir import Finding


class A13RobotSafetyOutputs(Rule):
    id = "A13"
    title = "机器人急停/安全门安全输出必须成对且已赋值"
    level = "error"
    checkpoints = [26]
    basis = "评审表 26：PLC 给线体以及机器人的急停安全输出必须填写"
    author = "lead"
    status = "enabled"
    category = "安全程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("robot_safety_outputs") or {}
        root = cfg.get("root") or "05.UserProgram"
        robot_block_rx = re.compile(cfg.get("robot_block_regex") or r"^(?:5[0-9])\.\+?(.+)$")
        robot_token_rx = re.compile(cfg.get("robot_token_regex") or r"^(RF\d+)(?:_R\d+)?_(R\d+)$", re.I)
        estop_suffix = cfg.get("estop_suffix") or "_ESTOP_OutPut"
        door_suffix = cfg.get("door_suffix") or "_SafetyDoor_OutPut"
        target_rx = re.compile(cfg.get("output_target_regex")
                               or r"(?i)^(.+?)(_ESTOP_OutPut|_SafetyDoor_OutPut)$")

        # 机器人块 → 规范化机器人名（RF030_R1_R01 -> RF030_R01）
        declared = declared_robot_blocks(ctx)
        robots: dict[str, list] = {}
        if declared is None:
            for b in ctx.blocks:
                if not (getattr(b, "group_path", "") or "").startswith(root):
                    continue
                m = robot_block_rx.match(getattr(b, "name", "") or "")
                if not m:
                    continue
                tm = robot_token_rx.match(m.group(1))
                if not tm:
                    continue
                canon = f"{tm.group(1)}_{tm.group(2)}".upper()
                robots.setdefault(canon, []).append(b)
        else:
            robots = {identifier: [block] if block is not None else []
                      for identifier, block in declared}

        # 输出目标 → 是否赋值
        outputs: dict[str, dict[str, bool]] = {}
        for b in ctx.blocks:
            for net in getattr(b, "networks", []) or []:
                for st in getattr(net, "statements", []) or []:
                    if ":=" not in st:
                        continue
                    lhs, rhs = st.split(":=", 1)
                    lhs = lhs.strip().strip('"').strip()
                    m = target_rx.match(lhs)
                    if not m:
                        continue
                    canon = m.group(1).upper()
                    suffix = m.group(2)
                    rhs = rhs.strip().strip(";").strip()
                    assigned = bool(rhs) and rhs not in ("?", "??")
                    outputs.setdefault(canon, {})[suffix] = (
                        outputs.get(canon, {}).get(suffix, False) or assigned)

        if not robots:
            if declared is not None:
                return [self.finding(
                    "全工程", "项目信息未登记机器人，A13 无适用对象",
                    level="info", evidence="project-info.devices")]
            return [self.finding(
                "全工程", f"未识别到 {root} 下的机器人块（50–52），无法判定",
                level="warn", evidence=f"机器人块正则 {robot_block_rx.pattern}")]

        out: list[Finding] = []
        for canon in sorted(robots):
            bs = robots[canon]
            if not bs:
                out.append(self.finding(
                    canon, f"项目信息登记的机器人 {canon} 对应块未在导出中找到",
                    level="error", evidence="project-info.devices[].block"))
                continue
            got = outputs.get(canon, {})
            missing = [s for s in (estop_suffix, door_suffix) if s not in got]
            where = "、".join(getattr(b, "name", "?") for b in bs)
            if missing:
                out.append(self.finding(
                    bs[0].name, f"机器人 {canon} 缺少安全输出：" + "、".join(missing),
                    level="error", evidence=f"机器人块：{where}"))
            else:
                out.append(self.finding(
                    bs[0].name, f"机器人 {canon} 安全输出成对：{estop_suffix} / {door_suffix}",
                    level="info", evidence=f"机器人块：{where}"))
            for suffix, assigned in sorted(got.items()):
                if not assigned:
                    out.append(self.finding(
                        bs[0].name, f"安全输出 `{canon}{suffix}` 未赋值或值无法判定",
                        level="error", evidence=f"机器人块：{where}"))

        orphans = sorted(set(outputs) - set(robots))
        for canon in orphans:
            out.append(self.finding(
                "全工程", f"安全输出 `{canon}` 没有对应的机器人块（疑似复制残留）",
                level="warn", evidence="05.UserProgram 下无对应 50–52 块"))

        total = sum(len(v) for v in outputs.values())
        out.append(self.finding(
            "全工程",
            f"机器人安全输出检查：{len(robots)} 台机器人、{total} 个输出目标",
            level="info",
            evidence=f"成对要求 {estop_suffix} + {door_suffix}"))
        return out
