# -*- coding: utf-8 -*-
# R12 断言：Tool_NO 位定义

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.R12_tool_no import R12ToolNo

STD = {"robot_pins": {"pins": {"Tool_NO": {"bits": {0: '切换盘', 1: '枪1', 2: '枪2', 3: '枪3', 4: '枪4', 5: '抓手1', 6: '抓手2', 7: '抓手3', 8: '抓手4'}}}}}


def _blk(values):
    net = SimpleNamespace(index=1, facts={"pinc": {"Tool_NO": values}},
                          statements=[], calls=[], unsupported_parts={})
    return SimpleNamespace(name="50.+RF020_R01", language="LAD", networks=[net])


def _run(values):
    return R12ToolNo().check(RuleContext(standard=STD, blocks=[_blk(values)]))


def _lv(f, lv):
    return [x for x in f if x.level == lv]


def test_metadata_complete():
    r = R12ToolNo()
    assert r.id == "R12"
    assert "lad" in r.requires and r.basis


def test_ok_when_bits_defined():
    f = _run(["2#1"])
    assert not _lv(f, "warn")
    assert _lv(f, "info")


def test_warn_when_high_bit_set():
    f = _run(["2#10000000000"])
    assert _lv(f, "warn")


def test_warn_when_pin_absent():
    net = SimpleNamespace(index=1, facts={}, statements=[], calls=[], unsupported_parts={})
    blk = SimpleNamespace(name="X", language="LAD", networks=[net])
    f = R12ToolNo().check(RuleContext(standard=STD, blocks=[blk]))
    assert any("空转" in x.message for x in _lv(f, "warn"))


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("R12: %d 条断言全部通过" % len(fns))
