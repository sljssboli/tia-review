# -*- coding: utf-8 -*-
# C07 断言：气缸打开/夹紧互锁不得直接接 TRUE（正例不报 + 反例必报）

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.C07_valve_interlock_true import C07ValveInterlockTrue

CFG = {"valve_checks": {"valve": {
    "fb_regex": "[Vv]alve",
    "interlock_pins": ["enableWork", "enableHome"],
}}}


def _pin(src):
    return {"connected": bool(src), "source": src}


def _call(**pins):
    return SimpleNamespace(callee="LSicar_Valve8Pos_PrD", instance_db="#V", network=31,
                           pins={k: _pin(v) for k, v in pins.items()})


def _blk(calls=(), statements=()):
    return SimpleNamespace(name="11.+RF010_VU01", group_path="05.UserProgram\\OPMode02",
                           networks=[SimpleNamespace(index=31, calls=list(calls),
                                                     statements=list(statements))])


def _run(blocks):
    return C07ValveInterlockTrue().check(RuleContext(standard=CFG, blocks=blocks))


def _problems(findings):
    return [f.message for f in findings if f.level in ("error", "warn")]


def test_metadata():
    r = C07ValveInterlockTrue()
    assert r.id == "C07" and r.checkpoints


def test_conditioned_interlock_not_reported():
    f = _run([_blk(calls=[_call()], statements=[
        '#V[1].enableWork := "S1" AND "S2";',
        '#V[1].enableHome := "S3" AND NOT "S4";',
    ])])
    assert not _problems(f), _problems(f)
    assert any("1 个阀岛调用" in x.message for x in f)


def test_call_pin_true_reported():
    f = _run([_blk(calls=[_call(enableWork="TRUE")])])
    assert any("enableWork" in m and "TRUE" in m for m in _problems(f)), _problems(f)


def test_assignment_true_reported():
    f = _run([_blk(calls=[_call()], statements=['#V[1].enableHome := TRUE;'])])
    assert any("enableHome" in m and "TRUE" in m for m in _problems(f)), _problems(f)


def test_zero_valves_warns():
    f = _run([])
    assert any("匹配 0 个阀岛" in m for m in _problems(f)), _problems(f)


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("C07 OK")
