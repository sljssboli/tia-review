# -*- coding: utf-8 -*-
# A04 断言：安全区调用链

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.A04_safety_call_chain import A04SafetyCallChain

STD = {"safety_chain": {
    "zone_regex": r"SafetyZone(\d+)_(Call|In|Out)",
    "main_block": "SafetyMain_Rtg1",
    "fob_name_regex": "FOB_Rtg",
    "interface_blocks": ["CallInterfaceSafeToStnd", "CallInterfaceStndToSafe"]}}


def _blk(name, callees=()):
    calls = [SimpleNamespace(callee=c) for c in callees]
    return SimpleNamespace(name=name, group_path="02.SafeOB",
                           networks=[SimpleNamespace(index=1, calls=calls, facts={})])


def _ok_blocks():
    return [
        _blk("SafetyZone01_Call", ["SafetyZone01_In", "SafetyZone01_Out"]),
        _blk("SafetyZone01_In"), _blk("SafetyZone01_Out"),
        _blk("SafetyMain_Rtg1", ["SafetyZone01_Call"]),
        _blk("FOB_Rtg1 50ms", ["SafetyMain_Rtg1"]),
    ]


def _run(blocks):
    return A04SafetyCallChain().check(RuleContext(standard=STD, blocks=blocks))


def test_metadata_complete():
    r = A04SafetyCallChain()
    assert r.id == "A04" and r.level == "error"


def test_ok_when_chain_complete():
    f = _run(_ok_blocks())
    assert not [x for x in f if x.level == "error"], [x.message for x in f]
    assert any("_Call 链路 1/1" in x.message for x in f)


def test_error_when_in_not_called():
    blocks = _ok_blocks()
    blocks[0] = _blk("SafetyZone01_Call", ["SafetyZone01_Out"])
    msgs = [x.message for x in _run(blocks) if x.level == "error"]
    assert any("未调用本区" in m and "SafetyZone01_In" in m for m in msgs), msgs


def test_error_when_main_skips_zone():
    blocks = _ok_blocks()
    blocks[3] = _blk("SafetyMain_Rtg1", [])
    msgs = [x.message for x in _run(blocks) if x.level == "error"]
    assert any("SafetyZone01_Call" in m and "不会执行" in m for m in msgs), msgs


def test_error_when_cross_zone_call():
    blocks = _ok_blocks()
    blocks[1] = _blk("SafetyZone01_In", ["SafetyZone02_In"])
    blocks[0] = _blk("SafetyZone01_Call", ["SafetyZone01_In", "SafetyZone01_Out",
                                            "SafetyZone02_In"])
    msgs = [x.message for x in _run(blocks) if x.level == "error"]
    assert any("其他安全区" in m for m in msgs), msgs


def test_warn_when_fob_missing_but_not_error():
    blocks = [b for b in _ok_blocks() if not b.name.startswith("FOB_Rtg")]
    f = _run(blocks)
    assert not [x for x in f if x.level == "error"], [x.message for x in f]
    assert any(x.level == "warn" and "FOB" in x.message for x in f)


def test_warn_when_main_missing():
    blocks = [b for b in _ok_blocks() if b.name != "SafetyMain_Rtg1"]
    f = _run(blocks)
    assert any(x.level == "warn" and "未找到主安全块" in x.message for x in f)


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("A04: %d 条断言全部通过" % len(fns))
