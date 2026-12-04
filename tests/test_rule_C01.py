# -*- coding: utf-8 -*-
# C01 断言：05.UserProgram 站结构

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.C01_user_program_structure import C01UserProgramStructure

GROUP = "05.UserProgram（用户程序）\\OPMode01+TEST"


def _blk(name, number, callees=(), group=GROUP):
    return SimpleNamespace(name=name, number=number, group_path=group, networks=[
        SimpleNamespace(index=1, calls=[{"callee": c} for c in callees], statements=[], facts={})])


def _blocks(missing=None, orphan=False, bad_number=False):
    call = ["01.+X_Diag", "02.+X_Status", "11.+X_VU01", "90.+X_UserDefine"]
    if missing:
        call = [c for c in call if missing not in c]
    main = _blk("00.+X_Main", 1100, call)
    bs = [
        main,
        _blk("01.+X_Diag", 1101, group=GROUP if not orphan else "99.Other"),
        _blk("02.+X_Status", 1102),
        _blk("11.+X_VU01", 1111 if not bad_number else 1199),
        _blk("90.+X_UserDefine", 1190),
        _blk("Main_OB", 1, ["00.+X_Main"], group="01.MainOB"),
    ]
    return bs


def _run(blocks, project_info=None):
    return C01UserProgramStructure().check(
        RuleContext(standard={}, blocks=blocks, project_info=project_info))


def test_metadata():
    r = C01UserProgramStructure()
    assert r.id == "C01" and r.category == "程序块调用"


def test_ok():
    f = _run(_blocks())
    assert not [x for x in f if x.level in ("error", "warn")], [x.message for x in f]
    assert any("1 个站" in x.message for x in f)


def test_missing_call_error():
    msgs = [x.message for x in _run(_blocks(missing="11.")) if x.level == "error"]
    assert any("Main 未调用本组块" in m and "11." in m for m in msgs), msgs


def test_orphan_error():
    msgs = [x.message for x in _run(_blocks(missing="11.")) if x.level == "error"]
    assert any("孤儿块" in m for m in msgs), msgs


def test_number_mismatch_warn():
    msgs = [x.message for x in _run(_blocks(bad_number=True)) if x.level == "warn"]
    assert any("块号与名称前缀不对应" in m for m in msgs), msgs


def test_project_info_block_base_overrides_group_guess():
    project_info = {"stations": [{"code": "TEST", "aliases": [], "block_base": 1200}]}
    findings = _run(_blocks(), project_info)
    msgs = [x.message for x in findings if "块号与名称前缀不对应" in x.message]
    assert msgs and all("基号 1200" in message for message in msgs), msgs


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("C01 OK")
