# -*- coding: utf-8 -*-
# R05 断言：正例不报 + 反例必报（AGENTS.md §12.1）

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.parse.dbview import DbInfo, DbMember
from tia_review.rules.base import RuleContext
from tia_review.rules.impl.R05_vehicle_db_retention import R05VehicleDbRetention

STD = {"vehicle_retention": {
    "match": {"name_regex": "(?i)(style|cartype)", "tags": ["SW.Blocks.GlobalDB", "SW.Blocks.InstanceDB"]},
    "warn_retain_ratio_below": 0.1, "warn_min_members": 10}}


def _db(name, kept=0, unkept=0, tag="SW.Blocks.GlobalDB"):
    ms = [DbMember("Static", "S%d" % i, "Int", "Retain") for i in range(kept)]
    ms += [DbMember("Static", "N%d" % i, "Int", "(none)") for i in range(unkept)]
    return DbInfo(name=name, number="1", tag=tag, instance_of_type="", path="", members=ms)


def _run(dbs):
    return R05VehicleDbRetention().check(RuleContext(standard=STD, dbs=dbs))


def _lv(f, lv):
    return [x for x in f if x.level == lv]


def test_metadata_complete():
    r = R05VehicleDbRetention()
    assert r.id == "R05"
    assert r.checkpoints == [65]
    assert r.basis and r.author
    assert "db" in r.requires


def test_ok_when_partially_retained():
    # 正例：数据成员保持、HMI 结构不保持（5/11）-> 不报错
    f = _run([_db("LineStyleConveyConfig", kept=5, unkept=6)])
    assert not _lv(f, "error"), [x.message for x in _lv(f, "error")]
    assert _lv(f, "info")


def test_error_when_nothing_retained():
    # 反例：整个块没勾 -> error
    f = _run([_db("LineStyleConveyConfig", kept=0, unkept=11)])
    assert _lv(f, "error")


def test_warn_when_ratio_too_low():
    # 边界：成员多但保持太少（5/51）-> warn 而非 error
    f = _run([_db("Inst44.Style_Local_Plan_QUEUE_DB", kept=5, unkept=46)])
    assert not _lv(f, "error")
    assert _lv(f, "warn")


def test_non_vehicle_db_ignored():
    # 边界：名字不含车型关键字 -> 不参与
    f = _run([_db("SomeOtherDB", kept=0, unkept=3)])
    assert not _lv(f, "error") and not _lv(f, "warn")


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("R05: %d 条断言全部通过" % len(fns))
