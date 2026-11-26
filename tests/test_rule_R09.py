# -*- coding: utf-8 -*-
# R09 断言：安全电输出必须串安全信号、不得延时

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.R09_safety_power_cut import R09SafetyPowerCut

STD = {"safety_power": {"target_regex": "_Safety_Power",
                        "safety_signal_regex": "(?i)(powerOn\\d+|_Safety_)",
                        "delay_regex": "(?i)(TON|#T\\d)",
                        "allow_constant_true": False}}


def _blk(statements, name="SafetyZone01_Out"):
    net = SimpleNamespace(index=1, statements=statements, facts={},
                          calls=[], unsupported_parts={})
    return SimpleNamespace(name=name, language="F_LAD", networks=[net])


def _run(stmts):
    return R09SafetyPowerCut().check(RuleContext(standard=STD, blocks=[_blk(stmts)]))


def _err(f):
    return [x for x in f if x.level == "error"]


def test_metadata_complete():
    r = R09SafetyPowerCut()
    assert r.id == "R09"
    assert "lad" in r.requires and r.basis


def test_ok_when_safety_signal_present():
    st = '"RF010_FL_Safety_Power" := "SafetyZone01.generalSafety.powerOn01";'
    assert not _err(_run([st]))


def test_error_when_constant_true():
    assert _err(_run(['"RF010_FLAM1_Safety_Power" := TRUE;']))


def test_error_when_no_safety_signal():
    assert _err(_run(['"X1_Safety_Power" := "SomeOther.Condition";']))


def test_error_when_delay_present():
    st = '"X2_Safety_Power" := "SafetyZone01.generalSafety.powerOn01" AND #T1.Q;'
    assert _err(_run([st]))


def test_non_target_ignored():
    assert not _err(_run(['"SomeSignal" := TRUE;']))


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("R09: %d 条断言全部通过" % len(fns))
