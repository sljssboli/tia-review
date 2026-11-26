# -*- coding: utf-8 -*-
# R06 断言：机器人目标必须带沿；非机器人目标不判

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.R06_finish_edge import R06FinishEdge

STD = {"finish_edge": {"match": {"target_regex": "(?i)(allrob|robot)"},
                       "exempt_targets": [], "strict_edge_required": True}}


def _blocks(facts_list):
    nets = [SimpleNamespace(index=i + 1, facts=f) for i, f in enumerate(facts_list)]
    return [SimpleNamespace(name="Blk", networks=nets)]


def _run(facts_list):
    return R06FinishEdge().check(RuleContext(standard=STD, blocks=_blocks(facts_list)))


def _err(f):
    return [x for x in f if x.level == "error"]


def test_metadata_complete():
    r = R06FinishEdge()
    assert r.id == "R06"
    assert "lad" in r.requires and r.basis


def test_ok_when_robot_finish_has_single_edge():
    facts = {"set:#Robot.WeldFinish": {"edge_count": 1, "terms": 3, "terms_after_edge": 0}}
    assert not _err(_run([facts]))


def test_error_when_robot_finish_lacks_edge():
    facts = {"set:#Robot.WeldFinish": {"edge_count": 0, "terms": 2, "terms_after_edge": 0}}
    assert _err(_run([facts]))


def test_error_when_multiple_edges():
    facts = {"set:\"DB\".AllRobWeldFinish": {"edge_count": 2, "terms": 3, "terms_after_edge": 0}}
    assert _err(_run([facts]))


def test_error_when_terms_after_edge():
    facts = {"set:#RobotFault.RobotFinishSegment": {"edge_count": 1, "terms": 4, "terms_after_edge": 2}}
    assert _err(_run([facts]))


def test_non_robot_finish_ignored():
    # 非机器人完工信号：即使没上升沿、甚至多个上升沿，也不判
    facts = {"set:#STAT_Cycle_Finished": {"edge_count": 0, "terms": 2, "terms_after_edge": 0}}
    f = _run([facts])
    assert not _err(f)
    assert any("其他完工类置位 1 条" in x.message for x in f)


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("R06: %d 条断言全部通过" % len(fns))
