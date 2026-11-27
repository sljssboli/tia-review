# -*- coding: utf-8 -*-
# N02 断言：用户程序块名必须含本站标识

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.N02_block_naming import N02BlockNaming

GROUP = "05.UserProgram（用户程序）\\OPMode03+RF020"


def _blk(name, group=GROUP):
    return SimpleNamespace(name=name, group_path=group, networks=[])


def _run(blocks):
    return N02BlockNaming().check(RuleContext(standard={}, blocks=blocks))


def _err(f):
    return [x.message for x in f if x.level == "error"]


def test_metadata():
    r = N02BlockNaming()
    assert r.id == "N02" and r.checkpoints == [18, 45]


def test_ok_station_and_valve():
    blocks = [
        _blk("00.+RF020_Main"),
        _blk("01.+RF020_Diag"),
        _blk("30.+RF020_MKG牵引电机"),
        _blk("11.+RF020_VU01"),
    ]
    f = _run(blocks)
    assert not _err(f), _err(f)
    assert any("阀岛块 1 个" in x.message for x in f)


def test_wrong_station_error():
    blocks = [
        _blk("00.+RF020_Main"),
        _blk("11.+RF999_VU01"),
    ]
    assert any("不含本站标识" in m and "RF020" in m for m in _err(_run(blocks)))


def test_valve_wrong_station_error():
    blocks = [
        _blk("00.+RF030_R1_Main"),
        _blk("30.+RF020_MKG牵引电机"),
    ]
    assert any("不含本站标识" in m and "RF030_R1" in m for m in _err(_run(blocks)))


def test_no_station_warn():
    f = _run([_blk("11.+X_VU01", group="05.UserProgram\\NoMain")])
    assert any("未识别到" in x.message for x in f if x.level == "warn")


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("N02 OK")
