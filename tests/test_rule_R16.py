# -*- coding: utf-8 -*-
# R16 断言：机器人调用块的名称/车型/模式/故障管脚

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.R16_robot_call_pins import R16RobotCallPins

CFG = {"robot_call_pins": {
    "root": "05.UserProgram",
    "robot_block_regex": r"^(?:5[0-9])\.\+?(.+)$",
    "robot_token_regex": r"^(RF\d+)(?:_R\d+)?_(R\d+)$",
    "control_fb": "LQrcar_RobotCtl_YASKAWA",
    "required_pins": ["Robot_Name", "Input_Mode", "ActualStyle", "BiwNO",
                      "Enable_Service", "RIPNetAlarm"],
    "name_pin": "Robot_Name",
    "fault_calls": {
        "RobotFault_YASAKAWA": ["RobotFaultOutput"],
        "LQrcar_RobotDCPFault": ["RobotFaultCode"],
    },
    "message_fbs": ["RobotMessage_YASAKAWA"],
}}


def _pin(src):
    return {"connected": bool(src), "source": src}


def _call(callee, pins=None, inst="#Robot"):
    return SimpleNamespace(callee=callee, instance_db=inst, pins=pins or {})


def _robot(name, calls, group="05.UserProgram\\OPMode03+RF020"):
    return SimpleNamespace(name=name, group_path=group,
                           networks=[SimpleNamespace(index=1, calls=list(calls))])


def _ctrl(**over):
    pins = {p: _pin(f"#{p}") for p in
            ["Robot_Name", "Input_Mode", "ActualStyle", "BiwNO",
             "Enable_Service", "RIPNetAlarm"]}
    pins.update(over)
    return _call("LQrcar_RobotCtl_YASKAWA", pins)


def _good_calls():
    return [
        _ctrl(),
        _call("RobotFault_YASAKAWA", {"RobotFaultOutput": _pin("#Fault")}),
        _call("LQrcar_RobotDCPFault", {"RobotFaultCode": _pin("#Code")}),
        _call("RobotMessage_YASAKAWA", {"RobotMessageOutput": _pin("#Msg")}),
    ]


def _run(blocks, cfg=None, project_info=None):
    return R16RobotCallPins().check(
        RuleContext(standard=cfg or CFG, blocks=blocks, project_info=project_info))


def _warns(f):
    return [x.message for x in f if x.level == "warn"]


def test_metadata():
    r = R16RobotCallPins()
    assert r.id == "R16" and r.checkpoints == [56] and r.category == "机器人程序"


def test_good_robot():
    f = _run([_robot("50.+RF020_R01", _good_calls())])
    assert not _warns(f), _warns(f)
    assert any("1 台机器人" in x.message for x in f)


def test_project_info_maps_block_with_vendor_suffix():
    block_name = "50.+RF020_R01-YASKAWA"
    info = {"devices": [{"id": "RF020_R01", "type": "robot", "block": block_name}]}
    findings = _run([_robot(block_name, _good_calls())], project_info=info)
    assert not _warns(findings), _warns(findings)


def test_missing_control_warn():
    f = _run([_robot("50.+RF020_R01", _good_calls()[1:])])
    assert any("未调用控制块" in m for m in _warns(f)), _warns(f)


def test_missing_required_pin_warn():
    calls = _good_calls()
    calls[0] = _ctrl(BiwNO=_pin(""))
    f = _run([_robot("50.+RF020_R01", calls)])
    assert any("BiwNO" in m and "未连接" in m for m in _warns(f)), _warns(f)


def test_multiple_control_warn():
    calls = _good_calls() + [_ctrl()]
    f = _run([_robot("50.+RF020_R01", calls)])
    assert any("调用控制块 2 次" in m for m in _warns(f)), _warns(f)


def test_missing_fault_warn():
    calls = [_ctrl(), _call("RobotMessage_YASAKAWA", {})]
    f = _run([_robot("50.+RF020_R01", calls)])
    msgs = _warns(f)
    assert any("缺少故障调用" in m for m in msgs), msgs


def test_name_literal_mismatch_warn():
    f = _run([_robot("50.+RF020_R01", [_ctrl(Robot_Name=_pin("'RF999_R01'"))]
                     + _good_calls()[1:])])
    assert any("Robot_Name" in m and "不一致" in m for m in _warns(f)), _warns(f)


def test_no_robot_warn():
    f = _run([])
    assert any("无法判定" in m for m in _warns(f))


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("R16 OK")
