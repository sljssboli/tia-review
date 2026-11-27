# -*- coding: utf-8 -*-
# A08 断言：安全区输出块必须有安全 24V 输出

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.A08_safety_zone_outputs import A08SafetyZoneOutputs

STD = {"safety_out": {
    "zone_regex": r"SafetyZone(\d+)_(Call|In|Out)",
    "out_suffix": "Out",
    "signal_regex": "(?i)sa(?:fety|ftey)_power"}}


def _blk(name, statements):
    nets = []
    for i, st in enumerate(statements, 1):
        nets.append(SimpleNamespace(index=i, statements=[st], calls=[], facts={},
                                    unsupported_parts={}))
    return SimpleNamespace(name=name, group_path="02.SafeOB", networks=nets)


def _run(blocks):
    return A08SafetyZoneOutputs().check(RuleContext(standard=STD, blocks=blocks))


def test_metadata_complete():
    r = A08SafetyZoneOutputs()
    assert r.id == "A08" and r.level == "error"


def test_ok_with_safety_power_output():
    blocks = [_blk("SafetyZone01_Out", ['"RF010_FL_Safety_Power" := "S.powerOn01";'])]
    f = _run(blocks)
    assert not [x for x in f if x.level == "error"], [x.message for x in f]
    assert any("安全 24V 输出 1 个" in x.message for x in f)


def test_ok_with_typo_variant_saftey():
    blocks = [_blk("SafetyZone02_Out", ['"RF010_OP_Saftey_Power" := "S.allPermOk";'])]
    assert not [x for x in _run(blocks) if x.level == "error"]


def test_error_when_out_has_no_safety_power():
    blocks = [_blk("SafetyZone03_Out", ['"RF020_R01_ESTOP_OutPut" := TRUE;'])]
    msgs = [x.message for x in _run(blocks) if x.level == "error"]
    assert any("未见安全 24V 输出" in m for m in msgs), msgs


def test_warn_when_no_out_block_not_silent():
    f = _run([_blk("SafetyZone01_In", [])])
    assert any(x.level == "warn" and "未识别到任何安全区输出块" in x.message for x in f)


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("A08: %d 条断言全部通过" % len(fns))
