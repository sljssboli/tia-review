import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.report.parsereport import render_coverage
from tia_review.rules.registry import discover
from tia_review.cli import _ruleset_fingerprint


def test_ruleset_fingerprint_is_stable():
    rules = discover()
    standard = {"retention": {"enabled": True}}
    fingerprint = _ruleset_fingerprint(rules, standard)
    assert fingerprint == _ruleset_fingerprint(rules, standard)
    assert fingerprint != _ruleset_fingerprint(rules, {"retention": {"enabled": False}})
    assert len(fingerprint) == 12


def test_coverage_report_surfaces_unsupported_part_warning():
    report = render_coverage({
        "tia_version": "V19",
        "unsupported_parts": {"UnknownPart": 3, "AnotherPart": 2},
    })

    assert "解析覆盖警告" in report
    assert "**5** 次" in report
    assert "不等同于规则违规" in report
