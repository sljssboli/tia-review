# -*- coding: utf-8 -*-
# Graph 动作 / 监控条件断言：
#   * Action 文本在 Token/@Text 属性上（曾用 xmlio.text 读成空 → 403 步全“无动作”）
#   * SvCoil / IlCoil 只接电源轨 → 条件应渲染为 TRUE（G03 的“恒 TRUE”输入）
#   * 空 Action 不得占位成动作

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.parse.graph import parse_graph

NS = "http://www.siemens.com/automation/Openness/SW/NetworkSource/Graph/v5"

GRAPH_XML = f"""<Graph xmlns="{NS}">
  <Step Number="6" Init="false" Name="牵引去切换">
    <Actions>
      <Action Qualifier="N">
        <Token Text="&quot;00.+RF010_FLMainDB&quot;.graph.MKG_Action.GoTZ2" />
        <Token Text="&#xA;" />
      </Action>
      <Action />
    </Actions>
    <Supervisions>
      <Supervision ProgrammingLanguage="LAD">
        <FlgNet>
          <Parts><Part Name="SvCoil" UId="21" /></Parts>
          <Wires><Wire UId="22"><Powerrail /><NameCon UId="21" Name="in" /></Wire></Wires>
        </FlgNet>
      </Supervision>
    </Supervisions>
    <Interlocks>
      <Interlock ProgrammingLanguage="LAD">
        <FlgNet>
          <Parts><Part Name="IlCoil" UId="31" /></Parts>
          <Wires><Wire UId="32"><Powerrail /><NameCon UId="31" Name="in" /></Wire></Wires>
        </FlgNet>
      </Interlock>
    </Interlocks>
  </Step>
  <Step Number="7" Init="false" Name="空动作步">
    <Actions><Action /></Actions>
  </Step>
</Graph>"""


def _graph():
    return parse_graph(ET.fromstring(GRAPH_XML))


def test_action_text_from_attribute():
    g = _graph()
    step = g.steps[0]
    assert len(step.actions) == 1, [a.text for a in step.actions]
    assert step.actions[0].text == '"00.+RF010_FLMainDB".graph.MKG_Action.GoTZ2'
    assert step.actions[0].qualifier == "N"


def test_empty_action_skipped():
    g = _graph()
    assert g.steps[1].actions == []


def test_svcoil_condition_rendered():
    g = _graph()
    assert g.steps[0].supervisions == ["TRUE"], g.steps[0].supervisions
    assert g.steps[0].interlocks == ["TRUE"], g.steps[0].interlocks
    # 空动作步没有监控/互锁，不得被补成 TRUE
    assert g.steps[1].supervisions == [] and g.steps[1].interlocks == []


def test_qualifier_event_interlock_kept():
    xml = f"""<Graph xmlns="{NS}"><Step Number="1">
      <Actions><Action Qualifier="S" Event="Set" Interlock="true">
        <Token Text="x" />
      </Action></Actions>
    </Step></Graph>"""
    a = parse_graph(ET.fromstring(xml)).steps[0].actions[0]
    assert (a.qualifier, a.event, a.interlock, a.text) == ("S", "Set", True, "x")


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("GRAPH-ACTIONS OK")
