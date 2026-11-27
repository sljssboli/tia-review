# -*- coding: utf-8 -*-
# A10 断言：安全汇总逻辑完整性

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.A10_safety_summary import A10SafetySummary


def _part(typ, q):
    return {"name": typ, "instance": "#X", "pins": {"Q": {"source": q}}}


def _in(zone, stmts, devices):
    pp = {}
    for i, (typ, q) in enumerate(devices):
        pp[f"{typ}#{i}"] = _part(typ, q)
    return SimpleNamespace(name=f"SafetyZone{zone}_In", group_path=f"02.SafeOB\\SafetyZone{zone}",
                           networks=[SimpleNamespace(index=1, statements=stmts,
                                                     facts={"part_pins": pp}, calls=[])])


def _out(zone, stmts):
    return SimpleNamespace(name=f"SafetyZone{zone}_Out", group_path=f"02.SafeOB\\SafetyZone{zone}",
                           networks=[SimpleNamespace(index=1, statements=stmts, facts={}, calls=[])])


Q = '"SafetyZone01.Estop_X.Q"'
STD = {}


def _ok_blocks():
    stmts = [
        f'"SafetyZone01.generalSafety.allLocalEstopsOk" := {Q};',
        f'"SafetyZone01.generalSafety.allEStopsOk" := {Q};',
        '"SafetyZone01.generalSafety.allGatesOk" := "SafetyZone01.Astop_G.Q";',
        '"SafetyZone01.generalSafety.allLCOk" := "SafetyZone01.Astop_L.Q";',
        '"SafetyZone01.generalSafety.allPermOk" := "SafetyZone01.generalSafety.allGatesOk" AND "SafetyZone01.generalSafety.allLCOk";',
        '"SafetyZone01.generalSafety.powerOn01" := "SafetyZone01.generalSafety.allPermOk" AND "SafetyZone01.generalSafety.allEStopsOk";',
    ]
    return [
        _in("01", stmts, [("ESTOP1", '"SafetyZone01.Estop_X.Q"')]),
        _out("01", ['"RF010_FL_Safety_Power" := "SafetyZone01.generalSafety.powerOn01";']),
    ]


def _run(blocks):
    return A10SafetySummary().check(RuleContext(standard=STD, blocks=blocks))


def test_metadata():
    r = A10SafetySummary()
    assert r.id == "A10" and r.level == "error" and r.category == "安全程序"


def test_ok_summary():
    f = _run(_ok_blocks())
    assert not [x for x in f if x.level == "error"], [x.message for x in f]
    assert any("1/1 个区的设备覆盖通过" in x.message for x in f)


def test_missing_device_in_summary():
    blocks = _ok_blocks()
    blocks[0].networks[0].statements[0] = '"SafetyZone01.generalSafety.allLocalEstopsOk" := TRUE;'
    msgs = [x.message for x in _run(blocks) if x.level == "error"]
    assert any("allLocalEstopsOk" in m and "ESTOP" in m for m in msgs), msgs


def test_output_must_use_power_on():
    blocks = _ok_blocks()
    blocks[1] = _out("01", ['"RF010_OP_Saftey_Power" := "SafetyZone01.generalSafety.allPermOk";'])
    msgs = [x.message for x in _run(blocks) if x.level == "error"]
    assert any("未使用 powerOn01" in m for m in msgs), msgs


def test_chain_must_include_estop():
    blocks = _ok_blocks()
    blocks[0].networks[0].statements[5] = (
        '"SafetyZone01.generalSafety.powerOn01" := "SafetyZone01.generalSafety.allPermOk";')
    msgs = [x.message for x in _run(blocks) if x.level == "error"]
    assert any("allEStopsOk" in m for m in msgs), msgs


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("A10 OK")
