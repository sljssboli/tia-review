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


def _run(standard=None, block=None, extra_blocks=(), project_info=None, **kw):
    blocks = [block or _opmode_block(**kw), _safety_block(), *extra_blocks]
    return N01OpmodeConfig().check(
        RuleContext(standard=standard or {}, blocks=blocks, project_info=project_info))


def _up_blocks(mode=1):
    names = ["00.+RF010_Main", "01.+RF010_Diag", "02.+RF010_Status", "90.+RF010_UserDefine"]
    return [SimpleNamespace(
        name=name, group_path=f"05.UserProgram\\OPMode{mode:02d}",
        networks=[SimpleNamespace(index=1, statements=[], facts={}, calls=["x"])])
        for name in names]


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


def test_expected_mode_count_error():
    f = _run(standard={"opmode_config": {"expected_mode_count": 2}})
    assert any(x.level == "error" and "模式数量 1 与确认标准 2" in x.message for x in f), \
        [x.message for x in f]


def test_project_info_expected_mode_count_overrides_standard():
    findings = _run(
        standard={"opmode_config": {"expected_mode_count": 1}},
        project_info={"opmodes": {"count": 2}})
    assert any(x.level == "error" and "模式数量 1 与确认标准 2" in x.message
              for x in findings), [x.message for x in findings]


def test_mode_structure_missing_group_error():
    f = _run(standard={"opmode_config": {
        "expected_mode_count": 1, "check_mode_structure": True}})
    assert any(x.level == "error" and "没有程序组" in x.message for x in f), \
        [x.message for x in f]


def test_mode_structure_ok():
    f = _run(standard={"opmode_config": {
        "expected_mode_count": 1, "check_mode_structure": True}},
        extra_blocks=_up_blocks(1))
    errs = [x.message for x in f if x.level == "error"]
    assert not any("程序组" in m or "缺少标准块" in m for m in errs), errs
    assert any("模式功能结构" in x.message for x in f)


def test_alarm_missing_warning_error():
    f = _run(standard={"opmode_config": {"check_alarm_completeness": True}})
    assert any(x.level == "error" and "警告文本项数量为 0" in x.message for x in f), \
        [x.message for x in f]


def test_alarm_duplicate_item_error():
    b = _opmode_block()
    b.networks.append(_net(6, [
        'InstAlarmOpmode01(plantIdentifier := WSTRING#\'OPMode01\', '
        'globalAlarmTextlistItem := 101);']))
    f = _run(standard={"opmode_config": {"check_alarm_completeness": True}}, block=b)
    msgs = [x.message for x in f if x.level == "error"]
    assert any("报警文本项编号重复" in m for m in msgs), msgs


if __name__ == "__main__":
    for k, v in sorted(globals().items()):
        if k.startswith("test_") and callable(v):
            v()
    print("N01 OK")
