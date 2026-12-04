# -*- coding: utf-8 -*-
# 检查标准必须隔离规则、分类、标准参数与 profile。

import contextlib
import io
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review import frameworks, profile
from tia_review.cli import EXIT_ARGS, _load_standard, build_parser, cmd_check
from tia_review.rules import categories, registry
from tia_review.rules.base import Rule


class EddiExampleRule(Rule):
    id = "ED01"
    framework = "eddi"
    category = "EDDI检查"
    status = "enabled"


def test_framework_registry_and_categories_are_separate():
    assert frameworks.ids() == ("sicar", "eddi")
    assert len(categories.names("sicar")) == 16
    assert categories.names("eddi") == []


def test_rule_filter_isolated_by_framework():
    rules = registry.discover() + [EddiExampleRule()]
    sicar = registry.filter_rules(rules, framework="sicar")
    eddi = registry.filter_rules(rules, framework="eddi")
    assert len(sicar) == 45
    assert all(rule.framework == "sicar" for rule in sicar)
    assert [rule.id for rule in eddi] == ["ED01"]


def test_standard_parameters_do_not_fall_back_to_sicar():
    sicar = _load_standard("sicar")
    eddi = _load_standard("eddi")
    assert "safety_pins" in sicar
    assert "safety_pins" not in eddi


def test_sicar_profile_is_not_detected_for_eddi():
    block = SimpleNamespace(name="00.+RF010_Main", group_path="")
    assert profile.detect([block], framework="eddi") == ""
    standard, name = profile.apply({"keep": True}, "auto", [block], framework="eddi")
    assert standard == {"keep": True}
    assert name == "default"


def test_check_requires_explicit_framework():
    parser = build_parser()
    with contextlib.redirect_stderr(io.StringIO()):
        try:
            parser.parse_args(["check", "--in", "export", "--out", "report"])
        except SystemExit as exc:
            assert exc.code == 2
        else:
            raise AssertionError("check must require --standard")


def test_eddi_check_does_not_run_sicar_rules():
    args = build_parser().parse_args(["check", "--standard", "eddi"])
    stderr = io.StringIO()
    with contextlib.redirect_stderr(stderr):
        result = cmd_check(args)
    assert result == EXIT_ARGS
    assert "EDDI" in stderr.getvalue()
    assert "没有可运行的规则" in stderr.getvalue()


def test_sicar_check_requires_project_info():
    args = build_parser().parse_args([
        "check", "--standard", "sicar", "--in", "export", "--out", "report",
    ])
    stderr = io.StringIO()
    with contextlib.redirect_stderr(stderr):
        result = cmd_check(args)
    assert result == EXIT_ARGS
    assert "--project-info" in stderr.getvalue()


if __name__ == "__main__":
    for name, value in sorted(globals().items()):
        if name.startswith("test_") and callable(value):
            value()
