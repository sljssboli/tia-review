# -*- coding: utf-8 -*-
# 项目信息 schema、因果关系与导出对账。

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.projectinfo import load, reconcile, reconcile_manifest, validate


ROOT = Path(__file__).resolve().parents[1]


def _example():
    return load(ROOT / "standards" / "project_info.example.json")


def test_example_project_info_is_valid():
    info = _example()
    assert validate(info) == []


def test_count_declarations_must_match_device_rows():
    info = _example()
    info["counts"]["robots"] = 2
    errors = validate(info)
    assert any("counts.robots=2" in error for error in errors), errors


def test_malformed_device_fields_return_validation_errors():
    info = _example()
    info["devices"][0]["block"] = ""
    info["devices"][0]["safety_outputs"] = "ESTOP_OutPut"
    errors = validate(info)
    assert any("机器人必须填写对应 PLC 块名" in error for error in errors), errors
    assert any("safety_outputs 必须是字符串数组" in error for error in errors), errors


def test_station_and_child_counts_must_match():
    info = _example()
    info["stations"][0]["expected_counts"]["valve_islands"] = 2
    info["devices"][1]["expected_children"]["sensors"] = 2
    errors = validate(info)
    assert any("工位 RF010 valve_islands 填写 2" in error for error in errors), errors
    assert any("设备 VU01 下 sensors 填写 2" in error for error in errors), errors


def test_device_hierarchy_and_zone_adjacency_are_validated():
    info = _example()
    info["devices"][2]["parent"] = "RF010_R01"
    info["zones"][0]["adjacent"] = ["02"]
    errors = validate(info)
    assert any("父设备应为 valve_island" in error for error in errors), errors
    assert any("相邻项 02 未定义" in error for error in errors), errors


def test_duplicate_hardware_identifier_is_rejected():
    info = _example()
    info["devices"][1]["hw_id"] = info["devices"][0]["hw_id"]
    errors = validate(info)
    assert any("硬件标识符重复" in error for error in errors), errors


def test_export_reconciliation_accepts_exact_declared_entities():
    info = _example()
    blocks = [
        SimpleNamespace(name="SafetyZone01_Out", group_path="02.SafeOB", networks=[]),
        SimpleNamespace(name="50.+RF010_R01", group_path="05.UserProgram\\OPMode01\\RF010",
                         networks=[]),
    ]
    dbs = [SimpleNamespace(name="VU01_DB", assigned_prodiag="Opmode01_RF010_FLPD1",
                           members=[])]
    tags = [{"name": name, "group": "IO", "comment": ""}
            for name in ("LS01", "VU01", "VP01", "CY01")]
    findings = reconcile(info, blocks, dbs, tags)
    assert not [item for item in findings if item["level"] == "error"], findings


def test_export_reconciliation_reports_missing_and_unregistered_zones():
    info = _example()
    blocks = [
        SimpleNamespace(name="SafetyZone02_Out", group_path="02.SafeOB", networks=[]),
        SimpleNamespace(name="RF0100_Main", group_path="05.UserProgram", networks=[]),
    ]
    findings = reconcile(info, blocks)
    errors = [item["message"] for item in findings if item["level"] == "error"]
    warnings = [item["message"] for item in findings if item["level"] == "warn"]
    assert any("未找到对应输出块" in message for message in errors), errors
    assert any("工位未在导出" in message for message in errors), errors
    assert any("未登记的安全区" in message for message in warnings), warnings


def test_export_manifest_confirms_plc_identity_and_version():
    info = _example()
    good = reconcile_manifest(info, {
        "plcs": [info["plc"]["name"]], "tia_version": info["plc"]["tia_version"],
    })
    assert any(item["level"] == "info" and "一致" in item["message"] for item in good)
    bad = reconcile_manifest(info, {"plcs": ["Different_PLC"], "tia_version": "V17"})
    assert any(item["level"] == "error" and "名称" in item["message"] for item in bad)


def test_missing_export_manifest_is_visible_warning():
    findings = reconcile_manifest(_example(), None)
    assert findings[0]["level"] == "warn"
    assert "缺少 manifest.json" in findings[0]["message"]


def test_cli_rejects_profile_different_from_confirmed_project_info():
    import tempfile
    from tia_review.cli import main

    with tempfile.TemporaryDirectory() as temp_dir:
        tmp_path = Path(temp_dir)
        export_dir = tmp_path / "export"
        export_dir.mkdir()
        report_dir = tmp_path / "report"
        info_path = ROOT / "standards" / "project_info.example.json"
        code = main([
            "check", "--standard", "sicar",
            "--in", str(export_dir), "--out", str(report_dir),
            "--project-info", str(info_path), "--profile", "none",
        ])
        assert code == 2


if __name__ == "__main__":
    for name, value in sorted(globals().items()):
        if name.startswith("test_") and callable(value):
            value()
    print("PROJECTINFO OK")
