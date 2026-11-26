# -*- coding: utf-8 -*-
# R11 断言：RobotTechnology 位定义

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.R11_robot_technology import R11RobotTechnology

STD = {"robot_pins": {"pins": {"RobotTechnology": {"bits": {0: '点焊', 1: '视觉检测', 2: '视觉引导检测', 3: '螺柱焊', 4: '一体式水气排', 5: '气压检测'}}}}}


def _blk(values):
    net = SimpleNamespace(index=1, facts={"pinc": {"RobotTechnology": values}},
                          statements=[], calls=[], unsupported_parts={})
    return SimpleNamespace(name="50.+RF020_R01", language="LAD", networks=[net])


def _run(values):
    return R11RobotTechnology().check(RuleContext(standard=STD, blocks=[_blk(values)]))


def _lv(f, lv):
    return [x for x in f if x.level == lv]


def test_metadata_complete():
    r = R11RobotTechnology()
    assert r.id == "R11"
    assert "lad" in r.requires and r.basis


def test_ok_when_bits_defined():
    f = _run(["2#1"])
    assert not _lv(f, "warn")
    assert _lv(f, "info")


def test_warn_when_high_bit_set():
    f = _run(["2#1000000"])
    assert _lv(f, "warn")


def test_warn_when_pin_absent():
    net = SimpleNamespace(index=1, facts={}, statements=[], calls=[], unsupported_parts={})
    blk = SimpleNamespace(name="X", language="LAD", networks=[net])
    f = R11RobotTechnology().check(RuleContext(standard=STD, blocks=[blk]))
    assert any("空转" in x.message for x in _lv(f, "warn"))


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("R11: %d 条断言全部通过" % len(fns))
