# -*- coding: utf-8 -*-
# T02 断言：车型最大数量/工位名、阀岛 IO 映射

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.parse.dbview import DbInfo, DbMember
from tia_review.rules.base import RuleContext
from tia_review.rules.impl.T02_style_valve_mapping import T02StyleValveMapping

CFG = {"valve_style": {
    "vehicle_db": "LineStyleConveyConfig",
    "vehicle_required": {
        "StyleConvey_No_Max": "Byte",
        "WorkStyle_No_Max": "Byte",
        "Name_StyleConvey": "Array",
        "StyleConvey": "Array",
    },
    "array_dbs": ["LineStyleConveyConfig", "LineStyleConveyInput"],
    "array_members": ["Name_StyleConvey", "StyleConvey"],
    "valve_group_contains": "04.Valve",
    "valve_min_inputs": 1,
    "valve_min_outputs": 1,
    "valve_output_regex": r"(?i)V\d+",
}}


def _m(name, datatype):
    return DbMember(section="Static", name=name, datatype=datatype, remanence="(none)")


def _db(name="LineStyleConveyConfig", members=None):
    return DbInfo(name=name, number="", tag="SW.Blocks.GlobalDB",
                  instance_of_type="", path="", members=members or [])


def _config(bounds=16, missing=()):
    ms = [_m("StyleConvey_No_Max", "Byte"),
          _m("WorkStyle_No_Max", "Byte"),
          _m("Name_StyleConvey", f'Array[0..{bounds}] of "Style_Config"'),
          _m("StyleConvey", f"Array[0..{bounds}] of Struct")]
    return _db(members=[m for m in ms if m.name not in missing])


def _tag(name, address, table="RF010VU01 库区夹具"):
    return {"name": name, "address": address, "datatype": "Bool",
            "table": table, "group": "LQrcarUser\\04.Valve"}


def _valve_tags(table="RF010VU01 库区夹具"):
    return [_tag("RF010_VU01_PX01", "%I0.0", table),
            _tag("RF010_VU01_V01A", "%Q0.0", table),
            _tag("RF010_VU01_V01B", "%Q0.1", table)]


def _run(dbs, tags):
    return T02StyleValveMapping().check(
        RuleContext(standard=CFG, dbs=dbs, tags=tags, blocks=[]))


def _warns(f):
    return [x.message for x in f if x.level == "warn"]


def test_metadata():
    r = T02StyleValveMapping()
    assert r.id == "T02" and r.checkpoints == [41, 50]


def test_good_config_and_valve():
    f = _run([_config()], _valve_tags())
    assert not _warns(f), _warns(f)
    assert any("车型数组上界一致" in x.message for x in f)


def test_missing_vehicle_member_warn():
    f = _run([_config(missing=("StyleConvey_No_Max",))], _valve_tags())
    assert any("缺少成员" in m and "StyleConvey_No_Max" in m for m in _warns(f)), _warns(f)


def test_array_bound_mismatch_warn():
    d1 = _config(bounds=16)
    d2 = _db("LineStyleConveyInput", [_m("StyleConvey",
                                          'Array[0..20] of "Style_Input"')])
    f = _run([d1, d2], _valve_tags())
    assert any("上界不一致" in m for m in _warns(f)), _warns(f)


def test_valve_missing_output_warn():
    tags = [_tag("RF010_VU01_PX01", "%I0.0")]
    f = _run([_config()], tags)
    assert any("缺少 %Q 输出" in m for m in _warns(f)), _warns(f)


def test_no_valve_warn():
    f = _run([_config()], [])
    assert any("无法判定" in m for m in _warns(f)), _warns(f)


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("T02 OK")
