# -*- coding: utf-8 -*-
# G01 断言：Graph 块必须被调用且关键管脚已连接

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.G01_graph_call import G01GraphCall

GROUP = "05.UserProgram（用户程序）\\OPMode03+RF020"
MANDATORY = ["INIT_SQ", "SW_MAN", "S_SEL", "S_SELOK", "S_ON", "S_OFF", "EN_LMODE", "opmode",
             "ERR_FLT", "LMODE_ENABLED", "graph", "InterfaceHmi"]


def _pins(missing=None):
    missing = set(missing or [])
    return {k: {"name": k, "connected": k not in missing} for k in MANDATORY}


def _graph(name="80.+RF020_Graph01", group=GROUP):
    return SimpleNamespace(name=name, group_path=group, language="GRAPH", networks=[])


def _caller(callee, pins, name="00.+RF020_Main"):
    return SimpleNamespace(name=name, group_path=GROUP, networks=[
        SimpleNamespace(index=1, calls=[{"callee": callee, "pins": pins}])])


def _run(blocks):
    return G01GraphCall().check(RuleContext(standard={}, blocks=blocks))


def _err(f):
    return [x.message for x in f if x.level == "error"]


def test_metadata():
    r = G01GraphCall()
    assert r.id == "G01" and r.checkpoints == [61] and r.category == "Graph程序"


def test_ok():
    blocks = [_graph(), _caller("80.+RF020_Graph01", _pins())]
    f = _run(blocks)
    assert not _err(f), _err(f)
    assert any("1 个 Graph 块" in x.message for x in f)


def test_no_caller_error():
    blocks = [_graph()]
    assert any("没有被任何块调用" in m for m in _err(_run(blocks)))


def test_missing_pin_error():
    blocks = [_graph(), _caller("80.+RF020_Graph01", _pins(["graph", "opmode"]))]
    msgs = _err(_run(blocks))
    assert any("graph(InOut)" in m and "opmode(Input)" in m for m in msgs), msgs


def test_optional_pin_not_required():
    pins = _pins()
    pins["ACK_EF"] = {"name": "ACK_EF", "connected": False}
    blocks = [_graph(), _caller("80.+RF020_Graph01", pins)]
    assert not _err(_run(blocks))


def test_no_graph_warn():
    assert any("未识别到" in x.message for x in _run([]) if x.level == "warn")


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("G01 OK")
