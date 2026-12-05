# -*- coding: utf-8 -*-
# Excel 表格模板与工作簿往返，以及从程序反向生成项目信息草稿。

import io
import json
import sys
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review import projectinfo, projectinfo_derive, projectinfo_tables, xlsx


ROOT = Path(__file__).resolve().parents[1]


def _example():
    return projectinfo.load(ROOT / "standards" / "project_info.example.json")


def test_workbook_roundtrip_preserves_chain_and_new_sections():
    info = _example()
    imported, notes = projectinfo_tables.info_from_tables(
        xlsx.read_workbook(projectinfo_tables.workbook_bytes(info)))
    assert notes == []
    imported["draft"] = False
    imported["confirmed_at"] = "2026-12-04T00:00:00+08:00"
    assert projectinfo.validate(imported) == []
    by_id = {device["id"]: device for device in imported["devices"]}
    assert by_id["CY01"]["parent"] == "VP01"
    assert by_id["VP01"]["parent"] == "VU01"
    assert by_id["LS01"]["parent"] == "VU01"
    assert by_id["VU01"]["hw_id"] == "PLC19-VU01"
    assert by_id["LS01"]["slot"] == 3
    assert imported["io_points"][0]["address"] == "%Q0.0"
    assert imported["collision_zones"][0]["zone"] == 1


def test_device_rows_show_chain_and_level():
    rows = projectinfo_tables.device_rows(_example())
    header = rows[0]
    id_col = header.index("设备ID")
    chain_col = header.index("链路")
    level_col = header.index("所属层级")
    records = {row[id_col]: row for row in rows[1:]}
    assert records["CY01"][chain_col] == "VU01 > VP01 > CY01"
    assert records["CY01"][level_col] == 3
    assert records["VU01"][chain_col] == "VU01"


def test_import_recounts_counts_from_device_rows():
    info = _example()
    info["counts"]["robots"] = 9
    imported, notes = projectinfo_tables.info_from_tables(
        xlsx.read_workbook(projectinfo_tables.workbook_bytes(info)))
    assert imported["counts"]["robots"] == 1
    assert any("已按明细重算" in note for note in notes) is False
    assert imported["zones"][0]["expected_device_count"] == 5


def test_xlsx_reader_handles_shared_strings():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        archive.writestr(
            "xl/workbook.xml",
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="设备" sheetId="1" r:id="rId1"/></sheets></workbook>')
        archive.writestr(
            "xl/_rels/workbook.xml.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            'Target="worksheets/sheet1.xml"/></Relationships>')
        archive.writestr(
            "xl/sharedStrings.xml",
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<si><t>设备ID</t></si><si><t>VU01</t></si></sst>')
        archive.writestr(
            "xl/worksheets/sheet1.xml",
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
            '<row r="1"><c r="A1" t="s"><v>0</v></c></row>'
            '<row r="2"><c r="A2" t="s"><v>1</v></c><c r="B2"><v>7</v></c></row>'
            "</sheetData></worksheet>")
    tables = xlsx.read_workbook(buffer.getvalue())
    assert tables["设备"] == [["设备ID"], ["VU01", "7"]]


def _block(name, calls=None, statements=None, number=1, group_path=""):
    return SimpleNamespace(
        name=name, number=number, group_path=group_path,
        networks=[SimpleNamespace(
            index=1, statements=statements or [], calls=calls or [])])


def _call(callee, pins=None, instance_db=""):
    return SimpleNamespace(callee=callee, pins=pins or {}, instance_db=instance_db)


def _pin(source):
    return SimpleNamespace(connected=bool(source), source=source)


def test_derive_fills_robot_valve_collision_and_io():
    blocks = [
        _block("50.+RF020_R01", statements=['"RF020_R01".ESTOP_OutPut := TRUE;']),
        _block("SafetyZone03_Out", statements=['"RF020_R01".ESTOP_OutPut := TRUE;']),
        _block("11.+RF020_FL_VU01", calls=[
            _call("LSicar_PartPresent2S_PrD", pins={"interface": _pin('"PX01"')}),
            _call("LQrcar_Valve_Cyl", instance_db="VU01_CYL01"),
            _call("LQrcar_SEW07B_Drive", instance_db="DRV01",
                  pins={"HW_ID": _pin('"HW-DRV01"')}),
        ]),
        _block("51.+RF020_R01", calls=[
            _call("LQrcar_CollisionToCollision", pins={
                "Collision_Zon1_IN": _pin('"RF020_R02".Robot.Collision_Zone_Out')}),
        ]),
    ]
    tags = [
        {"name": "VU01_IN01", "group": "04.Valve\\VU01", "table": "VU01",
         "address": "%I10.0", "comment": ""},
        {"name": "RF020_R01_Ready", "group": "03.Robot", "table": "RobotTag",
         "address": "%Q5.0", "comment": ""},
    ]
    info, notes, gaps = projectinfo_derive.derive(
        blocks, [], tags, {"plcs": ["PLC19"], "tia_version": "V19"})
    by_id = {device["id"]: device for device in info["devices"]}
    assert by_id["RF020_R01"]["zone"] == "03"
    assert by_id["VU01"]["type"] == "valve_island"
    assert by_id["PX01"]["parent"] == "VU01"
    assert by_id["VU01_CYL01"]["parent"] == "VU01"
    assert by_id["DRV01"]["type"] == "driver"
    assert by_id["DRV01"]["hw_id"] == "HW-DRV01"
    assert info["counts"]["drivers"] == 1
    assert info["collision_zones"] == [
        {"robot": "RF020_R01", "zone": 1, "peer_robot": "RF020_R02", "note": ""}]
    assert {point["direction"] for point in info["io_points"]} == {"DI", "DO"}
    assert info["plc"] == {"name": "PLC19", "number": 19, "tia_version": "V19"}
    assert info["opmodes"]["count"] == 0
    assert any("气缸" in gap for gap in gaps)
    assert notes


def test_derive_matches_valve_parent_by_station_and_vu_number():
    blocks = [
        _block("11.+RF010_FL_VU02", calls=[
            _call("LSicar_PartPresent2S_PrD", instance_db="RF010_VU02_S1")]),
    ]
    tags = [
        {"name": "A", "group": "04.Valve\\RF010VU01", "table": "RF010VU01",
         "address": "%I0.0", "comment": ""},
        {"name": "B", "group": "04.Valve\\RF010VU02", "table": "RF010VU02",
         "address": "%I1.0", "comment": ""},
    ]
    info, _notes, _gaps = projectinfo_derive.derive(
        blocks, [], tags, {"plcs": ["PLC19"], "tia_version": "V19"})
    by_id = {device["id"]: device for device in info["devices"]}
    assert by_id["RF010_VU02_S1"]["parent"] == "RF010VU02"


def test_derive_supports_generic_station_prefix_and_string_manifest():
    blocks = [
        _block("50.+ST010_R01", statements=['"ST010_R01".Ready := TRUE;']),
        _block("SafetyZone01_Out", statements=['"ST010_R01".Ready := TRUE;']),
        _block("11.+ST010_FL_VU01", calls=[
            _call("VendorSensor", pins={"interface": _pin('"S010"')})]),
    ]
    tags = [{"name": "ST010VU01_V1", "group": "04.Valve\\ST010VU01",
             "table": "ST010VU01", "address": "%Q3.0", "comment": ""}]
    with patch("tia_review.projectinfo_derive._load_standard",
               return_value={"sensor": {"fb_regex": "^VendorSensor"}}):
        info, _notes, _gaps = projectinfo_derive.derive(
            blocks, [], tags, {"plcs": "PLC-OTHER", "tia_version": "V17"})
    by_id = {device["id"]: device for device in info["devices"]}
    assert info["plc"]["name"] == "PLC-OTHER"
    assert by_id["ST010_R01"]["station"] == "ST010"
    assert by_id["ST010VU01"]["station"] == "ST010"
    assert by_id["S010"]["station"] == "ST010"
    assert by_id["S010"]["parent"] == "ST010VU01"


def test_xlsx_rejects_bad_and_oversized_inputs():
    try:
        xlsx.read_workbook(b"not a zip")
    except ValueError:
        pass
    else:
        raise AssertionError("bad zip must raise ValueError")
    try:
        xlsx.write_workbook([])
    except ValueError:
        pass
    else:
        raise AssertionError("empty workbook must raise ValueError")
    payload = xlsx.write_workbook([("S", [["x"]])])
    with patch.object(xlsx, "MAX_ENTRY_BYTES", 2):
        try:
            xlsx.read_workbook(payload)
        except ValueError:
            pass
        else:
            raise AssertionError("oversized entry must raise ValueError")


def test_xlsx_roundtrip_strips_invalid_control_characters():
    payload = xlsx.write_workbook([("bad\x01name", [["a\x02b"]])])
    tables = xlsx.read_workbook(payload)
    assert list(tables) == ["badname"]
    assert tables["badname"] == [["ab"]]


def test_import_requires_core_sheets_and_headers():
    try:
        projectinfo_tables.info_from_tables({})
    except ValueError as exc:
        assert "工程信息" in str(exc)
    else:
        raise AssertionError("missing core sheets must raise ValueError")
    tables = {
        projectinfo_tables.PROJECT_SHEET: [["字段"], ["plc.name", "PLC"]],
        projectinfo_tables.DEVICE_SHEET: [
            projectinfo_tables.DEVICE_HEADER,
            ["VU01", "valve_island", "RF010", "01", "", "", "", "", "", "", "", "", "", "", "", ""],
        ],
    }
    try:
        projectinfo_tables.info_from_tables(tables)
    except ValueError as exc:
        assert "缺少列" in str(exc)
    else:
        raise AssertionError("missing required headers must raise ValueError")


def test_excel_numeric_zone_is_normalized_to_two_digits():
    tables = {
        projectinfo_tables.PROJECT_SHEET: [
            projectinfo_tables.PROJECT_HEADER,
            ["plc.name", "PLC19", ""],
            ["plc.number", "19", ""],
            ["plc.tia_version", "V19", ""],
            ["opmodes.count", "1", ""],
        ],
        projectinfo_tables.ZONE_SHEET: [
            projectinfo_tables.ZONE_HEADER,
            ["1", "Zone1", "", "1", ""],
        ],
        projectinfo_tables.DEVICE_SHEET: [
            projectinfo_tables.DEVICE_HEADER,
            ["VU01", "valve_island", "RF010", "1", "", "", "", "", "", "", "", "", "", "", "", ""],
        ],
        projectinfo_tables.STATION_SHEET: [
            projectinfo_tables.STATION_HEADER,
            ["RF010", "1", "1", "1100", "", "robot", "0", "0", "1", "0", "0", "0"],
        ],
        projectinfo_tables.IO_SHEET: [projectinfo_tables.IO_HEADER],
        projectinfo_tables.COLLISION_SHEET: [projectinfo_tables.COLLISION_HEADER],
        projectinfo_tables.PN_SHEET: [projectinfo_tables.PN_HEADER],
    }
    info, notes = projectinfo_tables.info_from_tables(tables)
    assert info["zones"][0]["id"] == "01"
    assert info["devices"][0]["zone"] == "01"
    assert info["stations"][0]["zone"] == "01"
    assert info["zones"][0]["expected_device_count"] == 1
    assert notes == []


def test_invalid_table_direction_and_unknown_device_are_visible():
    tables = {
        projectinfo_tables.PROJECT_SHEET: [
            projectinfo_tables.PROJECT_HEADER,
            ["plc.name", "PLC19", ""],
            ["plc.number", "19", ""],
            ["plc.tia_version", "V19", ""],
            ["opmodes.count", "1", ""],
        ],
        projectinfo_tables.DEVICE_SHEET: [
            projectinfo_tables.DEVICE_HEADER,
            ["VU01", "valve_island", "RF010", "01", "", "", "", "", "", "", "", "", "", "", "", ""],
        ],
        projectinfo_tables.IO_SHEET: [
            projectinfo_tables.IO_HEADER,
            ["VU01", "XX", "%I0.0", "Signal", ""],
        ],
    }
    info, notes = projectinfo_tables.info_from_tables(tables)
    assert any("方向不支持" in note for note in notes)
    assert info["io_points"][0]["direction"] == ""


if __name__ == "__main__":
    for name, value in sorted(globals().items()):
        if name.startswith("test_") and callable(value):
            value()
    print("PROJECTINFO TABLES OK")
