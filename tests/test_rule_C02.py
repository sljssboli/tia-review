# -*- coding: utf-8 -*-
# C02 断言：机器人块必须调用机器人服务程序

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.C02_robot_service import C02RobotServiceCall

GROUP = "05.UserProgram（用户程序）\\OPMode03+RF020"


def _blk(name, callees=(), group=GROUP):
    return SimpleNamespace(name=name, group_path=group, networks=[
        SimpleNamespace(index=1, calls=[{"callee": c} for c in callees])])


def _run(blocks, project_info=None):
    return C02RobotServiceCall().check(
        RuleContext(standard={}, blocks=blocks, project_info=project_info))


def _err(f):
    return [x.message for x in f if x.level == "error"]


def test_metadata():
    r = C02RobotServiceCall()
    assert r.id == "C02" and r.checkpoints == [54] and r.category == "机器人程序"


def test_ok():
    blocks = [_blk("50.+RF020_R01", ["LQrcar_RobotServe_YASKAWA"])]
    f = _run(blocks)
    assert not _err(f), _err(f)
    assert any("1 台机器人" in x.message for x in f)


def test_missing_service_error():
    blocks = [_blk("50.+RF020_R01", ["LQrcar_RobotCtl_YASKAWA"])]
    assert any("未调用机器人服务程序" in m for m in _err(_run(blocks)))


def test_station_r1_ok():
    blocks = [_blk("50.+RF030_R1_R01", ["LQrcar_RobotServe_YASKAWA"])]
    assert not _err(_run(blocks))


def test_project_info_maps_block_with_vendor_suffix():
    block_name = "50.+RF020_R01-YASKAWA"
    info = {"devices": [{"id": "RF020_R01", "type": "robot", "block": block_name}]}
    findings = _run([_blk(block_name, ["LQrcar_RobotServe_YASKAWA"])], info)
    assert not _err(findings), _err(findings)


def test_no_robot_warn():
    assert any("未识别到" in x.message for x in _run([]) if x.level == "warn")


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("C02 OK")
