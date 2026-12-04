# -*- coding: utf-8 -*-
# A14 断言：安全区—设备安全输出区分 + 跨区 OR 判 error

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.A14_safety_zone_devices import A14SafetyZoneDevices


def _cfg(zone_devices=None, allowed=None):
    return {
        "zone_regex": r"^SafetyZone(\d{2})_Out$",
        "device_output_regex": r"(?i)^(.+?)_(ESTOP_OutPut|SafetyDoor_OutPut)$",
        "required_fields": {
            "ESTOP_OutPut": "allEStopsOk",
            "SafetyDoor_OutPut": "allPermOk",
        },
        "zone_devices": zone_devices if zone_devices is not None else {
            "03": ["RF020_R01"],
            "05": ["RF060_R01"],
        },
        "allowed_cross_zone": allowed or [],
        "robot_device_regex": r"^RF\d+_R\d+$",
        "non_robot_coverage": False,
    }


def _blk(name, statements=()):
    return SimpleNamespace(name=name, group_path="02.SafeOB", networks=[
        SimpleNamespace(index=1, statements=list(statements))])


def _run(blocks, cfg=None, project_info=None):
    return A14SafetyZoneDevices().check(
        RuleContext(standard={"safety_zone_devices": cfg or _cfg()}, blocks=blocks,
                    project_info=project_info))


def _msgs(f, level="error"):
    return [x.message for x in f if x.level == level]


def test_metadata():
    r = A14SafetyZoneDevices()
    assert r.id == "A14" and r.checkpoints == [28] and r.category == "安全程序"


def test_ok_two_zones():
    blocks = [
        _blk("SafetyZone03_Out", [
            '"RF020_R01_ESTOP_OutPut" := "SafetyZone03.generalSafety.allEStopsOk";',
            '"RF020_R01_SafetyDoor_OutPut" := "SafetyZone03.generalSafety.allPermOk";',
        ]),
        _blk("SafetyZone05_Out", [
            '"RF060_R01_ESTOP_OutPut" := "SafetyZone05.generalSafety.allEStopsOk";',
            '"RF060_R01_SafetyDoor_OutPut" := "SafetyZone05.generalSafety.allPermOk";',
        ]),
    ]
    f = _run(blocks)
    assert not _msgs(f), _msgs(f)
    assert any("2 个区" in x.message for x in f)


def test_cross_zone_door_is_error():
    blocks = [
        _blk("SafetyZone03_Out", [
            '"RF020_R01_ESTOP_OutPut" := "SafetyZone03.generalSafety.allEStopsOk";',
            '"RF020_R01_SafetyDoor_OutPut" := "SafetyZone03.generalSafety.allPermOk" '
            'AND "SafetyZone05.generalSafety.allPermOk";',
        ]),
    ]
    errs = _msgs(_run(blocks))
    assert any("跨区引用" in m and "SafetyZone05" in m for m in errs), errs


def test_missing_own_field_is_error():
    blocks = [
        _blk("SafetyZone03_Out", [
            '"RF020_R01_ESTOP_OutPut" := "SafetyZone03.generalSafety.allEStopsOk";',
            '"RF020_R01_SafetyDoor_OutPut" := "SafetyUserGlobal.x";',
        ]),
    ]
    errs = _msgs(_run(blocks))
    assert any("未使用本区" in m and "allPermOk" in m for m in errs), errs


def test_duplicate_across_zones_is_error():
    cfg = _cfg(zone_devices={"03": ["RF020_R01"], "05": ["RF020_R01"]})
    blocks = [
        _blk("SafetyZone03_Out", [
            '"RF020_R01_ESTOP_OutPut" := "SafetyZone03.generalSafety.allEStopsOk";',
            '"RF020_R01_SafetyDoor_OutPut" := "SafetyZone03.generalSafety.allPermOk";',
        ]),
        _blk("SafetyZone05_Out", [
            '"RF020_R01_ESTOP_OutPut" := "SafetyZone05.generalSafety.allEStopsOk";',
            '"RF020_R01_SafetyDoor_OutPut" := "SafetyZone05.generalSafety.allPermOk";',
        ]),
    ]
    errs = _msgs(_run(blocks, cfg))
    assert any("同时出现在" in m for m in errs), errs


def test_missing_expected_output_is_error():
    blocks = [
        _blk("SafetyZone03_Out", [
            '"RF020_R01_ESTOP_OutPut" := "SafetyZone03.generalSafety.allEStopsOk";',
        ]),
        _blk("SafetyZone05_Out", [
            '"RF060_R01_ESTOP_OutPut" := "SafetyZone05.generalSafety.allEStopsOk";',
            '"RF060_R01_SafetyDoor_OutPut" := "SafetyZone05.generalSafety.allPermOk";',
        ]),
    ]
    errs = _msgs(_run(blocks))
    assert any("确认映射要求" in m and "SafetyDoor_OutPut" in m for m in errs), errs


def test_unparsed_condition_warn_not_error():
    blocks = [
        _blk("SafetyZone03_Out", [
            '"RF020_R01_ESTOP_OutPut" := ?;',
            '"RF020_R01_SafetyDoor_OutPut" := "SafetyZone03.generalSafety.allPermOk";',
        ]),
    ]
    f = _run(blocks)
    assert any("条件未解析" in m for m in _msgs(f, "warn"))
    assert not any("跨区引用" in m for m in _msgs(f, "error"))


def test_unregistered_device_warn():
    cfg = _cfg(zone_devices={"03": ["RF020_R01"]})
    blocks = [
        _blk("SafetyZone03_Out", [
            '"RF999_R01_ESTOP_OutPut" := "SafetyZone03.generalSafety.allEStopsOk";',
            '"RF999_R01_SafetyDoor_OutPut" := "SafetyZone03.generalSafety.allPermOk";',
        ]),
    ]
    f = _run(blocks, cfg)
    assert any("未在 zone_devices 登记" in m for m in _msgs(f, "warn"))


def test_no_outputs_warn():
    f = _run([])
    assert any("无法判定" in m for m in _msgs(f, "warn"))


def test_project_mapping_not_supplied_skips_mapping_and_reports_info():
    """映射是工程师按项目输入的预设：未提供时不得按任何内置映射报错。"""
    cfg = _cfg(zone_devices={})
    blocks = [
        _blk("SafetyZone03_Out", [
            '"RF170_R01_ESTOP_OutPut" := "SafetyZone03.generalSafety.allEStopsOk";',
            '"RF170_R01_SafetyDoor_OutPut" := "SafetyZone03.generalSafety.allPermOk";',
        ]),
    ]
    f = _run(blocks, cfg)
    assert not _msgs(f), _msgs(f)
    assert not any("确认映射要求" in m for m in _msgs(f, "warn") + _msgs(f, "info"))
    assert any("未提供区—设备映射" in m for m in _msgs(f, "info")), _msgs(f, "info")


def test_project_mapping_only_checks_listed_zones():
    cfg = _cfg(zone_devices={"04": ["RF200_R01"]})
    blocks = [
        _blk("SafetyZone03_Out", [
            '"RF170_R01_ESTOP_OutPut" := "SafetyZone03.generalSafety.allEStopsOk";',
            '"RF170_R01_SafetyDoor_OutPut" := "SafetyZone03.generalSafety.allPermOk";',
        ]),
    ]
    errs = _msgs(_run(blocks, cfg))
    assert any("确认映射要求 Zone04" in m and "RF200_R01" in m for m in errs), errs
    assert not any("Zone03 包含" in m for m in errs), errs


def test_project_info_zone_map_and_adjacency():
    project_info = {
        "zones": [{"id": "03", "adjacent": ["05"]}, {"id": "05", "adjacent": ["03"]}],
        "devices": [{"id": "RF020_R01", "zone": "03", "safety_outputs": [
            "ESTOP_OutPut", "SafetyDoor_OutPut"]}],
    }
    blocks = [
        _blk("SafetyZone03_Out", [
            '"RF020_R01_ESTOP_OutPut" := "SafetyZone03.generalSafety.allEStopsOk";',
            '"RF020_R01_SafetyDoor_OutPut" := "SafetyZone03.generalSafety.allPermOk" '
            'AND "SafetyZone06.generalSafety.allPermOk";',
        ]),
    ]
    findings = _run(blocks, cfg=_cfg(zone_devices={}), project_info=project_info)
    assert any("跨区引用" in message for message in _msgs(findings))


def test_project_info_adjacency_does_not_exempt_cross_zone_reference():
    project_info = {
        "zones": [{"id": "03", "adjacent": ["05"]}, {"id": "05", "adjacent": ["03"]}],
        "devices": [{"id": "RF020_R01", "zone": "03", "safety_outputs": [
            "ESTOP_OutPut", "SafetyDoor_OutPut"]}],
    }
    blocks = [
        _blk("SafetyZone03_Out", [
            '"RF020_R01_ESTOP_OutPut" := "SafetyZone03.generalSafety.allEStopsOk";',
            '"RF020_R01_SafetyDoor_OutPut" := "SafetyZone03.generalSafety.allPermOk" '
            'AND "SafetyZone05.generalSafety.allPermOk";',
        ]),
    ]
    findings = _run(blocks, cfg=_cfg(zone_devices={}), project_info=project_info)
    errors = _msgs(findings)
    assert any("跨区引用" in message for message in errors), errors
    assert any("不豁免跨区限制" in finding.evidence
               for finding in findings if finding.level == "error"), findings


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("A14 OK")
