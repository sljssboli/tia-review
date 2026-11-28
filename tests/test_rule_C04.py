# -*- coding: utf-8 -*-
# C04 断言：07B 驱动器调用唯一与必填管脚

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.C04_driver_calls import C04DriverCalls

CFG = {"driver_calls": {"families": {
    "07B": {
        "fb": "LQrcar_SEW07B_Drive",
        "required_pins": ["Drive_Name", "HW_ID", "Enable_Safety", "HMI_INTERFACE",
                          "MotorRuning", "Drive_Fault", "Drive_Ready"],
        "optional_pins": ["Mes_Alarm"],
    }
}}}


def _pin(src="#x"):
    return {"connected": bool(src), "source": src}


def _call(inst="#Drive1", **over):
    pins = {p: _pin() for p in ["Drive_Name", "HW_ID", "Enable_Safety", "HMI_INTERFACE",
                                "MotorRuning", "Drive_Fault", "Drive_Ready"]}
    pins.update(over)
    return SimpleNamespace(callee="LQrcar_SEW07B_Drive", instance_db=inst, pins=pins)


def _blk(name="41.+UB040LT01M01_Roller_Bed", calls=()):
    return SimpleNamespace(name=name, group_path="05.UserProgram\\OPMode01",
                           networks=[SimpleNamespace(index=1, calls=list(calls), statements=[])])


def _run(blocks):
    return C04DriverCalls().check(RuleContext(standard=CFG, blocks=blocks))


def _warns(f):
    return [x.message for x in f if x.level == "warn"]


def test_metadata():
    r = C04DriverCalls()
    assert r.id == "C04" and r.checkpoints == [66, 70]


def test_good_drive():
    f = _run([_blk(calls=[_call()])])
    assert not _warns(f), _warns(f)
    assert any("1 个调用" in x.message for x in f)


def test_missing_pin_warn():
    f = _run([_blk(calls=[_call(HW_ID=_pin(""))])])
    assert any("HW_ID" in m and "未连接" in m for m in _warns(f)), _warns(f)


def test_duplicate_instance_warn():
    f = _run([_blk(calls=[_call(), _call()])])
    assert any("被调用 2 次" in m for m in _warns(f)), _warns(f)


def test_zero_objects_warn():
    f = _run([])
    assert any("匹配 0 个对象" in m for m in _warns(f)), _warns(f)


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("C04 OK")
