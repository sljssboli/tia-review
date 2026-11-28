# -*- coding: utf-8 -*-
# 工程 profile 与命名归一化断言

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review import profile
from tia_review.rules.naming import normalize_group, station_matches


def test_detect_rf_and_ub():
    rf = [SimpleNamespace(name="00.+RF010_Main", group_path="05.UserProgram\\OPMode01+RF010")]
    ub = [SimpleNamespace(name="00.+UB040_Main", group_path="05.UserProgram【工位程序】\\OPMode01[+UB040]")]
    assert profile.detect(rf) == "plc19_rf"
    assert profile.detect(ub) == "plc13_ub"


def test_ub_profile_replaces_mode_and_required():
    std = {
        "opmode_config": {"expected_mode_count": 10},
        "user_program": {"required": {"00": "_Main", "90": "_UserDefine"}},
        "safety_zone_devices": {"zone_devices": {"03": ["RF020_R01"], "05": ["RF060_R01"]}},
    }
    merged, name = profile.apply(std, "plc13_ub")
    assert name == "plc13_ub"
    assert merged["opmode_config"]["expected_mode_count"] == 5
    assert "91" in merged["user_program"]["required"]
    assert "90" not in merged["user_program"]["required"]
    assert "02" in merged["safety_zone_devices"]["zone_devices"]
    assert "05" not in merged["safety_zone_devices"]["zone_devices"]


def test_catalog_and_aliases():
    assert profile.load("rf")["name"] == "plc19_rf"
    assert profile.load("ub")["name"] == "plc13_ub"
    assert profile.load("mb")["status"] == "template"
    assert "opengate_flexible_switching" in profile.load("mb")["processes"]


def test_template_profile_neutral_defaults():
    std = {
        "opmode_config": {"expected_mode_count": 10},
        "user_program": {"required": {"00": "_Main", "90": "_UserDefine"}},
        "safety_zone_devices": {"zone_devices": {"03": ["RF020_R01"]}},
        "call_pins": {"pin_whitelist": {"LQrcar_SafetyDoorBox": ["Cycle_Stop_PB"]}},
    }
    merged, name = profile.apply(std, "fe")
    assert name == "fe"
    assert merged["opmode_config"]["expected_mode_count"] == 0
    assert "90" not in merged["user_program"]["required"]
    assert merged["safety_zone_devices"]["zone_devices"] == {}
    assert merged["call_pins"]["pin_whitelist"] == {}


def test_station_alias_and_group_normalize():
    assert station_matches("43.+UB055M01_Roller_Bed", "UB050", {"UB055": "UB050"})
    assert not station_matches("43.+UB055M01_Roller_Bed", "UB060", {"UB055": "UB050"})
    assert normalize_group("02.SafeOB【安全程序】\\SafetyZone01[+UB040]") == \
        "02.SafeOB\\SafetyZone01"


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("profile OK")
