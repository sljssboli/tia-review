# -*- coding: utf-8 -*-
# R15 断言：PN/PN 耦合器安全交换块

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.R15_pn_coupler_exchange import R15PnCoupler


def _part(name, dp, laddr):
    return {"name": name, "instance": name + "_DB", "pins": {
        "DP_DP_ID": {"source": str(dp), "is_const": True, "direction": "in"},
        "LADDR": {"source": laddr, "is_const": True, "direction": "in"},
    }}


def _net(index, name=None, dp=None, laddr=None):
    facts = {}
    if name:
        facts["part_pins"] = {f"{name}#1": _part(name, dp, laddr)}
    return SimpleNamespace(index=index, facts=facts, statements=[], calls=[])


def _run(nets, project_info=None):
    blk = SimpleNamespace(name="SafetyMain_Rtg1", group_path="02.SafeOB", networks=nets)
    return R15PnCoupler().check(
        RuleContext(standard={}, blocks=[blk], project_info=project_info))


RCV = ("RCVDP", 2019, "PLC20~PROFIsafe_IN_OUT_12_Byte___6_Byte_1")
SEND = ("SENDDP", 1920, "PLC20~PROFIsafe_IN_OUT_6_Byte___12_Byte_1")


def test_metadata():
    r = R15PnCoupler()
    assert r.id == "R15" and r.category == "硬件组态/网络" and r.status == "enabled"


def test_ok_pair():
    f = _run([_net(1, *RCV), _net(2, *SEND)])
    assert not [x for x in f if x.level == "error"], [x.message for x in f]
    assert any(x.level == "info" and "本机 19" in x.message and "对方 20" in x.message for x in f)


def test_recv_must_be_first():
    f = _run([_net(1, *SEND), _net(2, *RCV)])
    msgs = [x.message for x in f if x.level == "error"]
    assert any("不在第一个网络" in m for m in msgs), msgs


def test_send_must_be_last():
    f = _run([_net(1, *RCV), _net(2, *SEND), _net(3)])
    msgs = [x.message for x in f if x.level == "error"]
    assert any("不在最后一个网络" in m for m in msgs), msgs


def test_dp_id_must_pair():
    f = _run([_net(1, *RCV), _net(2, "SENDDP", 1921, SEND[2])])
    msgs = [x.message for x in f if x.level == "error"]
    assert any("DP_DP_ID 不成对" in m for m in msgs), msgs


def test_laddr_partner_must_match():
    f = _run([_net(1, *RCV), _net(2, "SENDDP", 1920, "PLC21~PROFIsafe_IN_OUT_6_Byte___12_Byte_1")])
    msgs = [x.message for x in f if x.level == "error"]
    assert any("PLC 前缀" in m for m in msgs), msgs


def test_no_part_is_info():
    f = _run([_net(1), _net(2)])
    assert not [x for x in f if x.level == "error"]
    assert any("未发现 RCVDP/SENDDP" in x.message for x in f)


def test_project_info_checks_peer_ids_and_byte_counts():
    info = {"pn_pairs": [{
        "peer_plc": 20,
        "dp_id": {"recv": 2019, "send": 1920},
        "recv_bytes": [12, 6],
        "send_bytes": [6, 12],
    }]}
    f = _run([_net(1, *RCV), _net(2, *SEND)], info)
    assert not [x for x in f if x.level == "error"], [x.message for x in f]
    bad = dict(info)
    bad["pn_pairs"] = [{**info["pn_pairs"][0], "recv_bytes": [10, 6]}]
    findings = _run([_net(1, *RCV), _net(2, *SEND)], bad)
    assert any("收发字节数与项目信息不一致" in x.message for x in findings), \
        [x.message for x in findings]


def test_project_info_missing_peer_is_error():
    findings = _run([_net(1), _net(2)], {"pn_pairs": [{
        "peer_plc": 20, "dp_id": {"recv": 2019, "send": 1920},
        "recv_bytes": [12, 6], "send_bytes": [6, 12],
    }]})
    assert any(x.level == "error" and "未找到收发调用" in x.message for x in findings), \
        [x.message for x in findings]


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("R15 OK")
