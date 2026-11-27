# -*- coding: utf-8 -*-
# N01 断言：04.OpmodesConfig 模式/面板/安全/DryRun 一致性

import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext
from tia_review.rules.impl.N01_opmode_config import N01OpmodeConfig

FB = ('LSicar_Opmode(opmodeNo := {no}, startUpDelayTime := 30, '
      'structOpmode := "OpmodePanel.opmode[{m}]", '
      '1stPanel := "OpmodePanel.panelHmi[1].exchangeOpmode", '
      '2ndPanel := "OpmodePanel.panelHmi[2].exchangeOpmode", '
      '3rdPanel := "OpmodePanel.panelHmi[0].exchangeOpmode");')
SB = ('"OpmodePanel.startButtonOpmode[1]" := NOT (NOT "OpmodePanel.panelHmi[1].exchangeOpmode.internalInputWord" '
      'AND NOT "OpmodePanel.panelHmi[{extra}].exchangeOpmode.internalInputWord");')
PANEL = ('LQrcar_PanelHmiExt(numberPanelHmi := {no}, typeOfPanelHmi := TYPE_HMI_EXTERNAL, '
         'estopButton := "InterfaceSafeToStnd.SafetyZone01Diag.Estop_HMI01_Diag", '
         'allPermOk := "InterfaceSafeToStnd.SafetyZone01.safety.allPermOk", '
         'structPanelHmi := "OpmodePanel.panelHmi[1]", initOpmodePanel := "X");')


def _net(i, stmts):
    return SimpleNamespace(index=i, statements=stmts, facts={}, calls=[])


def _opmode_block(sb_extra=2, fb_no="1", panel_no="1", dry_override=False):
    nets = [
        _net(1, [FB.format(no=fb_no, m=1)]),
        _net(2, [SB.format(extra=sb_extra)]),
        _net(3, [PANEL.format(no=panel_no)]),
        _net(4, ['InstAlarmOpmode01(plantIdentifier := WSTRING#\'OPMode01\', globalAlarmTextlistItem := 101, alarmTrigger3 := NOT "UserTags.feedbackControlOn");']),
        _net(5, ['"00.+RF020MainDB.DryRunInterlock" := NOT "RF020_VU01_PX01" AND NOT "RF020_VU01_PX02";']),
    ]
    if dry_override:
        nets.append(_net(6, ['"00.+RF020MainDB.DryRunInterlock" := NOT "RF020_VU02_PX01";']))
    return SimpleNamespace(name="00.+CallOpmodePanel",
                           group_path="04.OpmodesConfig（模式配置）", networks=nets)


def _safety_block():
    q = '"SafetyZone01.Estop_HMI01.Q"'
    return SimpleNamespace(name="SafetyZone01_In", group_path="02.SafeOB\\SafetyZone01",
                           networks=[SimpleNamespace(index=1, statements=[], facts={
                               "part_pins": {"ESTOP1#1": {
                                   "name": "ESTOP1", "instance": "#Estop_HMI01",
                                   "pins": {"Q": {"source": q}}}}}, calls=[])])


def _run(**kw):
    blocks = [_opmode_block(**kw), _safety_block()]
    return N01OpmodeConfig().check(RuleContext(standard={}, blocks=blocks))


def test_metadata():
    r = N01OpmodeConfig()
    assert r.id == "N01" and r.category == "模式区配置" and r.status == "enabled"


def test_ok():
    f = _run()
    assert not [x for x in f if x.level in ("warn", "error")], [x.message for x in f]
    assert any("识别模式 1 个" in x.message for x in f)


def test_true_equals_one_ok():
    f = _run(fb_no="TRUE")
    assert not [x for x in f if x.level in ("warn", "error")], [x.message for x in f]


def test_panel_number_mismatch_error():
    f = _run(panel_no="2")
    assert any(x.level == "error" and "面板号与结构下标" in x.message for x in f)


def test_start_button_panel_mismatch_error():
    f = _run(sb_extra=3)
    msgs = [x.message for x in _run(sb_extra=3) if x.level == "error"]
    assert any("启动面板集合" in m for m in msgs), msgs


def test_dryrun_override_error():
    f = _run(dry_override=True)
    msgs = [x.message for x in f if x.level == "error"]
    assert any("DryRun" in m and "覆盖" in m for m in msgs), msgs


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("N01 OK")
