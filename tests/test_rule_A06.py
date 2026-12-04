# -*- coding: utf-8 -*-
# A06 断言：安全设备系统块常量取值

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.A06_safety_pin_values import A06SafetyPinValues

STD = {"safety_pins": {"value_rules": {
    "ESTOP1": {"ACK_NEC": {"expect": "true"}},
    "SFDOOR": {"ACK_NEC": {"expect": "true"}, "OPEN_NEC": {"expect": "false"}},
    "MUT_P": {"ENABLE": {"expect": "true"}, "STOP": {"expect": "false"},
              "DISCTIM1": {"expect": "500ms"}, "DISCTIM2": {"expect": "500ms"}}},
    "fdi_module_channels": {
        "device": "SFDOOR",
        "independent_pins": ["IN1", "IN2"],
        "shared_channel_types": ["ET200SP"],
    }}}

STD_ZONE = {"safety_pins": {
    "value_rules": STD["safety_pins"]["value_rules"],
    "zone_scope": {
        "device": "SFDOOR",
        "zone_block_regex": r"^SafetyZone(\d{2})_In$",
        "zone_ref_pins": {"DIAG": r"InterfaceSafeToStnd\.SafetyZone(\d{2})"},
        "unique_pins": ["ACK", "IN1", "IN2"],
        "constant_pins": ["ACK_NEC", "OPEN_NEC"],
    },
}}


def _block(name, pin_values, zone="01"):
    pins = {p: {"source": v, "is_const": False} for p, v in pin_values.items()}
    facts = {"part_pins": {f"{name}#1": {"name": name, "instance": "#I1", "pins": pins}}}
    net = SimpleNamespace(index=1, facts=facts, calls=[], statements=[], unsupported_parts={})
    return SimpleNamespace(name=f"SafetyZone{zone}_In", group_path="02.SafeOB", networks=[net])


def _run(blocks, standard=None, project_info=None):
    return A06SafetyPinValues().check(
        RuleContext(standard=standard or STD, blocks=blocks, project_info=project_info))


def _warn(f):
    return [x for x in f if x.level == "warn"]


def test_metadata_complete():
    r = A06SafetyPinValues()
    assert r.id == "A06" and r.level == "warn"


def test_ok_when_values_follow_standard():
    blocks = [
        _block("ESTOP1", {"ACK_NEC": '"SafetyMainGlobal.true"'}),
        _block("SFDOOR", {"ACK_NEC": "TRUE", "OPEN_NEC": '"SafetyMainGlobal.false"'}),
        _block("MUT_P", {"ENABLE": "TRUE", "STOP": "FALSE",
                         "DISCTIM1": "T#500MS", "DISCTIM2": "T#500ms"}),
    ]
    f = _run(blocks)
    assert not _warn(f), [x.message for x in _warn(f)]
    assert any("符合 7 个" in x.message for x in f)


def test_warn_when_ack_nec_false():
    msgs = [x.message for x in _warn(_run([_block("ESTOP1", {"ACK_NEC": "FALSE"})]))]
    assert any("ACK_NEC" in m and "应为 1" in m for m in msgs), msgs


def test_warn_when_disctim_not_500ms():
    msgs = [x.message for x in _warn(_run([_block("MUT_P", {"DISCTIM1": "T#300MS"})]))]
    assert any("DISCTIM1" in m for m in msgs), msgs


def test_warn_when_variable_cannot_judge():
    msgs = [x.message for x in _warn(_run([_block("MUT_P", {"ENABLE": '"SomeVar"'})]))]
    assert any("无法判定" in m for m in msgs), msgs


def test_zone_diag_cross_zone_warn():
    b = _block("SFDOOR", {
        "DIAG": '"InterfaceSafeToStnd.SafetyZone02Diag.X"',
        "ACK_NEC": "TRUE", "OPEN_NEC": "FALSE"}, zone="01")
    msgs = [x.message for x in _warn(_run([b], STD_ZONE))]
    assert any("指向 Zone02" in m and "Zone01" in m for m in msgs), msgs


def test_zone_ack_cross_zone_warn():
    blocks = [
        _block("SFDOOR", {"ACK": '"ResetShared"', "DIAG": '"InterfaceSafeToStnd.SafetyZone01Diag.X"',
                          "ACK_NEC": "TRUE", "OPEN_NEC": "FALSE"}, zone="01"),
        _block("SFDOOR", {"ACK": '"ResetShared"', "DIAG": '"InterfaceSafeToStnd.SafetyZone02Diag.X"',
                          "ACK_NEC": "TRUE", "OPEN_NEC": "FALSE"}, zone="02"),
    ]
    msgs = [x.message for x in _warn(_run(blocks, STD_ZONE))]
    assert any("跨区复用" in m or "多个区复用" in m for m in msgs), msgs


def test_zone_constant_mismatch_warn():
    blocks = [
        _block("SFDOOR", {"ACK_NEC": "TRUE", "OPEN_NEC": "FALSE"}, zone="01"),
        _block("SFDOOR", {"ACK_NEC": "FALSE", "OPEN_NEC": "FALSE"}, zone="02"),
    ]
    msgs = [x.message for x in _warn(_run(blocks, STD_ZONE))]
    assert any("取值不一致" in m for m in msgs), msgs


def test_zone_ok():
    blocks = [
        _block("SFDOOR", {
            "ACK": '"Reset1"', "IN1": '"Ch1"', "IN2": '"Ch1"',
            "DIAG": '"InterfaceSafeToStnd.SafetyZone01Diag.X"',
            "ACK_NEC": "TRUE", "OPEN_NEC": "FALSE"}, zone="01"),
        _block("SFDOOR", {
            "ACK": '"Reset2"', "IN1": '"Ch2"', "IN2": '"Ch2"',
            "DIAG": '"InterfaceSafeToStnd.SafetyZone02Diag.X"',
            "ACK_NEC": "TRUE", "OPEN_NEC": "FALSE"}, zone="02"),
    ]
    f = _run(blocks, STD_ZONE)
    zone_warns = [x.message for x in _warn(f) if "Zone" in x.message or "跨区" in x.message]
    assert not zone_warns, zone_warns
    assert any("安全门区维度" in x.message for x in f)


def test_project_info_non_et200sp_requires_independent_fdi_channels():
    block = _block("SFDOOR", {"IN1": '"DoorInput"', "IN2": '"DoorInput"'})
    info = {"fdi_module": {"type": "ET200S"}}
    findings = _run([block], project_info=info)
    assert any(x.level == "error" and "IN1/IN2 接入同一信号" in x.message
               for x in findings), [x.message for x in findings]


def test_project_info_et200sp_allows_shared_diagnostic_channels():
    block = _block("SFDOOR", {"IN1": '"DoorInput"', "IN2": '"DoorInput"'})
    info = {"fdi_module": {"type": "ET200SP"}}
    findings = _run([block], project_info=info)
    assert not any(x.level == "error" and "IN1/IN2 接入同一信号" in x.message
                   for x in findings), [x.message for x in findings]


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn()
        print("  ok  " + fn.__name__)
    print("A06: %d 条断言全部通过" % len(fns))
