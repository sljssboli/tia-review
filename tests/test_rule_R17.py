# -*- coding: utf-8 -*-
# R17 断言：机器人程序号发送/应答/完成链路

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.R17_robot_program_chain import R17RobotProgramChain

CFG = {"robot_program_chain": {
    "root": "05.UserProgram",
    "robot_block_regex": r"^(?:5[0-9])\.\+?(.+)$",
    "robot_token_regex": r"^(RF\d+)(?:_R\d+)?_(R\d+)$",
    "control_fb": "LQrcar_RobotCtl_YASKAWA",
    "program_pin": "ActualStyle",
    "start_pin": "Start_Send_Pgno",
    "start_var_regex": r"(?i)StartSendPgno",
    "ack_regex": r"(?i)ACKFinishServic_Active",
    "finish_regex": r"(?i)DoFinishSegment",
    "completion_regex": r"(?i)JobFinish|FinishSeg[0-9]",
    "program_source_regex": r"(?i)Pro_Code|ProgNo|PgNO",
}}


def _pin(src):
    return {"connected": bool(src), "source": src}


def _call(pins=None, callee="LQrcar_RobotCtl_YASKAWA"):
    return SimpleNamespace(callee=callee, instance_db="#Robot", pins=pins or {})


def _ctrl(program="#RobServe.Pro_Code", start="#StartSendPgno"):
    return _call({"ActualStyle": _pin(program), "Start_Send_Pgno": _pin(start)})


def _sts():
    return [
        '#StartSendPgno := ("00.+RF020MainDB.！graph.Station_Action.RB[1].StartSendPgno" '
        'AND #Input_Mode.automaticActive);',
        '#TipChangeFinish_PB := #Mode_display.ACKFinishServic_Active;',
        'IF #Robot.PLC_input.DO[24]_ProgReq AND #RobServe.DoFinishSegment THEN '
        '#Station_Cycle_Complete := FALSE; END_IF;',
        '#Station_Work_Complete := #Robot.PLC_input.DO[23]_JobFinish;',
    ]


def _robot(name="50.+RF020_R01", calls=None, stmts=None):
    return SimpleNamespace(
        name=name, group_path="05.UserProgram\\OPMode03+RF020",
        networks=[SimpleNamespace(index=1, calls=list(calls if calls is not None else [_ctrl()]),
                                  statements=list(stmts if stmts is not None else _sts()))])


def _run(blocks, project_info=None):
    return R17RobotProgramChain().check(
        RuleContext(standard=CFG, blocks=blocks, project_info=project_info))


def _warns(f):
    return [x.message for x in f if x.level == "warn"]


def test_metadata():
    r = R17RobotProgramChain()
    assert r.id == "R17" and r.checkpoints == [60] and r.category == "机器人程序"


def test_good_chain():
    f = _run([_robot()])
    assert not _warns(f), _warns(f)
    assert any("1 台机器人" in x.message for x in f)


def test_project_info_maps_block_with_vendor_suffix():
    block_name = "50.+RF020_R01-YASKAWA"
    info = {"devices": [{"id": "RF020_R01", "type": "robot", "block": block_name}]}
    findings = _run([_robot(name=block_name)], project_info=info)
    assert not _warns(findings), _warns(findings)


def test_missing_start_write_warn():
    stmts = [s for s in _sts() if "StartSendPgno" not in s]
    f = _run([_robot(stmts=stmts)])
    assert any("未找到 `StartSendPgno` 写入" in m for m in _warns(f)), _warns(f)


def test_missing_ack_warn():
    stmts = [s for s in _sts() if "ACKFinishServic_Active" not in s]
    f = _run([_robot(stmts=stmts)])
    assert any("缺少应答" in m for m in _warns(f)), _warns(f)


def test_missing_finish_warn():
    stmts = [s for s in _sts() if "DoFinishSegment" not in s]
    f = _run([_robot(stmts=stmts)])
    assert any("缺少完成段" in m for m in _warns(f)), _warns(f)


def test_missing_completion_warn():
    stmts = [s for s in _sts() if "JobFinish" not in s]
    f = _run([_robot(stmts=stmts)])
    assert any("缺少完成信号" in m for m in _warns(f)), _warns(f)


def test_write_without_read_warn():
    f = _run([_robot(calls=[_ctrl(start="")])])
    msgs = _warns(f)
    assert any("只写不读" in m for m in msgs), msgs


def test_bad_program_source_warn():
    f = _run([_robot(calls=[_ctrl(program="#Foo")])])
    assert any("程序号来源" in m or "不像程序号" in m for m in _warns(f)), _warns(f)


def test_no_control_warn():
    f = _run([_robot(calls=[_call({}, "RobotFault_YASAKAWA")])])
    assert any("没有控制调用" in m for m in _warns(f)), _warns(f)


def test_no_robot_warn():
    f = _run([])
    assert any("无法判定" in m for m in _warns(f))


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("R17 OK")
