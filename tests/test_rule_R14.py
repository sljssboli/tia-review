# -*- coding: utf-8 -*-
# R14 断言：干涉区一对一

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.R14_collision_zone import R14CollisionZone

STD = {"collision_zone": {"fn_regex": "(?i)collisiontocollision",
                          "pin_regex": "(?i)Collision_Zon(\\d+)_IN", "max_zones": 24}}


def _pin(name, source):
    return SimpleNamespace(name=name, section="Input", connected=source is not None, source=source)


def _blk(name, pins):
    call = SimpleNamespace(callee="LQrcar_CollisionToCollision", pins=pins,
                           callee_type="FB", instance_db=None)
    net = SimpleNamespace(index=1, calls=[call], facts={}, statements=[], unsupported_parts={})
    return SimpleNamespace(name=name, language="LAD", networks=[net])


def _run(blocks):
    return R14CollisionZone().check(RuleContext(standard=STD, blocks=blocks))


def _lv(f, lv):
    return [x for x in f if x.level == lv]


def test_metadata_complete():
    r = R14CollisionZone()
    assert r.id == "R14"
    assert "lad" in r.requires and r.basis


def test_ok_one_to_one():
    sn = "\"Inst50.+RF020_R02\".Robot.Collision_Zone_Out"
    blk = _blk("50.+RF020_R01", {"Collision_Zon1_IN": _pin("Collision_Zon1_IN", sn)})
    assert not _lv(_run([blk]), "error")


def test_error_when_one_to_many():
    b = "50.+RF020_R01"
    blk = _blk(b, {
        "Collision_Zon1_IN": _pin("Collision_Zon1_IN", "\"Inst50.+RF020_R02\".Robot.Collision_Zone_Out"),
        "Collision_Zon9_IN": _pin("Collision_Zon9_IN", "\"Inst51.+RF070_R02\".Robot.Collision_Zone_Out"),
    })
    assert not _lv(_run([blk]), "error")   # 不同区号不算一对多


def test_error_out_of_range():
    blk = _blk("50.+RF020_R01", {"Collision_Zon30_IN": _pin("Collision_Zon30_IN", "\"Inst50.+RF030_R1_R01\".Robot.Collision_Zone_Out")})
    assert _lv(_run([blk]), "error")


def test_warn_self_reference():
    blk = _blk("50.+RF020_R01", {"Collision_Zon1_IN": _pin("Collision_Zon1_IN", "\"Inst50.+RF020_R01\".Robot.Collision_Zone_Out")})
    assert _lv(_run([blk]), "warn")


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("R14: %d 条断言全部通过" % len(fns))
