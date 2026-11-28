# -*- coding: utf-8 -*-
# T01 断言：变量分类/类型/地址重复

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.T01_tag_classification import T01TagClassification

CFG = {"tag_rules": {
    "allowed_types": ["Bool", "Byte", "Word", "DWord", "Int", "DInt", "Timer",
                      "Time", "String"],
    "area_map": {"I": "DI", "Q": "DO", "M": "M", "T": "T", "C": "C"},
    "expected_categories": ["DI", "DO", "FDI", "FDO", "T", "M"],
    "max_findings": 100,
}}


def _tag(name, address, datatype, table="T"):
    return {"name": name, "address": address, "datatype": datatype,
            "table": table, "group": ""}


def _run(tags):
    return T01TagClassification().check(
        RuleContext(standard=CFG, tags=tags, blocks=[]))


def _warns(f):
    return [x.message for x in f if x.level == "warn"]


def test_metadata():
    r = T01TagClassification()
    assert r.id == "T01" and r.checkpoints == [19, 20] and r.category == "PLC变量"


def test_good_tags():
    f = _run([_tag("A", "%I0.0", "Bool"), _tag("B", "%Q0.0", "Bool"),
              _tag("C", "%MW10", "Int"), _tag("D", "%T1", "Timer")])
    assert not _warns(f), _warns(f)
    assert any("DI 1" in x.message for x in f)


def test_udt_type_allowed():
    f = _run([_tag("A", "%I0.0", '"MyUDT"')])
    assert not _warns(f), _warns(f)


def test_unknown_type_warn():
    f = _run([_tag("A", "%I0.0", "Foo")])
    assert any("不在白名单" in m for m in _warns(f)), _warns(f)


def test_unknown_area_warn():
    f = _run([_tag("A", "%X0.0", "Bool")])
    assert any("无法归类" in m for m in _warns(f)), _warns(f)


def test_duplicate_address_warn():
    f = _run([_tag("A", "%I0.0", "Bool"), _tag("B", "%I0.0", "Bool")])
    assert any("地址重复" in m for m in _warns(f)), _warns(f)


def test_duplicate_name_warn():
    f = _run([_tag("A", "%I0.0", "Bool"), _tag("A", "%I0.1", "Bool")])
    assert any("变量名重复" in m for m in _warns(f)), _warns(f)


def test_missing_field_warn():
    f = _run([_tag("A", "", "Bool")])
    assert any("缺少名称/地址/数据类型" in m for m in _warns(f)), _warns(f)


def test_no_tags_warn():
    f = _run([])
    assert any("无法判定" in m for m in _warns(f))


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("T01 OK")
