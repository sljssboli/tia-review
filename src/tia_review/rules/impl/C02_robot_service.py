"""C02 机器人块必须调用机器人服务程序。

评审表 54：机器人服务程序的调用按工位进行区域划分。

口径：
  * 只认 `05.UserProgram` 下 `50–52` 的机器人块；
  * 块内必须出现 `*RobotServe*` 调用；
  * 服务调用的区域参数由工艺/模板决定，本规则只判“有没有调”，具体区域正确性仍人工。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ..projectinfo import declared_robot_blocks
from ...ir import Finding


class C02RobotServiceCall(Rule):
    id = "C02"
    title = "机器人块必须调用机器人服务程序"
    level = "warn"
    checkpoints = [54]
    basis = "评审表 54：机器人服务程序的调用按工位进行区域划分"
    author = "lead"
    status = "enabled"
    category = "机器人程序"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("robot_service") or {}
        root = cfg.get("root") or "05.UserProgram"
        robot_block_rx = re.compile(cfg.get("robot_block_regex") or r"^(?:5[0-9])\.\+?(.+)$")
        robot_token_rx = re.compile(cfg.get("robot_token_regex") or r"^(RF\d+)(?:_R\d+)?_(R\d+)$", re.I)
        service_rx = re.compile(cfg.get("service_callee_regex") or r"(?i)robotserve")

        declared = declared_robot_blocks(ctx)
        if declared is None:
            robots: dict[str, list] = {}
            for block in ctx.blocks:
                if not (getattr(block, "group_path", "") or "").startswith(root):
                    continue
                match = robot_block_rx.match(getattr(block, "name", "") or "")
                token = robot_token_rx.match(match.group(1)) if match else None
                if token:
                    canon = f"{token.group(1)}_{token.group(2)}".upper()
                    robots.setdefault(canon, []).append(block)
        else:
            robots = {identifier: [block] if block is not None else []
                      for identifier, block in declared}

        if not robots:
            if declared is not None:
                return [self.finding(
                    "全工程", "项目信息未登记机器人，C02 无适用对象",
                    level="info", evidence="project-info.devices")]
            return [self.finding(
                "全工程", f"未识别到 {root} 下的机器人块（50–52），无法判定",
                level="warn", evidence=f"机器人块正则 {robot_block_rx.pattern}")]

        out: list[Finding] = []
        for canon in sorted(robots):
            blocks = robots[canon]
            if not blocks:
                out.append(self.finding(
                    canon, f"项目信息登记的机器人 {canon} 对应块未在导出中找到",
                    level="error", evidence="project-info.devices[].block"))
                continue
            for b in blocks:
                callees = []
                for net in getattr(b, "networks", []) or []:
                    for c in getattr(net, "calls", []) or []:
                        callee = c.get("callee") if isinstance(c, dict) else getattr(c, "callee", None)
                        if callee:
                            callees.append(callee)
                hit = sorted({c for c in callees if service_rx.search(c)})
                if not hit:
                    out.append(self.finding(
                        b.name, f"机器人 {canon} 未调用机器人服务程序（*RobotServe*）",
                        level="error", evidence="块内 calls 无 RobotServe"))
                else:
                    out.append(self.finding(
                        b.name, f"机器人 {canon} 服务调用：{'、'.join(hit)}",
                        level="info", evidence="按块内 calls 匹配 RobotServe"))

        out.append(self.finding(
            "全工程", f"机器人服务调用检查：{len(robots)} 台机器人",
            level="info", evidence=f"服务识别正则 {service_rx.pattern}"))
        return out
