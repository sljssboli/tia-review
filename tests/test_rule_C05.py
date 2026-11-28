# -*- coding: utf-8 -*-
# C05 断言：输送 FB 邻站/变量编号

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.C05_conveyor_calls import C05ConveyorCalls

CFG = {"conveyor_calls": {
    "fb": "LQrcar_StyleConvey",
    "required_pins": ["Transfer_In", "Transfer_Out", "Cycle_Complete",
                      "Actual", "Transfer", "Pre_Transfer"],
    "instance_regex": r"StyleConvey\[(\d+)\]",
    "index_pins": ["Transfer_In", "Transfer_Out"],
    "hmi_pins": ["Actual", "Transfer"],
    "hardware_pin": "HW_ID",
}}


def _pin(src):
    return {"connected": bool(src), "source": src}


def _call(idx=1, **over):
    n = idx
    pins = {
        "Transfer_In": _pin(f'"LineStyleConveyConfig.StyleConvey[{n}].Transfer_In"'),
        "Transfer_Out": _pin(f'"LineStyleConveyConfig.StyleConvey[{n}].Transfer_Out"'),
        "Cycle_Complete": _pin(f'"LineStyleConveyConfig.StyleConvey[{n}].Cycle_Complete"'),
        "Actual": _pin(f'"LineStyleConveyHMIInterface.StyleConvey[{n}].Date.Actual"'),
        "Transfer": _pin(f'"LineStyleConveyHMIInterface.StyleConvey[{n}].Date.Transfer"'),
        "Pre_Transfer": _pin(f'"LineStyleConveyHMIInterface.StyleConvey[{max(0, n-1)}].Date.Transfer"'),
    }
    pins.update(over)
    return SimpleNamespace(callee="LQrcar_StyleConvey", instance_db=f"#StyleConvey[{n}]", pins=pins)


def _blk(name="41.LineCartypeTrans", calls=()):
    return SimpleNamespace(name=name, group_path="05.UserProgram\\Line_General",
                           networks=[SimpleNamespace(index=1, calls=list(calls), statements=[])])


def _run(blocks):
    return C05ConveyorCalls().check(RuleContext(standard=CFG, blocks=blocks))


def _warns(f):
    return [x.message for x in f if x.level == "warn"]


def test_metadata():
    r = C05ConveyorCalls()
    assert r.id == "C05" and r.checkpoints == [75]


def test_good_conveyor():
    f = _run([_blk(calls=[_call(1), _call(2)])])
    assert not _warns(f), _warns(f)
    assert any("2 个调用" in x.message for x in f)


def test_missing_neighbor_warn():
    f = _run([_blk(calls=[_call(2, Pre_Transfer=_pin(""))])])
    assert any("Pre_Transfer" in m and "未连接" in m for m in _warns(f)), _warns(f)


def test_index_mismatch_warn():
    f = _run([_blk(calls=[_call(2, Transfer_In=_pin('"LineStyleConveyConfig.StyleConvey[9].Transfer_In"'))])])
    assert any("下标与实例不一致" in m for m in _warns(f)), _warns(f)


def test_zero_objects_warn():
    f = _run([])
    assert any("匹配 0 个对象" in m for m in _warns(f)), _warns(f)


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("C05 OK")
