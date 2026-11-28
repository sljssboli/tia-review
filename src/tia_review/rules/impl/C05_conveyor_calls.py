"""C05 输送 FB 的邻站状态与变量编号。

评审表 75。对象为 `conveyor_calls.json` 指定的 `LQrcar_StyleConvey`：

  * Transfer_In / Transfer_Out / Cycle_Complete / Actual / Transfer / Pre_Transfer 必须已连接；
  * 实例 `#StyleConvey[N]` 的下标 N 必须能解析；
  * Transfer_In/Out 的 DB 下标、Actual/Transfer 的 HMI 下标必须与 N 一致；
  * StyleConvey 模板没有 HW_ID 管脚，硬件 ID 只能由 roller/updown 或图纸人工确认，
    规则输出 info，不伪造“已检查硬件 ID”。

RF-PLC19 有 7 个对象；PLC13 有 16 个（10/11 的 Pre_Transfer 未接，会报 warn）。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding


class C05ConveyorCalls(Rule):
    id = "C05"
    title = "输送 FB 的邻站状态与变量编号必须完善"
    level = "warn"
    checkpoints = [75]
    basis = "评审表 75：输送功能块的外部管脚（硬件 ID、相邻工位状态、变量编号）"
    author = "lead"
    status = "enabled"
    category = "输送/驱动器"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("conveyor_calls") or {}
        fb = cfg.get("fb") or "LQrcar_StyleConvey"
        required = list(cfg.get("required_pins") or [])
        index_rx = re.compile(cfg.get("instance_regex") or r"StyleConvey\[(\d+)\]")
        index_pins = list(cfg.get("index_pins") or [])
        hmi_pins = list(cfg.get("hmi_pins") or [])
        hardware_pin = cfg.get("hardware_pin") or "HW_ID"

        hits = [(blk, net, c) for blk, net, c in self._all_calls(ctx)
                if self._callee(c) == fb]
        if not hits:
            return [self.finding(
                "全工程", f"输送 FB `{fb}` 匹配 0 个对象；本工程无法验收",
                level="warn", evidence="C05 75；0 对象不得当通过")]

        out: list[Finding] = []
        missing_neighbor = 0
        index_bad = 0
        hardware = 0
        for blk, net, call in hits:
            inst = str(self._inst(call) or "")
            m = index_rx.search(inst)
            if not m:
                out.append(self.finding(
                    blk.name, f"输送调用实例 `{inst or '?'}` 无法解析编号",
                    level="warn", network=getattr(net, "index", None)))
                continue
            idx = int(m.group(1))
            for pin in required:
                if not self._connected(call, pin):
                    if pin == "Pre_Transfer":
                        missing_neighbor += 1
                    out.append(self.finding(
                        blk.name, f"输送实例 `{inst}` 必填脚 `{pin}` 未连接/无法判定",
                        level="warn", network=getattr(net, "index", None),
                        evidence="C05 75 邻站/变量编号"))
            for pin in index_pins + hmi_pins:
                src = self._source(call, pin)
                if not src:
                    continue
                if not re.search(rf"StyleConvey\[{idx}\]", src):
                    index_bad += 1
                    out.append(self.finding(
                        blk.name, f"输送实例 `{inst}` 的 `{pin}` 变量下标与实例不一致：{src}",
                        level="warn", network=getattr(net, "index", None),
                        evidence="C05 75 变量编号"))
            if self._connected(call, hardware_pin):
                hardware += 1

        out.append(self.finding(
            "全工程",
            f"输送 FB `{fb}`：{len(hits)} 个调用；邻站 Pre_Transfer 缺失 {missing_neighbor}、"
            f"变量下标不一致 {index_bad}、HW_ID 已接 {hardware}；"
            f"StyleConvey 模板{'有' if hardware else '无'} HW_ID 管脚",
            level="info", evidence="C05 75"))
        return out

    @staticmethod
    def _all_calls(ctx):
        return [(blk, net, c)
                for blk in getattr(ctx, "blocks", []) or []
                for net in getattr(blk, "networks", []) or []
                for c in getattr(net, "calls", []) or []]

    @staticmethod
    def _callee(call) -> str:
        return call.get("callee", "") if isinstance(call, dict) else getattr(call, "callee", "")

    @staticmethod
    def _inst(call):
        return call.get("instance_db") if isinstance(call, dict) else getattr(call, "instance_db", None)

    @staticmethod
    def _source(call, name: str) -> str:
        pins = call.get("pins") if isinstance(call, dict) else getattr(call, "pins", None)
        pin = (pins or {}).get(name)
        if pin is None:
            return ""
        if isinstance(pin, dict):
            return str(pin.get("source") or "").strip() if pin.get("connected") else ""
        return str(getattr(pin, "source", "") or "").strip() \
            if getattr(pin, "connected", False) else ""

    @classmethod
    def _connected(cls, call, name: str) -> bool:
        return bool(cls._source(call, name))
