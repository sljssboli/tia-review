# -*- coding: utf-8 -*-
# R02 断言：正例不报 + 反例必报（AGENTS.md §12.1 准入条件）
# 样本在内存构造，不依赖真实导出（避免 50MB 工程入库）

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.parse.dbview import DbInfo, DbMember
from tia_review.rules.base import RuleContext

from tia_review.rules.impl.R02_graph_idb_retain import R02GraphIdbRetain

EXEMPT = ["learningModeThresholdWarn", "learningModeThresholdMax", "opmode",
          "externalAlarm", "graph", "InterfaceHmi", "statExtendedBlock"]

STD = {
    "graph_idb": {
        "match": {"tag": "SW.Blocks.InstanceDB", "name_contains": "_Graph"},
        "exempt_members": EXEMPT,
    }
}


def _db(name="Inst80.+RF010_Graph01", of_type="FB", tag="SW.Blocks.InstanceDB", members=None):
    return DbInfo(name=name, number="1", tag=tag, instance_of_type=of_type,
                  path="", members=members or [])


def _run(dbs):
    return R02GraphIdbRetain().check(RuleContext(standard=STD, dbs=dbs))


def _graph_members(bad=None):
    bad = bad or set()
    out = [DbMember("Static", "RT_DATA", "Struct",
                    "(none)" if "RT_DATA" in bad else "Retain")]
    for e in EXEMPT:
        out.append(DbMember("Static", e, "Bool", "(none)"))
    out.append(DbMember("Static", "学习模式阈值", "USInt",
                        "(none)" if "学习模式阈值" in bad else "Retain"))
    return out


def test_metadata_complete():
    r = R02GraphIdbRetain()
    assert r.id == "R02"
    assert r.checkpoints and r.basis and r.author
    assert "db" in r.requires


def test_ok_when_only_exempt_unretained():
    # 正例：只有 7 项白名单未保持 -> 不报（info 不计）
    f = _run([_db(members=_graph_members())])
    assert not [x for x in f if x.level in ("error", "warn")]


def test_error_when_non_exempt_unretained():
    # 反例：白名单外的成员未保持 -> error
    f = _run([_db(members=_graph_members(bad={"RT_DATA"}))])
    assert [x for x in f if x.level == "error"]


def test_non_graph_instance_ignored():
    # 边界：名字不含 _Graph -> 不参与
    f = _run([_db(name="Inst11.+RF010_VU01", members=_graph_members(bad={"RT_DATA"}))])
    assert not [x for x in f if x.level in ("error", "warn")]


def test_globaldb_ignored():
    # 边界：GlobalDB（不是实例 DB）不参与
    f = _run([_db(tag="SW.Blocks.GlobalDB", members=_graph_members(bad={"RT_DATA"}))])
    assert not [x for x in f if x.level in ("error", "warn")]


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("R02: %d 条断言全部通过" % len(fns))
