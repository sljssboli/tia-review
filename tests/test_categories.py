# -*- coding: utf-8 -*-
# 分类开关断言：16 类完整、规则全部归类、include/exclude 生效

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules import categories
from tia_review.rules import registry

EXPECTED = [
    "命名与结构", "程序块调用", "安全程序", "机器人程序", "Graph程序",
    "输送/驱动器", "阀岛/气缸/传感器", "完成信号", "断电保持", "PLC变量",
    "硬件组态/网络", "报警与ProDiag", "调试与屏蔽", "模式区配置",
    "AGV/物流接口", "LineMES能源采集",
]


def _rules():
    return registry.discover()


def test_16_categories_in_order():
    assert categories.names() == EXPECTED, categories.names()


def test_enabled_rule_and_category_counts():
    enabled = [r for r in _rules() if r.framework == "sicar" and r.status == "enabled"]
    assert len(enabled) == 45
    assert len(categories.names()) == 16


def test_empty_categories_are_explicitly_reserved():
    definitions = categories.definitions()
    used = {r.category for r in _rules() if r.framework == "sicar"}
    empty = [item for item in definitions if item["name"] not in used]
    assert {item["name"] for item in empty} == {"AGV/物流接口", "LineMES能源采集"}
    assert all(item.get("status") == "reserved" for item in empty)


def test_every_enabled_rule_has_valid_category():
    bad = [(r.id, r.category) for r in _rules()
           if r.status == "enabled" and r.category not in EXPECTED]
    assert not bad, bad


def test_alias_resolves_case_insensitive():
    assert categories.resolve("safety") == "安全程序"
    assert categories.resolve("SAFETY") == "安全程序"
    assert categories.resolve("安全程序") == "安全程序"
    assert categories.resolve("不存在的类") is None


def test_resolve_many_supports_comma_and_chinese_comma():
    got, unknown = categories.resolve_many(["safety,retention", "完成信号，robot"])
    assert got == ["安全程序", "断电保持", "完成信号", "机器人程序"], got
    assert unknown == []


def test_resolve_many_reports_unknown():
    got, unknown = categories.resolve_many(["safety", "xx"])
    assert got == ["安全程序"]
    assert unknown == ["xx"]


def test_filter_include_only():
    rs = registry.filter_rules(_rules(), categories=["安全程序"])
    assert rs and all(r.category == "安全程序" for r in rs)
    assert {r.id for r in rs} == {"R04", "R08", "R09",
                                  "A01", "A02", "A03", "A04",
                                  "A05", "A06", "A07", "A08", "A09",
                                  "A10", "A11", "A12", "A13", "A14"}


def test_filter_exclude():
    rs = registry.filter_rules(_rules(), exclude_categories=["断电保持"])
    assert rs and all(r.category != "断电保持" for r in rs)
    assert "R01" not in {r.id for r in rs}


def test_filter_include_then_exclude():
    rs = registry.filter_rules(_rules(), categories=["安全程序"],
                               exclude_categories=["安全程序"])
    assert rs == []


def test_no_filter_runs_all_enabled():
    rs = registry.filter_rules(_rules())
    assert len(rs) == len([r for r in _rules() if r.status == "enabled"])


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("分类开关: %d 条断言全部通过" % len(fns))
