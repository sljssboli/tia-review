# -*- coding: utf-8 -*-
# A12 断言：安全程序内不得引用通用调试位

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.A12_safety_debug import A12SafetyDebug


def _blk(name, group, stmts):
    return SimpleNamespace(name=name, group_path=group, is_safety=True,
                           networks=[SimpleNamespace(index=1, statements=stmts, facts={})])


def _run(blocks):
    return A12SafetyDebug().check(RuleContext(standard={}, blocks=blocks))


def test_metadata():
    r = A12SafetyDebug()
    assert r.id == "A12" and r.category == "安全程序"


def test_clean_is_pass():
    f = _run([_blk("SafetyZone01_In", "02.SafeOB\\SafetyZone01",
                   ['"SafetyZone01.generalSafety.ack" := TRUE;'])])
    assert not [x for x in f if x.level == "warn"]
    assert any("未发现通用调试位引用" in x.message for x in f)


def test_debug_ref_is_warn():
    f = _run([_blk("SafetyMain_Rtg1", "02.SafeOB\\SafetyInterface",
                   ['IF "UserDebugSafetyDB.user[9]" THEN "X" := TRUE; END_IF;'])])
    assert any(x.level == "warn" and "通用调试位" in x.message for x in f)


def test_standard_block_not_checked():
    f = _run([_blk("00.+CallOpmodePanel", "00.Standard", ['IF "UserDebugSafetyDB.user[9]" THEN ...'])])
    assert not [x for x in f if x.level == "warn"]


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("A12 OK")
