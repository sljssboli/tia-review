# -*- coding: utf-8 -*-
# G02 断言：Graph 步数/空步/步号/分支结构

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.ir import GAction, GEdge, GStep, GTransition, Graph
from tia_review.rules.base import RuleContext
from tia_review.rules.impl.G02_graph_steps import G02GraphSteps

CFG = {"graph_steps": {
    "root": "05.UserProgram",
    "language": "GRAPH",
    "step_ranges": {},
    "default_range": None,
    "exceptions": {},
    "allow_monitor_only_steps": True,
    "check_step_numbers": True,
}}


def _step(n, init=False, actions=("a",), sup=(), il=()):
    acts = [GAction(qualifier="N", event=None, interlock=False, text=a) for a in actions]
    return GStep(number=n, name=f"S{n}", init=init, max_time=None, warn_time=None,
                 actions=acts, supervisions=list(sup), interlocks=list(il))


def _graph(steps, trans, edges, branches=()):
    return Graph(steps=list(steps), transitions=list(trans), branches=list(branches),
                 edges=list(edges))


def _good_graph():
    steps = [_step(1, init=True), _step(2), _step(3)]
    trans = [
        GTransition(1, "T1", False, "LAD", "x"),
        GTransition(2, "T2", False, "LAD", "y"),
    ]
    edges = [
        GEdge("step", 1, "transition", 1, "Direct"),
        GEdge("transition", 1, "step", 2, "Direct"),
        GEdge("step", 2, "transition", 2, "Direct"),
        GEdge("transition", 2, "step", 3, "Direct"),
    ]
    return _graph(steps, trans, edges)


def _blk(name="80.+RF010_FL_Graph01", graph=None, warnings=()):
    return SimpleNamespace(name=name, group_path="05.UserProgram\\OPMode01",
                           language="GRAPH", graph=graph or _good_graph(),
                           warnings=list(warnings), networks=[])


def _run(blocks, cfg=None):
    return G02GraphSteps().check(
        RuleContext(standard=cfg or CFG, blocks=blocks))


def _warns(f):
    return [x.message for x in f if x.level == "warn"]


def test_metadata():
    r = G02GraphSteps()
    assert r.id == "G02" and r.checkpoints == [63] and r.category == "Graph程序"


def test_good_graph():
    f = _run([_blk()])
    assert not _warns(f), _warns(f)
    assert any("3 步" in x.message for x in f)


def test_step_number_gap_warn():
    steps = [_step(1, init=True), _step(3)]
    trans = [GTransition(1, "T1", False, "LAD", "x")]
    edges = [GEdge("step", 1, "transition", 1, "Direct"),
             GEdge("transition", 1, "step", 3, "Direct")]
    f = _run([_blk(graph=_graph(steps, trans, edges))])
    assert any("步号不连续" in m for m in _warns(f)), _warns(f)


def test_empty_step_warn():
    f = _run([_blk(graph=_graph([_step(1, init=True, actions=())], [], []))])
    assert any("完全空步" in m for m in _warns(f)), _warns(f)


def test_monitor_only_not_empty():
    g = _graph([_step(1, init=True, actions=(), sup=("cond",))], [], [])
    f = _run([_blk(graph=g)])
    assert not any("完全空步" in m for m in _warns(f)), _warns(f)
    assert any("无动作步" in x.message for x in f)


def test_validate_issue_from_block_warning():
    w = ["W-GRAPH:W012:SimBegin#1 card 2 vs SimEnd#2 card 3"]
    f = _run([_blk(warnings=w)])
    assert any("W012" in m for m in _warns(f)), _warns(f)


def test_step_range_warn():
    cfg = {"graph_steps": {**CFG["graph_steps"],
                           "step_ranges": {"80.+RF010_FL_Graph01": [10, 20]}}}
    f = _run([_blk()], cfg)
    assert any("不在确认范围" in m for m in _warns(f)), _warns(f)


def test_no_graph_warn():
    f = _run([])
    assert any("无法判定" in m for m in _warns(f))


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("G02 OK")
