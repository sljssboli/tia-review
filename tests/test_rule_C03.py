# -*- coding: utf-8 -*-
# C03 断言：OB/站 Main 调用完整 + 必填脚白名单引擎（21/43）
#   * 白名单为空时只出 info，不得把未连接的可选脚误报为违规
#   * 白名单命中且未连接 → warn；已连接 → 不报
#   * Graph / 机器人 / 安全区调用按范围跳过
#   * 主 OB 漏调站 Main → warn

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.C03_call_pins import C03CallPins

ROOT = "05.UserProgram\\OPMode01"
OB_GROUP = "01.MainOB"

USER_CFG = {"root": "05.UserProgram", "main_prefix": "00.", "main_suffix": "_Main"}
GRAPH_CFG = {"root": "05.UserProgram", "language": "GRAPH",
             "robot_block_regex": r"^(?:5[0-9])\.\+?(.+)$",
             "robot_token_regex": r"^(RF\d+)(?:_R\d+)?_(R\d+)$"}
ROBOT_CFG = {"root": "05.UserProgram",
             "robot_block_regex": r"^(?:5[0-9])\.\+?(.+)$",
             "robot_token_regex": r"^(RF\d+)(?:_R\d+)?_(R\d+)$"}


def _pin(section="Input", connected=True, source="x"):
    return {"name": "p", "section": section, "connected": connected,
            "source": source if connected else None}


def _call(callee, pins=None):
    return SimpleNamespace(callee=callee, pins=pins or {}, network=0)


def _block(name, group=ROOT, calls=(), language="LAD"):
    nets = [SimpleNamespace(index=i + 1, calls=list(cs), statements=[])
            for i, cs in enumerate(calls)]
    return SimpleNamespace(name=name, group_path=group, language=language, networks=nets)


def _cfg(whitelist=None, roots=None, cap=8):
    return {
        "ob": {"group_regex": r"^01\.MainOB", "ob_block_name_regex": r"^Main_OB$",
               "extra_required": []},
        "caller_roots": roots or ["01.MainOB", "05.UserProgram"],
        "sections": ["Input"],
        "skip_caller_group_regex": [r"^02\.SafeOB"],
        "pin_whitelist": whitelist or {},
        "max_findings_per_call": cap,
        "max_findings_total": 200,
    }


def _run(blocks, cfg=None):
    std = {"call_pins": cfg or _cfg(), "user_program": USER_CFG,
           "graph_call": GRAPH_CFG, "robot_safety_outputs": ROBOT_CFG}
    return C03CallPins().check(RuleContext(standard=std, blocks=blocks))


def _warns(findings):
    return [f.message for f in findings if f.level == "warn"]


def _infos(findings):
    return [f.message for f in findings if f.level == "info"]


def _world(main_calls, extra_blocks=()):
    blocks = [
        _block("00.+RF010_Main"),
        _block("00.+RF020_Main"),
        _block("Main_OB", group=OB_GROUP, calls=[main_calls]),
        *extra_blocks,
    ]
    return blocks


def test_metadata():
    r = C03CallPins()
    assert r.id == "C03" and r.checkpoints == [21, 43] and r.category == "程序块调用"


def test_ob_complete():
    blocks = _world([_call("00.+RF010_Main"), _call("00.+RF020_Main")])
    f = _run(blocks)
    assert not [w for w in _warns(f) if "未调用" in w], _warns(f)
    assert any("OB 调用完整" in i for i in _infos(f)), _infos(f)


def test_ob_missing_main():
    blocks = _world([_call("00.+RF010_Main")])
    warns = _warns(_run(blocks))
    assert any("00.+RF020_Main" in w for w in warns), warns


def test_empty_whitelist_no_violation():
    caller = _block("00.+RF010_Main", calls=[[_call("Foo", {"A": _pin(connected=False)})]])
    blocks = _world([_call("00.+RF010_Main"), _call("00.+RF020_Main")], [caller])
    f = _run(blocks, _cfg(whitelist={}))
    assert not [w for w in _warns(f) if "必填管脚" in w], _warns(f)
    assert any("白名单为空" in i for i in _infos(f)), _infos(f)


def test_whitelist_missing_pin_warns():
    caller = _block("00.+RF010_Main", calls=[[
        _call("Foo", {"A": _pin(), "B": _pin(connected=False)})]])
    blocks = _world([_call("00.+RF010_Main"), _call("00.+RF020_Main")], [caller])
    warns = _warns(_run(blocks, _cfg(whitelist={"Foo": ["A", "B"]})))
    assert any("B(Input)" in w for w in warns), warns


def test_whitelist_connected_pin_ok():
    caller = _block("00.+RF010_Main", calls=[[_call("Foo", {"A": _pin()})]])
    blocks = _world([_call("00.+RF010_Main"), _call("00.+RF020_Main")], [caller])
    f = _run(blocks, _cfg(whitelist={"Foo": ["A"]}))
    assert not [w for w in _warns(f) if "必填管脚" in w], _warns(f)


def test_section_filter_skips_output():
    caller = _block("00.+RF010_Main", calls=[[
        _call("Foo", {"out1": _pin(section="Output", connected=False)})]])
    blocks = _world([_call("00.+RF010_Main"), _call("00.+RF020_Main")], [caller])
    f = _run(blocks, _cfg(whitelist={"Foo": ["out1"]}))
    assert not [w for w in _warns(f) if "必填管脚" in w], _warns(f)


def test_graph_callee_skipped():
    graph = _block("80.+RF010_Graph01", language="GRAPH")
    caller = _block("00.+RF010_Main", calls=[[
        _call("80.+RF010_Graph01", {"graph": _pin(connected=False)})]])
    blocks = _world([_call("00.+RF010_Main"), _call("00.+RF020_Main")], [graph, caller])
    f = _run(blocks, _cfg(whitelist={"80.+RF010_Graph01": ["graph"]}))
    assert not [w for w in _warns(f) if "必填管脚" in w], _warns(f)
    assert any("Graph 调用（G01）" in i for i in _infos(f)), _infos(f)


def test_robot_caller_skipped():
    robot = _block("50.+RF020_R01", calls=[[
        _call("Foo", {"A": _pin(connected=False)})]])
    blocks = _world([_call("00.+RF010_Main"), _call("00.+RF020_Main")], [robot])
    f = _run(blocks, _cfg(whitelist={"Foo": ["A"]}))
    assert not [w for w in _warns(f) if "必填管脚" in w], _warns(f)


def test_unknown_whitelist_pin_is_config_warning():
    caller = _block("00.+RF010_Main", calls=[[_call("Foo", {"A": _pin()})]])
    blocks = _world([_call("00.+RF010_Main"), _call("00.+RF020_Main")], [caller])
    warns = _warns(_run(blocks, _cfg(whitelist={"Foo": ["NOPE"]})))
    assert any("配置疑似过期" in w for w in warns), warns


def test_no_blocks_warns():
    f = _run([])
    assert any("无法判定" in w for w in _warns(f)), _warns(f)


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("C03 OK")
