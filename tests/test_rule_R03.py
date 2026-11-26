# -*- coding: utf-8 -*-
# R03 断言：正例不报 + 反例必报（AGENTS.md §12.1 准入条件）
# 样本在内存构造，不依赖真实导出（避免 50MB 工程入库）

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.parse.dbview import DbInfo, DbMember
from tia_review.rules.base import RuleContext

from tia_review.rules.impl.R03_prodiag_binding import R03ProDiagBinding

STD = {
    "prodiag": {
        "valve": {"label": "阀岛", "owner_contains": ["_VU", "MKG", "_M3_"], "expect_suffix": "PD1"},
        "robot": {"label": "机器人", "owner_contains": ["_R01", "_R02", "_R03", "_R04", "_Robot"],
                  "expect_suffix": "ROBPD1"},
        "station_regex": "\\+(.+?)(?:_VU\\d|_MKG|_M3_|_R0\\d|_Robot)",
    }
}


def _db(name, target="", path="", tag="SW.Blocks.InstanceDB"):
    return DbInfo(name=name, number="1", tag=tag, instance_of_type="FB",
                  path=path, assigned_prodiag=target)


def _run(dbs):
    return R03ProDiagBinding().check(RuleContext(standard=STD, dbs=dbs))


def _err(findings):
    return [f for f in findings if f.level == "error"]


def test_metadata_complete():
    r = R03ProDiagBinding()
    assert r.id == "R03"
    assert r.checkpoints and r.basis and r.author
    assert "db" in r.requires


def test_ok_when_valve_bound_to_own_station():
    # 正例：阀岛绑定本工位 ProDiag -> 不报
    f = _run([_db("Inst11.+RF010_FL_VU01", "Opmode01_RF010_FLPD1")])
    assert not _err(f), [x.message for x in _err(f)]


def test_error_when_unbound():
    # 反例：实例未绑定 -> error
    f = _run([_db("Inst11.+RF020_VU01", "")])
    assert _err(f)


def test_error_when_bound_to_other_station():
    # 反例：绑到别的工位且 Opmode 号也不同 -> error
    f = _run([_db("Inst11.+RF090_VU01", "Opmode03_RF020PD1",
                  path=r"\05.UserProgram\OPMode07+RF090\IDBs\x.xml")])
    assert _err(f)


def test_legacy_naming_is_warn_only():
    # 边界：块名工位与目标不同，但所在组 Opmode 号一致 -> 只 warn（命名遗留）
    f = _run([_db("Inst11.+RF010_VU01", "Opmode02_RF020PD1",
                  path=r"\05.UserProgram\OPMode02+RF010上件口\IDBs\x.xml")])
    assert not _err(f), [x.message for x in _err(f)]
    assert [x for x in f if x.level == "warn"]


def test_global_block_out_of_scope():
    # 边界：Global_* 是全局共享块，不参与
    f = _run([_db("Global_Robot_Fault", "")])
    assert not _err(f)


def test_robot_suffix_mismatch_warns():
    # 边界：机器人绑到阀岛 ProDiag（后缀不符）-> warn
    f = _run([_db("Inst50.+RF020_R01", "Opmode03_RF020PD1")])
    assert not _err(f)
    assert [x for x in f if x.level == "warn"]


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("R03: %d 条断言全部通过" % len(fns))
