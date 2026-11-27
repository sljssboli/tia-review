# -*- coding: utf-8 -*-
# LAD 连线语义：一只 Wire 是「同一电位的星形连接」，首点为源、其余为汇。
# 回归坑：旧实现按相邻点串链，把 POWER 下的并联支路渲染成串联，出现假的 AND 累积
# （典型：false:=alwaysFalse; true:=alwaysFalse AND alwaysTrue）。

import sys
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.parse import lad

NS = "http://www.siemens.com/automation/Openness/SW/NetworkSource/FlgNet/v5"


def _parse(body_parts, body_wires):
    xml = (f'<FlgNet xmlns="{NS}"><Parts>{body_parts}</Parts>'
           f"<Wires>{body_wires}</Wires></FlgNet>")
    return lad.parse_network(ET.fromstring(xml))


def _acc(uid, name):
    return (f'<Access Scope="GlobalVariable" UId="{uid}">'
            f'<Symbol><Component Name="{name}" /></Symbol></Access>')


def test_parallel_branches_are_not_series():
    """POWER 同时喂 3 个触点 → 3 条独立赋值，不得出现 a AND b 的假串联。"""
    parts = (_acc(21, "a") + _acc(22, "A") + _acc(23, "b") + _acc(24, "B")
             + _acc(25, "c") + _acc(26, "C")
             + '<Part Name="Contact" UId="31" /><Part Name="Coil" UId="32" />'
             + '<Part Name="Contact" UId="33" /><Part Name="Coil" UId="34" />'
             + '<Part Name="Contact" UId="35" /><Part Name="Coil" UId="36" />')
    wires = ('<Wire UId="41"><Powerrail /><NameCon UId="31" Name="in" />'
             '<NameCon UId="33" Name="in" /><NameCon UId="35" Name="in" /></Wire>'
             '<Wire UId="42"><IdentCon UId="21" /><NameCon UId="31" Name="operand" /></Wire>'
             '<Wire UId="43"><NameCon UId="31" Name="out" /><NameCon UId="32" Name="in" /></Wire>'
             '<Wire UId="44"><IdentCon UId="22" /><NameCon UId="32" Name="operand" /></Wire>'
             '<Wire UId="45"><IdentCon UId="23" /><NameCon UId="33" Name="operand" /></Wire>'
             '<Wire UId="46"><NameCon UId="33" Name="out" /><NameCon UId="34" Name="in" /></Wire>'
             '<Wire UId="47"><IdentCon UId="24" /><NameCon UId="34" Name="operand" /></Wire>'
             '<Wire UId="48"><IdentCon UId="25" /><NameCon UId="35" Name="operand" /></Wire>'
             '<Wire UId="49"><NameCon UId="35" Name="out" /><NameCon UId="36" Name="in" /></Wire>'
             '<Wire UId="50"><IdentCon UId="26" /><NameCon UId="36" Name="operand" /></Wire>')
    net = _parse(parts, wires)
    assert net.statements == ['"A" := "a";', '"B" := "b";', '"C" := "c";'], net.statements
    assert not net.unsupported_parts


def test_series_contacts_still_combine():
    """两只触点用两条独立 Wire 串起来 → 仍是 A := a AND b。"""
    parts = (_acc(21, "a") + _acc(22, "b") + _acc(23, "A")
             + '<Part Name="Contact" UId="31" /><Part Name="Contact" UId="32" />'
             + '<Part Name="Coil" UId="33" />')
    wires = ('<Wire UId="41"><Powerrail /><NameCon UId="31" Name="in" /></Wire>'
             '<Wire UId="42"><IdentCon UId="21" /><NameCon UId="31" Name="operand" /></Wire>'
             '<Wire UId="43"><NameCon UId="31" Name="out" /><NameCon UId="32" Name="in" /></Wire>'
             '<Wire UId="44"><IdentCon UId="22" /><NameCon UId="32" Name="operand" /></Wire>'
             '<Wire UId="45"><NameCon UId="32" Name="out" /><NameCon UId="33" Name="in" /></Wire>'
             '<Wire UId="46"><IdentCon UId="23" /><NameCon UId="33" Name="operand" /></Wire>')
    net = _parse(parts, wires)
    assert net.statements == ['"A" := "a" AND "b";'], net.statements


def test_call_output_wired_backwards():
    """Call 的输出参数连线是 PIN -> IdentCon，必须识别为对目标变量的写。"""
    parts = (_acc(21, "inSig") + _acc(22, "ack")
             + '<Call UId="31"><CallInfo Name="Reset" BlockType="FB">'
               '<Instance Scope="LocalVariable"><Component Name="inst" /></Instance>'
               '<Parameter Name="inp" Section="Input" Type="Bool" />'
               '<Parameter Name="out" Section="Output" Type="Bool" />'
               "</CallInfo></Call>")
    wires = ('<Wire UId="41"><Powerrail /><NameCon UId="31" Name="en" /></Wire>'
             '<Wire UId="42"><IdentCon UId="21" /><NameCon UId="31" Name="inp" /></Wire>'
             '<Wire UId="43"><NameCon UId="31" Name="out" /><IdentCon UId="22" /></Wire>')
    net = _parse(parts, wires)
    assert net.statements == ['#inst(inp := "inSig", out => "ack");'], net.statements
    assert [w.text for w in net.writes] == ['"ack"']


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("OK")
