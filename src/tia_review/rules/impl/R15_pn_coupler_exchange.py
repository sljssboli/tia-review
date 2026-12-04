"""R15 PN/PN 耦合器安全交换块检查。

适用：Siemens PN/PN Coupler 模板的 `RCVDP` / `SENDDP`（安全跨 PLC 点位交换）。
这些块在西门子库内部实现，导出 XML 里仍能看到全部管脚与常量，因此可以静态检查：

  1. 网络位置：`RCVDP` 必须在**第一个网络**（先收后算），`SENDDP` 必须在**最后一个网络**（算完再发）；
  2. LADDR：必须指向 `PLCxx~PROFIsafe_IN_OUT_<入字节>_Byte_<出字节>_Byte_<n>` 形式的硬件子模块；
  3. DP_DP_ID：按“对方ID+本机ID / 本机ID+对方ID”成对编码
     （本工程：RCVDP=2019、SENDDP=1920 → 本机 19、对方 20）；
  4. 收发字节数必须互补（12/6 <-> 6/12），且两侧 LADDR 的 PLC 前缀一致。

实测值来自 `Network.facts["part_pins"]`，规则不碰 XML。
"""

from __future__ import annotations

import re

from ..base import Rule, RuleContext
from ...ir import Finding


class R15PnCoupler(Rule):
    id = "R15"
    title = "PN/PN 耦合器安全交换块：网络位置、LADDR、DP_DP_ID 必须成对正确"
    level = "error"
    checkpoints = [21]
    basis = "Siemens PN/PN Coupler 模板（RCVDP/SENDDP）：首网络收、末网络发；LADDR 成对；DP_DP_ID 成对编码"
    author = "lead"
    status = "enabled"
    category = "硬件组态/网络"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("pn_coupler") or {}
        recv_name = cfg.get("receiver") or "RCVDP"
        send_name = cfg.get("sender") or "SENDDP"
        laddr_rx = re.compile(cfg.get("laddr_regex")
                              or r"^PLC(\d+)~PROFIsafe_IN_OUT_(\d+)_Byte_+(\d+)_Byte_+\d+$")
        digits = int(cfg.get("dp_id_digits") or 4)
        expected_pairs = {
            pair["peer_plc"]: pair for pair in ctx.project_info["pn_pairs"]
        } if ctx.project_info else {}
        observed_peers: set[int] = set()

        out: list[Finding] = []
        found = 0
        for blk in ctx.blocks:
            nets = list(getattr(blk, "networks", []) or [])
            if not nets:
                continue
            recv, send = [], []
            for net in nets:
                facts = getattr(net, "facts", {}) or {}
                for _, part in (facts.get("part_pins") or {}).items():
                    if part.get("name") == recv_name:
                        recv.append((getattr(net, "index", 0), part))
                    elif part.get("name") == send_name:
                        send.append((getattr(net, "index", 0), part))
            if not recv and not send:
                continue
            found += len(recv) + len(send)
            bname = getattr(blk, "name", "") or "?"
            idxs = [getattr(n, "index", 0) for n in nets]
            first_net, last_net = min(idxs), max(idxs)

            for n, part in recv:
                if n != first_net:
                    out.append(self.finding(
                        bname, f"{recv_name} 不在第一个网络（当前 N{n}，首网络 N{first_net}）",
                        level="error", network=n,
                        evidence="要求：先从其他 PLC 读取，再做本机安全逻辑"))
            for n, part in send:
                if n != last_net:
                    out.append(self.finding(
                        bname, f"{send_name} 不在最后一个网络（当前 N{n}，末网络 N{last_net}）",
                        level="error", network=n,
                        evidence="要求：本机安全逻辑算完，最后再发给其他 PLC"))

            if len(recv) != len(send):
                out.append(self.finding(
                    bname, f"{recv_name} {len(recv)} 个，{send_name} {len(send)} 个，收发不成对",
                    level="error"))
                continue

            for i, ((nr, pr), (ns, ps)) in enumerate(zip(recv, send)):
                err_before = sum(1 for x in out if x.level == "error")
                pins_r, pins_s = pr.get("pins") or {}, ps.get("pins") or {}
                dp_r = self._int(pins_r.get("DP_DP_ID", {}).get("source"))
                dp_s = self._int(pins_s.get("DP_DP_ID", {}).get("source"))
                laddr_r = pins_r.get("LADDR", {}).get("source") or ""
                laddr_s = pins_s.get("LADDR", {}).get("source") or ""
                m_r, m_s = laddr_rx.match(laddr_r), laddr_rx.match(laddr_s)

                if dp_r is None or dp_s is None:
                    out.append(self.finding(
                        bname, f"{recv_name}/{send_name} 的 DP_DP_ID 不是数字，无法判定",
                        level="error", network=nr,
                        evidence=f"RCVDP={dp_r}；SENDDP={dp_s}"))
                    continue
                if len(str(dp_r)) != digits or len(str(dp_s)) != digits:
                    out.append(self.finding(
                        bname, f"DP_DP_ID 位数不是 {digits} 位：{dp_r} / {dp_s}",
                        level="warn", network=nr))
                if not m_r or not m_s:
                    out.append(self.finding(
                        bname, "LADDR 不是 PLCxx~PROFIsafe_IN_OUT_<入>_Byte_<出>_Byte_<n> 形式",
                        level="error", network=nr,
                        evidence=f"RCVDP={laddr_r!r}；SENDDP={laddr_s!r}"))
                    continue

                p_r, in_r, out_r = int(m_r.group(1)), int(m_r.group(2)), int(m_r.group(3))
                p_s, in_s, out_s = int(m_s.group(1)), int(m_s.group(2)), int(m_s.group(3))
                own_r, partner_r = dp_r % 100, dp_r // 100
                own_s, partner_s = dp_s // 100, dp_s % 100
                expected = expected_pairs.get(partner_r)
                observed_peers.add(partner_r)

                if not (own_r == own_s and partner_r == partner_s and partner_r != own_r):
                    out.append(self.finding(
                        bname,
                        f"DP_DP_ID 不成对：{recv_name}={dp_r}（对方{partner_r}/本机{own_r}），"
                        f"{send_name}={dp_s}（本机{own_s}/对方{partner_s}）",
                        level="error", network=nr,
                        evidence="应为 接收=对方*100+本机，发送=本机*100+对方"))
                if p_r != partner_r or p_s != partner_r:
                    out.append(self.finding(
                        bname,
                        f"LADDR 的 PLC 前缀与 DP_DP_ID 的对方号不一致：LADDR(收)={p_r}、"
                        f"LADDR(发)={p_s}、对方号={partner_r}",
                        level="error", network=nr))
                if not (in_r == out_s and out_r == in_s):
                    out.append(self.finding(
                        bname,
                        f"收发字节数不互补：收 {in_r}/{out_r}，发 {in_s}/{out_s}",
                        level="error", network=nr,
                        evidence="接收的输入字节数应等于发送的输出字节数，反之亦然"))
                if ctx.project_info and expected is None:
                    out.append(self.finding(
                        bname, f"发现未登记的 PN/PN 对端 PLC{partner_r}",
                        level="error", network=nr, evidence="project-info.pn_pairs"))
                if expected:
                    if (dp_r, dp_s) != (
                        expected["dp_id"]["recv"], expected["dp_id"]["send"]
                    ):
                        out.append(self.finding(
                            bname,
                            f"PN/PN 对端 PLC{partner_r} 的 DP_DP_ID 与项目信息不一致",
                            level="error", network=nr,
                            evidence=f"实际 {dp_r}/{dp_s}；确认 {expected['dp_id']['recv']}/"
                                     f"{expected['dp_id']['send']}"))
                    recv_bytes = [in_r, out_r]
                    send_bytes = [in_s, out_s]
                    if recv_bytes != expected["recv_bytes"] \
                            or send_bytes != expected["send_bytes"]:
                        out.append(self.finding(
                            bname,
                            f"PN/PN 对端 PLC{partner_r} 的收发字节数与项目信息不一致",
                            level="error", network=nr,
                            evidence=f"实际收/发 {recv_bytes}/{send_bytes}；确认收/发 "
                                     f"{expected['recv_bytes']}/{expected['send_bytes']}"))
                if not any(x.level == "error" for x in out[err_before:]):
                    out.append(self.finding(
                        bname,
                        f"PN/PN 安全交换对 #{i + 1}：本机 {own_r} <-> 对方 {partner_r}；"
                        f"收 {in_r}/{out_r} 字节、发 {in_s}/{out_s} 字节",
                        level="info", network=nr,
                        evidence=f"DP_DP_ID {dp_r}/{dp_s}；LADDR {laddr_r} / {laddr_s}"))

        for peer in sorted(set(expected_pairs) - observed_peers):
            out.append(self.finding(
                "全工程", f"项目信息登记了 PN/PN 对端 PLC{peer}，但导出中未找到收发调用",
                level="error", evidence="project-info.pn_pairs"))
        if found == 0:
            out.append(self.finding(
                "全工程",
                "未发现 RCVDP/SENDDP（本工程无跨 PLC 安全交换或相关块未导出）——跳过检查",
                level="info"))
        return out

    @staticmethod
    def _int(text) -> int | None:
        if text is None:
            return None
        try:
            return int(str(text).strip())
        except ValueError:
            return None
