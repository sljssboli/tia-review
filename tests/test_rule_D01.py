# -*- coding: utf-8 -*-
# D01 断言：已人工确认无需检查项（豁免清单）

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.D01_confirmed_ignore import D01ConfirmedIgnore

CFG = {"confirmed_ignore": {
    "scope": "05.UserProgram",
    "items": [
        {"key": "diag", "name": "故障报警文本", "elements": ["CONCAT", "S_Move"],
         "confirmed": "2026-11-28 用户", "reason": "诊断文本"},
        {"key": "blkmov", "name": "BLKMOV 映射", "elements": ["BLKMOV"],
         "confirmed": "2026-11-28 用户", "reason": "人工检查过"},
        {"key": "graph", "name": "Graph 标记", "elements": ["(graph-parser-not-implemented)"],
         "confirmed": "设计内", "reason": "在 Block.graph"},
    ]}}


def _blk(name, unsupported, group="05.UserProgram\\OPMode01+TEST"):
    return SimpleNamespace(name=name, group_path=group, networks=[
        SimpleNamespace(index=1, unsupported_parts=unsupported)])


def _run(blocks, cfg=CFG):
    return D01ConfirmedIgnore().check(RuleContext(standard=cfg, blocks=blocks))


def test_metadata():
    r = D01ConfirmedIgnore()
    assert r.id == "D01" and r.category == "调试与屏蔽" and r.status == "enabled"


def test_covered_are_info_and_uncovered_warn():
    blocks = [_blk("B1", {"CONCAT": 2, "S_Move": 1, "BLKMOV": 1,
                          "(graph-parser-not-implemented)": 1, "Add": 1})]
    f = _run(blocks)
    assert any(x.level == "info" and "故障报警文本" in x.message and "3 处" in x.message for x in f)
    assert any(x.level == "info" and "BLKMOV 映射" in x.message and "1 处" in x.message for x in f)
    assert any(x.level == "warn" and "仍有未确认" in x.message and "Add 1 处" in x.message for x in f)


def test_all_covered_no_warn():
    blocks = [_blk("B1", {"CONCAT": 1, "S_Move": 1, "BLKMOV": 1,
                          "(graph-parser-not-implemented)": 1})]
    f = _run(blocks)
    assert not [x for x in f if x.level == "warn"], [x.message for x in f]
    assert any("均已" in x.message for x in f)


def test_no_scope_is_warn():
    f = _run([_blk("B1", {"CONCAT": 1}, group="99.Other")])
    assert any(x.level == "warn" and "未找到 scope" in x.message for x in f)


def test_no_config_is_warn():
    f = _run([_blk("B1", {})], cfg={})
    assert any(x.level == "warn" and "未配置" in x.message for x in f)


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("D01 OK")
