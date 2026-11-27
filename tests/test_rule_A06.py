# -*- coding: utf-8 -*-
# A06 断言：安全设备系统块常量取值

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.A06_safety_pin_values import A06SafetyPinValues

STD = {"safety_pins": {"value_rules": {
    "ESTOP1": {"ACK_NEC": {"expect": "true"}},
    "SFDOOR": {"ACK_NEC": {"expect": "true"}, "OPEN_NEC": {"expect": "false"}},
    "MUT_P": {"ENABLE": {"expect": "true"}, "STOP": {"expect": "false"},
              "DISCTIM1": {"expect": "500ms"}, "DISCTIM2": {"expect": "500ms"}}}}}


def _block(name, pin_values):
    pins = {p: {"source": v, "is_const": False} for p, v in pin_values.items()}
    facts = {"part_pins": {f"{name}#1": {"name": name, "instance": "#I1", "pins": pins}}}
    net = SimpleNamespace(index=1, facts=facts, calls=[], statements=[], unsupported_parts={})
    return SimpleNamespace(name="SafetyZone01_In", group_path="02.SafeOB", networks=[net])


def _run(blocks):
    return A06SafetyPinValues().check(RuleContext(standard=STD, blocks=blocks))


def _warn(f):
    return [x for x in f if x.level == "warn"]


def test_metadata_complete():
    r = A06SafetyPinValues()
    assert r.id == "A06" and r.level == "warn"


def test_ok_when_values_follow_standard():
    blocks = [
        _block("ESTOP1", {"ACK_NEC": '"SafetyMainGlobal.true"'}),
        _block("SFDOOR", {"ACK_NEC": "TRUE", "OPEN_NEC": '"SafetyMainGlobal.false"'}),
        _block("MUT_P", {"ENABLE": "TRUE", "STOP": "FALSE",
                         "DISCTIM1": "T#500MS", "DISCTIM2": "T#500ms"}),
    ]
    f = _run(blocks)
    assert not _warn(f), [x.message for x in _warn(f)]
    assert any("符合 7 个" in x.message for x in f)


def test_warn_when_ack_nec_false():
    msgs = [x.message for x in _warn(_run([_block("ESTOP1", {"ACK_NEC": "FALSE"})]))]
    assert any("ACK_NEC" in m and "应为 1" in m for m in msgs), msgs


def test_warn_when_disctim_not_500ms():
    msgs = [x.message for x in _warn(_run([_block("MUT_P", {"DISCTIM1": "T#300MS"})]))]
    assert any("DISCTIM1" in m for m in msgs), msgs


def test_warn_when_variable_cannot_judge():
    msgs = [x.message for x in _warn(_run([_block("MUT_P", {"ENABLE": '"SomeVar"'})]))]
    assert any("无法判定" in m for m in msgs), msgs


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("A06: %d 条断言全部通过" % len(fns))
