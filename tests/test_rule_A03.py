# -*- coding: utf-8 -*-
# A03 断言：安全框架块与接口数据块齐全

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.parse.dbview import DbInfo
from tia_review.rules.base import RuleContext
from tia_review.rules.impl.A03_safety_framework import A03SafetyFramework

STD = {"safety_framework": {
    "safe_group": "02.SafeOB",
    "blocks": [
        {"name": "CallInterfaceSafeToStnd", "type": "FC", "number": 9900},
        {"name": "CallInterfaceStndToSafe", "type": "FC", "number": 9901},
        {"name": "SafetyUserLogic", "type": "FC", "number": 10005},
        {"name": "SafetyMain_Rtg1", "type": "FB", "number": 10000}],
    "dbs": [
        {"name": "InterfaceSafeToStnd", "number": 9900, "tag": "GlobalDB"},
        {"name": "InterfaceStndToSafe", "number": 9901, "tag": "GlobalDB"},
        {"name": "SafetyMainGlobal", "number": 10002, "tag": "GlobalDB"},
        {"name": "SafetyUserGlobal", "number": 10005, "tag": "GlobalDB"}],
    "main_instance_db": {"name": "InstSafetyMain1", "number": 10000, "instance_of_type": "FB"}}}


def _blk(name, btype, number):
    return SimpleNamespace(name=name, block_type=btype, number=number,
                           group_path="02.SafeOB\\SafetyInterface", networks=[])


def _db(name, number, tag="GlobalDB"):
    return DbInfo(name=name, number=str(number), tag=f"SW.Blocks.{tag}",
                  instance_of_type="FB" if tag == "InstanceDB" else "", path="")


def _ok_blocks():
    return [_blk("CallInterfaceSafeToStnd", "FC", 9900),
            _blk("CallInterfaceStndToSafe", "FC", 9901),
            _blk("SafetyUserLogic", "FC", 10005),
            _blk("SafetyMain_Rtg1", "FB", 10000)]


def _ok_dbs():
    return [_db("InterfaceSafeToStnd", 9900), _db("InterfaceStndToSafe", 9901),
            _db("SafetyMainGlobal", 10002), _db("SafetyUserGlobal", 10005),
            _db("InstSafetyMain1", 10000, "InstanceDB")]


def _run(blocks, dbs):
    return A03SafetyFramework().check(RuleContext(standard=STD, blocks=blocks, dbs=dbs))


def test_metadata_complete():
    r = A03SafetyFramework()
    assert r.id == "A03" and r.level == "error"


def test_ok_when_all_framework_items_present():
    f = _run(_ok_blocks(), _ok_dbs())
    assert not [x for x in f if x.level == "error"], [x.message for x in f]
    assert any("齐全 9 项" in x.message for x in f)


def test_error_when_framework_block_missing():
    msgs = [x.message for x in _run(_ok_blocks()[:3], _ok_dbs()) if x.level == "error"]
    assert any("SafetyMain_Rtg1" in m for m in msgs), msgs


def test_error_when_db_number_wrong():
    dbs = _ok_dbs()
    dbs[2].number = "10003"
    msgs = [x.message for x in _run(_ok_blocks(), dbs) if x.level == "error"]
    assert any("应为 10002" in m for m in msgs), msgs


def test_ok_when_db_tag_is_instance():
    assert not [x for x in _run(_ok_blocks(), _ok_dbs()) if x.level == "error"]


def test_warn_when_no_safety_group():
    blocks = [SimpleNamespace(name="X", block_type="FC", number=1,
                              group_path="05.UserProgram", networks=[])]
    f = _run(blocks, [])
    assert len(f) == 1 and f[0].level == "warn" and "未识别到安全程序组" in f[0].message


def test_ok_with_safeob_prefix_00():
    blocks = _ok_blocks()
    for b in blocks:
        b.group_path = "00.SafeOB【安全程序】\\SafetyInterface"
    f = _run(blocks, _ok_dbs())
    assert not [x for x in f if x.level == "warn"], [x.message for x in f]


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("A03: %d 条断言全部通过" % len(fns))
