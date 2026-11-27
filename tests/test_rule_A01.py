# -*- coding: utf-8 -*-
# A01 断言：安全区编号连续性与数量

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.A01_safety_zone_numbering import A01SafetyZoneNumbering

STD = {"safety_zones": {
    "zone_regex": r"SafetyZone(\d+)_(Call|In|Out)",
    "zone_start": 1,
    "zone_template_max": 20,
    "zone_hard_max": 24}}


def _blk(name):
    return SimpleNamespace(name=name, group_path="02.SafeOB", networks=[])


def _zones(*nums):
    return [_blk(f"SafetyZone{n:02d}_{s}") for n in nums for s in ("Call", "In", "Out")]


def _run(blocks):
    return A01SafetyZoneNumbering().check(RuleContext(standard=STD, blocks=blocks))


def test_metadata_complete():
    r = A01SafetyZoneNumbering()
    assert r.id == "A01" and r.basis and r.author
    assert "lad" in r.requires


def test_ok_when_contiguous_from_01():
    f = _run(_zones(1, 2, 3))
    assert not [x for x in f if x.level in ("error", "warn")], [x.message for x in f]
    assert any("识别安全区 3 个" in x.message for x in f)


def test_warn_when_gap():
    msgs = [x.message for x in _run(_zones(1, 3)) if x.level == "warn"]
    assert any("缺少：02" in m for m in msgs), msgs


def test_error_when_not_start_at_01():
    msgs = [x.message for x in _run(_zones(2, 3)) if x.level == "error"]
    assert any("未从 01 开始" in m for m in msgs), msgs


def test_warn_when_over_template_limit():
    f = _run(_zones(*range(1, 22)))
    assert any("超过教材上限 20" in x.message for x in f if x.level == "warn")


def test_error_when_over_hard_limit():
    f = _run(_zones(*range(1, 26)))
    assert any("超过模板上限 24" in x.message for x in f if x.level == "error")


def test_warn_when_no_zone_not_silent():
    f = _run([])
    assert any(x.level == "warn" and "未识别到任何安全区" in x.message for x in f)


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("A01: %d 条断言全部通过" % len(fns))
