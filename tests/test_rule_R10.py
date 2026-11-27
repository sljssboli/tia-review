# -*- coding: utf-8 -*-
# R10 断言：完工信号不得混用普通线圈与 S/R

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.R10_finish_instruction import R10FinishInstruction

STD = {"finish_instruction": {"target_regex": "(?i)(job_?finish|work_?finish)",
                              "set_kinds": ["SCoil", "RCoil"], "coil_kinds": ["Coil"]}}


def _blocks(nets):
    return [SimpleNamespace(name="B", networks=nets)]


def _net(idx, facts):
    return SimpleNamespace(index=idx, facts=facts, calls=[], unsupported_parts={})


def _run(nets):
    return R10FinishInstruction().check(RuleContext(standard=STD, blocks=_blocks(nets)))


def _err(f):
    return [x for x in f if x.level == "error"]


def test_metadata_complete():
    r = R10FinishInstruction()
    assert r.id == "R10"
    assert "lad" in r.requires and r.basis
    assert 44 in r.checkpoints and 65 in r.checkpoints


def test_ok_when_only_set_reset():
    f = {"set:#Job_Finish": {"edge_count": 1, "terms": 2, "terms_after_edge": 0, "kind": "SCoil"}}
    assert not _err(_run([_net(1, f)]))


def test_error_when_mixed():
    f1 = {"set:#Job_Finish": {"edge_count": 0, "terms": 1, "terms_after_edge": 0, "kind": "Coil"}}
    f2 = {"set:#Job_Finish": {"edge_count": 1, "terms": 2, "terms_after_edge": 0, "kind": "RCoil"}}
    assert _err(_run([_net(1, f1), _net(2, f2)]))


def test_coil_only_is_info():
    f = {"set:#Job_Finish": {"edge_count": 0, "terms": 1, "terms_after_edge": 0, "kind": "Coil"}}
    r = _run([_net(1, f)])
    assert not _err(r)
    assert any("仅使用普通线圈" in x.message for x in r)


def test_non_finish_ignored():
    f = {"set:#OtherSignal": {"edge_count": 0, "terms": 1, "terms_after_edge": 0, "kind": "Coil"}}
    r = _run([_net(1, f)])
    assert not _err(r)


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("R10: %d 条断言全部通过" % len(fns))
