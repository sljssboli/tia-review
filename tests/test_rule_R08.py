# -*- coding: utf-8 -*-
# R08 断言：安全程序结构

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.R08_safety_program import R08SafetyProgram

STD = {"safety_program": {
    "zone_regex": "SafetyZone(\\d+)_(In|Out|Call)",
    "zone_suffixes": ["In", "Out", "Call"],
    "system_blocks": ["ESTOP1", "MUT_P", "SFDOOR"],
    "safety_block_regex": "(?i)(safety|^F_)",
    "require_per_zone": ["ESTOP1"]}}


def _blk(name, lang="F_LAD", parts=None):
    nets = [SimpleNamespace(index=1, unsupported_parts=dict(parts or {}), calls=[], facts={})]
    return SimpleNamespace(name=name, language=lang, networks=nets)


def _run(blocks):
    return R08SafetyProgram().check(RuleContext(standard=STD, blocks=blocks))


def _err(f):
    return [x for x in f if x.level == "error"]


def test_metadata_complete():
    r = R08SafetyProgram()
    assert r.id == "R08"
    assert "lad" in r.requires and r.basis


def test_ok_when_three_pieces_and_estop():
    blocks = [_blk("SafetyZone01_In", parts={"ESTOP1": 2}),
              _blk("SafetyZone01_Out"), _blk("SafetyZone01_Call")]
    assert not _err(_run(blocks))


def test_error_when_piece_missing():
    blocks = [_blk("SafetyZone01_In", parts={"ESTOP1": 1}), _blk("SafetyZone01_Out")]
    msgs = [x.message for x in _err(_run(blocks))]
    assert any("SafetyZone01_Call" in m for m in msgs)


def test_error_when_estop_missing_in_zone():
    blocks = [_blk("SafetyZone01_In", parts={"MUT_P": 1}),
              _blk("SafetyZone01_Out"), _blk("SafetyZone01_Call")]
    assert _err(_run(blocks))


def test_error_when_system_block_in_normal_program():
    blocks = [_blk("SomeNormalFB", lang="LAD", parts={"ESTOP1": 1})]
    assert _err(_run(blocks))


def test_info_reports_zone_count():
    blocks = [_blk("SafetyZone01_In", parts={"ESTOP1": 1}),
              _blk("SafetyZone01_Out"), _blk("SafetyZone01_Call")]
    f = _run(blocks)
    assert any("识别安全区 1 个" in x.message for x in f)


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("R08: %d 条断言全部通过" % len(fns))
