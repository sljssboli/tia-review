# -*- coding: utf-8 -*-
# A11 断言：安全系统块实例名/DB 成员/诊断成员对应

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.A11_safety_naming import A11SafetyNaming


def _part(typ="ESTOP1", inst="#Estop_X", q='"SafetyZone01.Estop_X.Q"',
          diag='"InterfaceSafeToStnd.SafetyZone01Diag.Estop_X_Diag"',
          ch='"X_ESTOP_Channel"'):
    return {"name": typ, "instance": inst, "pins": {
        "Q": {"source": q}, "DIAG": {"source": diag}, "E_STOP": {"source": ch}}}


def _blk(parts, group="02.SafeOB\\SafetyZone01", name="SafetyZone01_In"):
    pp = {f"P#{i}": p for i, p in enumerate(parts)}
    return SimpleNamespace(name=name, group_path=group, networks=[
        SimpleNamespace(index=1, facts={"part_pins": pp}, statements=[], calls=[])])


def _run(parts, **kw):
    return A11SafetyNaming().check(RuleContext(standard={}, blocks=[_blk(parts, **kw)]))


def test_metadata():
    r = A11SafetyNaming()
    assert r.id == "A11" and r.category == "安全程序"


def test_ok_naming():
    f = _run([_part()])
    assert not [x for x in f if x.level in ("warn", "error")], [x.message for x in f]


def test_instance_vs_member_mismatch_is_warn():
    f = _run([_part(inst="#Estop_X_FL")])
    assert any(x.level == "warn" and "实例名" in x.message and "DB 成员" in x.message for x in f)


def test_diag_member_mismatch_is_warn():
    f = _run([_part(diag='"InterfaceSafeToStnd.SafetyZone01Diag.Estop_Y_Diag"')])
    assert any(x.level == "warn" and "DIAG 成员" in x.message for x in f)


def test_cross_zone_q_is_error():
    f = _run([_part(q='"SafetyZone02.Estop_X.Q"')])
    assert any(x.level == "error" and "其他安全区" in x.message for x in f)


def test_channel_without_device_key_is_warn():
    f = _run([_part(ch='"SOMETHING_Channel"')])
    assert any(x.level == "warn" and "通道" in x.message for x in f)


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("A11 OK")
