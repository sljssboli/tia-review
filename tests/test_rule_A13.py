# -*- coding: utf-8 -*-
# A13 断言：机器人急停/安全门输出成对且已赋值

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.A13_robot_safety_outputs import A13RobotSafetyOutputs

GROUP = "05.UserProgram（用户程序）\\OPMode03+RF020"


def _blk(name, statements=(), group=GROUP):
    return SimpleNamespace(name=name, group_path=group, networks=[
        SimpleNamespace(index=1, statements=list(statements))])


def _run(blocks, project_info=None):
    return A13RobotSafetyOutputs().check(
        RuleContext(standard={}, blocks=blocks, project_info=project_info))


def _msgs(f, level="error"):
    return [x.message for x in f if x.level == level]


def test_metadata():
    r = A13RobotSafetyOutputs()
    assert r.id == "A13" and r.checkpoints == [26] and r.category == "安全程序"


def test_ok_pair():
    blocks = [
        _blk("50.+RF020_R01"),
        _blk("SafetyZone03_Out", [
            '"RF020_R01_ESTOP_OutPut" := "SafetyZone03.generalSafety.allEStopsOk";',
            '"RF020_R01_SafetyDoor_OutPut" := "SafetyZone03.generalSafety.allPermOk";',
        ]),
    ]
    f = _run(blocks)
    assert not _msgs(f), _msgs(f)
    assert any("1 台机器人" in x.message for x in f)


def test_station_r1_normalized():
    blocks = [
        _blk("50.+RF030_R1_R01"),
        _blk("SafetyZone03_Out", [
            '"RF030_R01_ESTOP_OutPut" := "X";',
            '"RF030_R01_SafetyDoor_OutPut" := "Y";',
        ]),
    ]
    assert not _msgs(_run(blocks))


def test_project_info_maps_block_with_vendor_suffix():
    block_name = "50.+RF020_R01-YASKAWA"
    blocks = [
        _blk(block_name),
        _blk("SafetyZone03_Out", [
            '"RF020_R01_ESTOP_OutPut" := "X";',
            '"RF020_R01_SafetyDoor_OutPut" := "Y";',
        ]),
    ]
    info = {"devices": [{
        "id": "RF020_R01", "type": "robot", "block": block_name,
    }]}
    assert not _msgs(_run(blocks, info))


def test_missing_door_error():
    blocks = [
        _blk("50.+RF020_R01"),
        _blk("SafetyZone03_Out", ['"RF020_R01_ESTOP_OutPut" := "X";']),
    ]
    assert any("缺少安全输出" in m and "SafetyDoor" in m for m in _msgs(_run(blocks)))


def test_unknown_value_error():
    blocks = [
        _blk("50.+RF020_R01"),
        _blk("SafetyZone03_Out", [
            '"RF020_R01_ESTOP_OutPut" := ?;',
            '"RF020_R01_SafetyDoor_OutPut" := "Y";',
        ]),
    ]
    assert any("未赋值或值无法判定" in m for m in _msgs(_run(blocks)))


def test_orphan_output_warn():
    blocks = [
        _blk("50.+RF020_R01"),
        _blk("SafetyZone03_Out", [
            '"RF020_R01_ESTOP_OutPut" := "X";',
            '"RF020_R01_SafetyDoor_OutPut" := "Y";',
            '"RF999_R01_ESTOP_OutPut" := "Z";',
        ]),
    ]
    assert any("没有对应的机器人块" in m for m in _msgs(_run(blocks), "warn"))


def test_no_robot_warn():
    assert any("未识别到" in m for m in _msgs(_run([]), "warn"))


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("A13 OK")
