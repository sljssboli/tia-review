"""xmlio 的断言（任务 A1）。不用 pytest，纯 assert，可直接 python tests/test_xmlio.py。

覆盖 AGENTS.md §7.3 的必写断言：
    1) 未知命名空间必须报警
    2) 本地名/命名空间族/版本解析正确
    3) 版本探测能读出 TIA 版本
    4) 多语言文本两种形态都能读
"""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review import xmlio  # noqa: E402

FLGNET_V4 = "http://www.siemens.com/automation/Openness/SW/NetworkSource/FlgNet/v4"
FLGNET_V5 = "http://www.siemens.com/automation/Openness/SW/NetworkSource/FlgNet/v5"
IFACE_V5 = "http://www.siemens.com/automation/Openness/SW/Interface/v5"
STL_V4 = "http://www.siemens.com/automation/Openness/SW/NetworkSource/StatementList/v4"
GRAPH_V5 = "http://www.siemens.com/automation/Openness/SW/NetworkSource/Graph/v5"
ST_V3 = "http://www.siemens.com/automation/Openness/SW/NetworkSource/StructuredText/v3"


def test_loc():
    assert xmlio.loc("{%s}Part" % FLGNET_V5) == "Part"
    assert xmlio.loc("Part") == "Part"
    assert xmlio.loc(ET.Comment("x")) == ""


def test_ns_split():
    assert xmlio.split_ns("{%s}Part" % FLGNET_V5) == (FLGNET_V5, "Part")
    assert xmlio.ns_family(FLGNET_V5) == "FlgNet"
    assert xmlio.ns_version(FLGNET_V5) == "v5"
    assert xmlio.ns_family(FLGNET_V4) == "FlgNet"
    assert xmlio.ns_version(IFACE_V5) == "v5"
    assert xmlio.ns_family(IFACE_V5) == "Interface"
    assert xmlio.ns_family(STL_V4) == "StatementList"
    assert xmlio.ns_family(GRAPH_V5) == "Graph"
    assert xmlio.ns_family(ST_V3) == "StructuredText"


def test_unknown_namespace_warns():
    # 核心断言：未知版本必须报警（V19 起 v4→v5 的坑）
    assert xmlio.check_namespaces({"FlgNet": "v9"}) == ["UNKNOWN_NS:FlgNet/v9"]
    assert xmlio.check_namespaces({"UnknownFamily": "v1"}) == ["UNKNOWN_NS:UnknownFamily/v1"]
    # 已知版本不报警
    assert xmlio.check_namespaces({"FlgNet": "v4"}) == []
    assert xmlio.check_namespaces({"FlgNet": "v5"}) == []
    assert xmlio.check_namespaces({"StructuredText": "v4"}) == []


def test_detect():
    xml = """<Document>
      <Engineering version="V19" />
      <SW.Blocks.FC>
        <AttributeList><ProgrammingLanguage>LAD</ProgrammingLanguage></AttributeList>
        <SW.Blocks.CompileUnit>
          <NetworkSource><FlgNet xmlns="%s"><Parts/></FlgNet></NetworkSource>
        </SW.Blocks.CompileUnit>
        <Interface xmlns="%s"/>
      </SW.Blocks.FC>
    </Document>""" % (FLGNET_V5, IFACE_V5)
    root = ET.fromstring(xml)
    info = xmlio.detect([root])
    assert info["tia_version"] == "V19", info
    assert info["namespaces"]["FlgNet"] == "v5", info
    assert info["namespaces"]["Interface"] == "v5", info
    assert info["unknown"] == [], info


def test_detect_flags_future_version():
    xml = '<Document><Engineering version="V21"/><FlgNet xmlns="%s"/></Document>' % (
        "http://www.siemens.com/automation/Openness/SW/NetworkSource/FlgNet/v9"
    )
    info = xmlio.detect([ET.fromstring(xml)])
    assert info["unknown"] == ["FlgNet/v9"], info
    assert xmlio.check_namespaces(info["namespaces"]) == ["UNKNOWN_NS:FlgNet/v9"]


def test_localized_text_both_forms():
    # 形态 A：MultilingualTextItem + Culture/Text
    a = ET.fromstring(
        """<MultilingualText><ObjectList><MultilingualTextItem>
             <AttributeList><Culture>en-US</Culture><Text>hello</Text></AttributeList>
           </MultilingualTextItem><MultilingualTextItem>
             <AttributeList><Culture>zh-CN</Culture><Text>你好</Text></AttributeList>
           </MultilingualTextItem></ObjectList></MultilingualText>"""
    )
    assert xmlio.localized_text(a) == "你好"
    assert xmlio.localized_text(a, prefer=("en-US",)) == "hello"

    # 形态 B：MultiLanguageText Lang=...
    b = ET.fromstring(
        """<Comment><MultiLanguageText Lang="en-US">hi</MultiLanguageText>
                   <MultiLanguageText Lang="zh-CN">嗨</MultiLanguageText></Comment>"""
    )
    assert xmlio.localized_text(b) == "嗨"


def test_children_ignores_uri():
    xml = '<Root><A xmlns="%s"/><A xmlns="%s"/><B/></Root>' % (FLGNET_V4, FLGNET_V5)
    root = ET.fromstring(xml)
    # 两个不同版本的 A 都要被认出来（这正是 V17/V19 混合时的情形）
    assert len(xmlio.children(root, "A")) == 2
    assert len(xmlio.children(root)) == 3
    assert xmlio.first(root, "B") is not None


def test_bool_attr():
    e = ET.fromstring('<Step Init="true" Name="S1"/>')
    assert xmlio.bool_attr(e, "Init") is True
    assert xmlio.bool_attr(e, "Missing") is False
    assert xmlio.attr(e, "Name") == "S1"


def main() -> int:
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"PASS {t.__name__}")
        except AssertionError as exc:
            failed += 1
            print(f"FAIL {t.__name__}: {exc}")
    print(f"\n{len(tests) - failed}/{len(tests)} 通过")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
