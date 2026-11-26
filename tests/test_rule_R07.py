# -*- coding: utf-8 -*-
# R07 断言：完工信号 = 由 MemoryDisplay 产生；检查 MD 覆盖

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.parse.dbview import DbInfo
from tia_review.rules.base import RuleContext
from tia_review.rules.impl.R07_memory_display import R07MemoryDisplay

STD = {"memory_display": {"fc_name_regex": "(?i)memorydisplay"}}


def _net(idx, call=None):
    calls = [SimpleNamespace(callee=call)] if call else []
    return SimpleNamespace(index=idx, calls=calls, facts={}, unsupported_parts={})


def _maindb(name):
    return DbInfo(name=name, number="1", tag="SW.Blocks.GlobalDB",
                  instance_of_type="", path="", members=[])


def _run(blocks, dbs=()):
    return R07MemoryDisplay().check(RuleContext(standard=STD, blocks=list(blocks), dbs=list(dbs)))


def _lv(f, lv):
    return [x for x in f if x.level == lv]


def test_metadata_complete():
    r = R07MemoryDisplay()
    assert r.id == "R07"
    assert "lad" in r.requires and r.basis


def test_error_when_no_memorydisplay_at_all():
    blk = SimpleNamespace(name="B", group_path="", networks=[_net(1)])
    assert _lv(_run([blk], [_maindb("00.+RF010MainDB")]), "error")


def test_ok_when_station_covered():
    blk = SimpleNamespace(name="00.+RF010_Finish", group_path="OPMode01+RF010",
                          networks=[_net(1, "LQrcar_MemoryDisplay")])
    f = _run([blk], [_maindb("00.+RF010MainDB")])
    assert not _lv(f, "error") and not _lv(f, "warn")


def test_warn_when_station_missing():
    blk = SimpleNamespace(name="00.+RF010_Finish", group_path="OPMode01+RF010",
                          networks=[_net(1, "LQrcar_MemoryDisplay")])
    f = _run([blk], [_maindb("00.+RF010MainDB"), _maindb("00.+RF020MainDB")])
    assert not _lv(f, "error")
    assert any("RF020" in (x.block or "") for x in _lv(f, "warn"))


def test_info_reports_coverage():
    blk = SimpleNamespace(name="A", group_path="", networks=[_net(1, "LQrcar_MemoryDisplay")])
    f = _run([blk], [])
    assert any("MemoryDisplay 调用 1 处" in x.message for x in f)


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("R07: %d 条断言全部通过" % len(fns))
