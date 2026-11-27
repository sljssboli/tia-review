# -*- coding: utf-8 -*-
# P0-0 取样工具断言：默认值判定、外部可见性、截断计数、区号/对象筛选。
# 不依赖真实导出目录（纯函数级），保证工具改坏时能在 CI 里立刻发现。

import importlib.util
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

_spec = importlib.util.spec_from_file_location("p0_sample", ROOT / "tools" / "p0_sample.py")
p0 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(p0)

IFACE_NS = "http://www.siemens.com/automation/Openness/SW/Interface/v5"


def _member(inner: str = "") -> ET.Element:
    return ET.fromstring(f'<Member xmlns="{IFACE_NS}" Name="p" Datatype="Bool">{inner}</Member>')


def test_start_value_is_default():
    assert p0._default_of(_member("<StartValue>false</StartValue>")) == "false"


def test_predefined_assignment_is_default():
    inner = ('<AttributeList><StringAttribute Name="S7_PredefinedAssignment">'
             '"NO_OF_OPERATION_MODES"</StringAttribute></AttributeList>')
    assert p0._default_of(_member(inner)) == "NO_OF_OPERATION_MODES"


def test_no_default():
    assert p0._default_of(_member("")) == ""


def test_external_visible_false():
    inner = ('<AttributeList><BooleanAttribute Name="ExternalVisible">false'
             '</BooleanAttribute></AttributeList>')
    assert p0._external_visible(_member(inner)) is False
    assert p0._external_visible(_member("")) is True


def test_zone_regex():
    import re
    rx = re.compile(r"SafetyZone(\d+)_(Call|In|Out)")
    assert p0._zone_of("SafetyZone03_Out", rx) == "03"
    assert p0._zone_of("80.+RF070_Graph01", rx) == ""


def test_cap_truncates_and_counts():
    p0.DETAILS.clear()
    rows = [[str(i)] for i in range(35)]
    _, text = p0.cap("P0-9", "t", ["a"], rows, limit=30)
    assert "另有 5 行" in text
    assert "P0-9" in p0.DETAILS and len(p0.DETAILS["P0-9"][0][2]) == 35


def test_station_mains_filter():
    cfg = {"root": "05.UserProgram", "main_prefix": "00.", "main_suffix": "_Main"}
    blocks = [
        SimpleNamespace(name="00.+RF010_Main", group_path="05.UserProgram\\OPMode02"),
        SimpleNamespace(name="00.LineMain", group_path="05.UserProgram\\Line_General"),
        SimpleNamespace(name="00.+RF020_Diag", group_path="05.UserProgram\\OPMode03"),
        SimpleNamespace(name="00.+RF030_Main", group_path="01.MainOB"),
    ]
    assert [b.name for b in p0.station_mains(blocks, cfg)] == ["00.+RF010_Main"]


def test_robot_blocks_filter():
    cfg = {"root": "05.UserProgram",
           "robot_block_regex": r"^(?:5[0-9])\.\+?(.+)$",
           "robot_token_regex": r"^(RF\d+)(?:_R\d+)?_(R\d+)$"}
    blocks = [
        SimpleNamespace(name="51.LineCommunication", group_path="05.UserProgram\\Line_General"),
        SimpleNamespace(name="50.+RF020_R01", group_path="05.UserProgram\\OPMode03"),
        SimpleNamespace(name="52.+RF070_R03", group_path="05.UserProgram\\OPMode09"),
    ]
    robots, skipped = p0.robot_blocks(blocks, cfg)
    assert [b.name for b in robots] == ["50.+RF020_R01", "52.+RF070_R03"]
    assert skipped == ["51.LineCommunication"]


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("P0-SAMPLE OK")
