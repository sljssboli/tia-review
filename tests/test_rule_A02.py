# -*- coding: utf-8 -*-
# A02 断言：安全区块编号与区号对应

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.A02_safety_block_numbers import A02SafetyBlockNumbers

STD = {"safety_numbers": {
    "zone_regex": r"SafetyZone(\d+)_(Call|In|Out)",
    "block_number_base": 10000,
    "block_number_step": 1000,
    "suffix_offsets": {"Call": 0, "In": 1, "Out": 2}}}


def _blk(name, number):
    return SimpleNamespace(name=name, number=number, group_path="02.SafeOB", networks=[])


def _zone(n, call=None, ino=None, out=None):
    base = 10000 + n * 1000
    return [_blk(f"SafetyZone{n:02d}_Call", base + (call if call is not None else 0)),
            _blk(f"SafetyZone{n:02d}_In", base + (ino if ino is not None else 1)),
            _blk(f"SafetyZone{n:02d}_Out", base + (out if out is not None else 2))]


def _run(blocks):
    return A02SafetyBlockNumbers().check(RuleContext(standard=STD, blocks=blocks))


def test_metadata_complete():
    r = A02SafetyBlockNumbers()
    assert r.id == "A02" and r.checkpoints == [27]


def test_ok_when_numbers_match():
    f = _run(_zone(1) + _zone(2))
    assert not [x for x in f if x.level == "error"], [x.message for x in f]
    assert any("核对安全区块编号 6 个" in x.message for x in f)


def test_error_when_in_number_off_by_one():
    blocks = _zone(1)
    blocks[1].number = 11002          # _In 应为 11001
    msgs = [x.message for x in _run(blocks) if x.level == "error"]
    assert any("应为 11001" in m for m in msgs), msgs


def test_info_reports_checked_count():
    f = _run(_zone(3))
    assert any("核对安全区块编号 3 个" in x.message for x in f)


def test_warn_when_no_zone():
    assert any(x.level == "warn" for x in _run([]))


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("A02: %d 条断言全部通过" % len(fns))
