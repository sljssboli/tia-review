# -*- coding: utf-8 -*-
# C06 断言：传感器 checkON/checkOFF 条件（正例不报 + 反例必报）

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.C06_sensor_check_conditions import C06SensorCheckConditions

CFG = {"valve_checks": {"sensor": {
    "fb_regex": "^LSicar_PartPresent",
    "interface_pin": "interface",
    "required_fields": ["checkON", "checkOFF"],
}}}


def _pin(src):
    return {"connected": bool(src), "source": src}


def _call(iface='"DB.VU.partPresent[1]"'):
    return SimpleNamespace(callee="LSicar_PartPresent2S_PrD", instance_db="#PX", network=5,
                           pins={"interface": _pin(iface)})


def _blk(name="11.+RF010_VU01", calls=(), statements=()):
    return SimpleNamespace(name=name, group_path="05.UserProgram\\OPMode02",
                           networks=[SimpleNamespace(index=5, calls=list(calls),
                                                     statements=list(statements))])


def _run(blocks):
    return C06SensorCheckConditions().check(RuleContext(standard=CFG, blocks=blocks))


def _problems(findings):
    return [f.message for f in findings if f.level in ("error", "warn")]


def test_metadata():
    r = C06SensorCheckConditions()
    assert r.id == "C06" and r.checkpoints


def test_good_sensor_not_reported():
    f = _run([_blk(calls=[_call()], statements=[
        '"DB.VU.partPresent[1].checkON" := "GlobalSew_State.S1";',
        '"DB.VU.partPresent[1].checkOFF" := NOT "GlobalSew_State.S1";',
    ])])
    assert not _problems(f), _problems(f)
    assert any("1 个调用" in x.message for x in f)


def test_missing_checkoff_reported():
    f = _run([_blk(calls=[_call()], statements=[
        '"DB.VU.partPresent[1].checkON" := "GlobalSew_State.S1";',
    ])])
    assert any("checkOFF" in m and "缺少" in m for m in _problems(f)), _problems(f)


def test_zero_sensors_warns():
    f = _run([])
    assert any("匹配 0 个传感器" in m for m in _problems(f)), _problems(f)


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("C06 OK")
