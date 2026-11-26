# -*- coding: utf-8 -*-
# R04 断言：正例不报 + 反例必报（AGENTS.md §12.1）

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.R04_safety_block_calls import R04SafetyBlockCalls

STD = {
    "safety_blocks": {
        "blocks": [
            {"name": "ESTOP1", "device": "急停按钮", "clause": "4.1.1", "aliases": []},
            {"name": "MUT_P", "device": "光栅", "clause": "4.2.1", "aliases": []},
            {"name": "SFDOOR", "device": "扫描仪 / 安全门", "clause": "4.3.1", "aliases": []},
        ]
    }
}


def _blocks(parts):
    # parts: {"ESTOP1": 2, ...}
    nets = [SimpleNamespace(unsupported_parts={k: v}) for k, v in parts.items()]
    return [SimpleNamespace(name="X", networks=nets)]


def _run(parts):
    return R04SafetyBlockCalls().check(RuleContext(standard=STD, blocks=_blocks(parts)))


def _err(f):
    return [x for x in f if x.level == "error"]


def test_metadata_complete():
    r = R04SafetyBlockCalls()
    assert r.id == "R04"
    assert r.checkpoints and r.basis and r.author
    assert "lad" in r.requires


def test_ok_when_all_present():
    f = _run({"ESTOP1": 3, "MUT_P": 2, "SFDOOR": 1})
    assert not _err(f), [x.message for x in _err(f)]
    assert any("调用 3 处" in x.message for x in f)


def test_error_when_missing_estop():
    f = _run({"MUT_P": 2, "SFDOOR": 1})
    msgs = [x.message for x in _err(f)]
    assert msgs and "ESTOP1" in msgs[0]


def test_error_when_nothing_called():
    assert len(_err(_run({}))) == 3


def test_info_always_reports_scan():
    f = _run({"ESTOP1": 1, "MUT_P": 1, "SFDOOR": 1})
    assert any("扫描 1 个代码块" in x.message for x in f)


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("R04: %d 条断言全部通过" % len(fns))
