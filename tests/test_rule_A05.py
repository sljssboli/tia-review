# -*- coding: utf-8 -*-
# A05 断言：安全设备系统块必填管脚

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.A05_safety_pin_completeness import A05SafetyPinCompleteness

REQ = {
    "ESTOP1": ["E_STOP", "ACK_NEC", "ACK", "TIME_DEL"],
    "SFDOOR": ["IN1", "IN2", "QBAD_IN1", "QBAD_IN2", "OPEN_NEC", "ACK_NEC", "ACK"],
    "MUT_P": ["FREE", "ENABLE", "QBAD_MUT", "ACK", "DISCTIM1", "DISCTIM2", "STOP"],
}
STD = {"safety_pins": {"system_blocks": {k: {"required": v} for k, v in REQ.items()}}}


def _block(parts):
    """parts: [(name, inst, [pin...])] → 一个块（每项一个网络）。"""
    nets = []
    for i, (name, inst, pins) in enumerate(parts, 1):
        facts = {"part_pins": {f"{name}#{i}": {
            "name": name, "instance": inst,
            "pins": {p: {"source": "TRUE", "is_const": False} for p in pins}}}}
        nets.append(SimpleNamespace(index=i, facts=facts, calls=[], statements=[],
                                    unsupported_parts={}))
    return SimpleNamespace(name="SafetyZone01_In", group_path="02.SafeOB", networks=nets)


def _run(blocks):
    return A05SafetyPinCompleteness().check(RuleContext(standard=STD, blocks=blocks))


def test_metadata_complete():
    r = A05SafetyPinCompleteness()
    assert r.id == "A05" and r.level == "error"


def test_ok_when_all_required_pins_wired():
    blk = _block([("ESTOP1", "#E1", REQ["ESTOP1"]),
                  ("SFDOOR", "#D1", REQ["SFDOOR"]),
                  ("MUT_P", "#L1", REQ["MUT_P"])])
    f = _run([blk])
    assert not [x for x in f if x.level == "error"], [x.message for x in f]
    assert any("3 个实例" in x.message for x in f)


def test_error_when_estop_ack_missing():
    blk = _block([("ESTOP1", "#E1", ["E_STOP", "ACK_NEC", "TIME_DEL"])])
    msgs = [x.message for x in _run([blk]) if x.level == "error"]
    assert any("ACK" in m for m in msgs) and any("E1" in m for m in msgs), msgs


def test_error_when_mut_p_stop_missing():
    blk = _block([("MUT_P", "#L1", ["FREE", "ENABLE", "QBAD_MUT", "ACK", "DISCTIM1", "DISCTIM2"])])
    assert [x for x in _run([blk]) if x.level == "error"]


def test_warn_when_no_system_block_not_silent():
    f = _run([_block([])])
    assert any(x.level == "warn" and "未识别到任何" in x.message for x in f)


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("A05: %d 条断言全部通过" % len(fns))
