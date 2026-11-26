# -*- coding: utf-8 -*-
# R01 断言：正例不报 + 反例必报（AGENTS.md §12.1 准入条件）
# 样本在内存构造，不依赖真实导出（避免 50MB 工程入库）

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.parse.dbview import DbInfo, DbMember
from tia_review.rules.base import RuleContext

from tia_review.rules.impl.R01_maindb_finish_retain import R01MainDbFinishRetain

STD = {
    "maindb": {
        "match": {"name_contains": "MainDB"},
        "require_retain": ["Station"],
        "also_check_if_present": ["Robot"],
        "on_missing": "skip",
    }
}


def _db(name, members=None):
    return DbInfo(name=name, number="1", tag="SW.Blocks.GlobalDB",
                  instance_of_type="", path="", members=members or [])


def _run(dbs):
    return R01MainDbFinishRetain().check(RuleContext(standard=STD, dbs=dbs))


def _lv(findings, level):
    return [f for f in findings if f.level == level]


def test_metadata_complete():
    r = R01MainDbFinishRetain()
    assert r.id == "R01"
    assert r.title and r.basis and r.author
    assert r.checkpoints == [65]
    assert "db" in r.requires


def test_ok_when_station_retained():
    # 正例：Station=Retain，其它成员不保持也不算问题
    db = _db("00.+RF010MainDB", [
        DbMember("Static", "Station", "Struct", "Retain"),
        DbMember("Static", "equipment", "Struct", "(none)"),
    ])
    f = _run([db])
    assert not _lv(f, "error"), [x.message for x in _lv(f, "error")]
    assert not _lv(f, "warn"), [x.message for x in _lv(f, "warn")]


def test_error_when_station_not_retained():
    # 反例：Station 未勾选 -> 必须报 error
    db = _db("00.+RF010MainDB", [DbMember("Static", "Station", "Struct", "(none)")])
    assert _lv(_run([db]), "error")


def test_missing_station_is_info_only():
    # 边界：成员不存在 -> 只记 info，不算违规（选项 A）
    db = _db("00.+RF020MainDB", [DbMember("Static", "equipment", "Struct", "(none)")])
    f = _run([db])
    assert not _lv(f, "error") and not _lv(f, "warn")
    assert any("无法判定" in x.message for x in _lv(f, "info"))


def test_absent_robot_is_silent():
    # 边界：Robot 不存在 -> 一条提示都不产生（防噪音）
    db = _db("00.+RF010MainDB", [DbMember("Static", "Station", "Struct", "Retain")])
    assert not [x for x in _run([db]) if "Robot" in x.message]


def test_present_robot_not_retained_warns():
    # 反例：Robot 存在但没勾 -> warn
    db = _db("00.+RF010MainDB", [
        DbMember("Static", "Station", "Struct", "Retain"),
        DbMember("Static", "Robot", "Struct", "SetInIDB"),
    ])
    assert _lv(_run([db]), "warn")


def test_non_maindb_ignored():
    # 边界：不是 MainDB 的块不参与
    db = _db("00.+RF010_Graph01", [DbMember("Static", "Station", "Struct", "(none)")])
    assert _run([db]) == []


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("R01: %d 条断言全部通过" % len(fns))
