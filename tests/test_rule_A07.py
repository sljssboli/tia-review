# -*- coding: utf-8 -*-
# A07 断言：安全接口转换块被调用

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.A07_safety_interface_calls import A07SafetyInterfaceCalls

STD = {"safety_chain": {"interface_blocks": ["CallInterfaceSafeToStnd",
                                             "CallInterfaceStndToSafe"]}}


def _blk(name, callees=()):
    calls = [SimpleNamespace(callee=c) for c in callees]
    return SimpleNamespace(name=name, group_path="02.SafeOB",
                           networks=[SimpleNamespace(index=1, calls=calls, facts={})])


def _framework():
    return [_blk("CallInterfaceSafeToStnd"), _blk("CallInterfaceStndToSafe")]


def _run(blocks):
    return A07SafetyInterfaceCalls().check(RuleContext(standard=STD, blocks=blocks))


def test_metadata_complete():
    r = A07SafetyInterfaceCalls()
    assert r.id == "A07" and r.level == "warn"


def test_ok_when_both_called():
    blocks = _framework() + [_blk("SafetyMain_Rtg1",
                                  ["CallInterfaceSafeToStnd", "CallInterfaceStndToSafe"])]
    f = _run(blocks)
    assert not [x for x in f if x.level == "warn"], [x.message for x in f]
    assert any("2/2 通过" in x.message for x in f)


def test_warn_when_stndtosafe_not_called():
    blocks = _framework() + [_blk("SafetyMain_Rtg1", ["CallInterfaceSafeToStnd"])]
    msgs = [x.message for x in _run(blocks) if x.level == "warn"]
    assert any("CallInterfaceStndToSafe" in m and "未被" in m for m in msgs), msgs


def test_warn_when_interface_block_missing():
    msgs = [x.message for x in _run([_blk("CallInterfaceSafeToStnd")]) if x.level == "warn"]
    assert any("不存在" in m for m in msgs), msgs


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("A07: %d 条断言全部通过" % len(fns))
