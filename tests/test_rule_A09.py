# -*- coding: utf-8 -*-
# A09 断言：模板预留安全设备开关

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.A09_reserved_devices import A09ReservedDevices

STD = {"reserved_devices": {"devices": [
    {"key": "all_slide_door_ok", "name": "滑门安全信号（AllSlideDoorOk）",
     "enabled": False, "detect_regex": "(?i)allSlideDoorOk\"?\\s*:=", "where": "generalSafety"},
    {"key": "robot_estop", "name": "机器人急停输出",
     "enabled": False, "detect_regex": "(ESTOP|SafetyDoor)_OutPut\\s*:=", "where": "Out"},
]}}


def _blk(name, statements):
    return SimpleNamespace(name=name, group_path="02.SafeOB", networks=[
        SimpleNamespace(index=1, statements=statements, facts={})])


def _run(blocks, devices):
    std = {"reserved_devices": {"devices": devices}}
    return A09ReservedDevices().check(RuleContext(standard=std, blocks=blocks))


def test_metadata():
    r = A09ReservedDevices()
    assert r.id == "A09" and r.category == "安全程序" and r.status == "enabled"


def test_disabled_is_info_not_error():
    f = _run([], STD["reserved_devices"]["devices"])
    assert not [x for x in f if x.level == "error"]
    assert any(x.level == "info" and "开关关闭（不检查）" in x.message for x in f)
    assert any("启用 0，跳过 2" in x.message for x in f)


def test_enabled_but_missing_is_error():
    dev = dict(STD["reserved_devices"]["devices"][0], enabled=True)
    f = _run([_blk("SafetyZone01_In", ['"SafetyZone01.generalSafety.powerOn01" := TRUE;'])], [dev])
    msgs = [x.message for x in f if x.level == "error"]
    assert any("已启用" in m and "未发现" in m for m in msgs), msgs


def test_enabled_and_present_is_info():
    dev = dict(STD["reserved_devices"]["devices"][0], enabled=True)
    blocks = [_blk("SafetyUserLogic", ['"SafetyMainGlobal.safetyToPre.AllSlideDoorOk" := "SafetyZone01.generalSafety.allSlideDoorOk";'])]
    f = _run(blocks, [dev])
    assert not [x for x in f if x.level == "error"]
    assert any(x.level == "info" and "已实现 1 处" in x.message for x in f)


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("A09 OK")
