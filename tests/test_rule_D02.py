# -*- coding: utf-8 -*-
# D02 断言：ProDiag OPMODE/IDB 命名/报警类别

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.parse.dbview import DbInfo, DbMember
from tia_review.rules.base import RuleContext
from tia_review.rules.impl.D02_prodiag_modes import D02ProdiagModes

CFG = {"prodiag_d02": {
    "db_regex": r"^InstOpmode(\d{2})_(.+?)(ROB)?PD1$",
    "mode_count": 1,
    "valve_categories": ["_Merr_", "_Mtxt_"],
    "require_mode_pairs": True,
}}


def _m(name, datatype="SV_State_V2"):
    return DbMember(section="None", name=name, datatype=datatype, remanence="(none)")


def _db(name, path="01.Opmode01ProDiag", members=None, typ="FB", num="1", assigned=""):
    return DbInfo(name=name, number=num, tag="SW.Blocks.InstanceDB",
                  instance_of_type=typ, path=path, assigned_prodiag=assigned,
                  members=members or [])


def _prodiag(mode=1, rob=False, categories=True):
    kind = "ROB" if rob else ""
    name = f"InstOpmode{mode:02d}_RF010_FL{kind}PD1"
    members = [_m("x")] if rob else ([_m("a_Merr_1"), _m("b_Mtxt_1")] if categories else [_m("x")])
    return _db(name, members=members)


def _run(dbs):
    return D02ProdiagModes().check(RuleContext(standard=CFG, dbs=dbs, blocks=[]))


def _warns(f):
    return [x.message for x in f if x.level == "warn"]


def test_metadata():
    r = D02ProdiagModes()
    assert r.id == "D02" and r.checkpoints == [17]


def test_good_pair():
    f = _run([_prodiag(1), _prodiag(1, rob=True)])
    assert not _warns(f), _warns(f)
    assert any("ProDiag 实例 2" in x.message for x in f)


def test_missing_rob_pair_warn():
    f = _run([_prodiag(1)])
    assert any("缺少 ProDiag ROBPD1" in m for m in _warns(f)), _warns(f)


def test_path_mode_mismatch_warn():
    f = _run([_db("InstOpmode01_RF010_FLPD1", path="02.Opmode02ProDiag",
                  members=[_m("a_Merr_1"), _m("b_Mtxt_1")]),
              _prodiag(1, rob=True)])
    assert any("与路径 OPMode02" in m for m in _warns(f)), _warns(f)


def test_valve_category_missing_warn():
    f = _run([_prodiag(1, categories=False), _prodiag(1, rob=True)])
    assert any("缺少报警类别" in m for m in _warns(f)), _warns(f)


def test_binding_target_missing_warn():
    owner = _db("Inst11.+RF010_FL_VU01", assigned="Opmode01_RF010_FLPD1")
    f = _run([owner, _prodiag(1), _prodiag(1, rob=True)])
    # target 实际存在，不应报；换一个不存在的
    assert not any("没有对应实例 DB" in m for m in _warns(f)), _warns(f)
    owner2 = _db("Inst12.+RF010_FL_VU02", assigned="Opmode09_XPD1")
    f2 = _run([owner2, _prodiag(1), _prodiag(1, rob=True)])
    assert any("没有对应实例 DB" in m for m in _warns(f2)), _warns(f2)


def test_no_prodiag_warn():
    f = _run([])
    assert any("无法判定" in m for m in _warns(f))


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("D02 OK")
