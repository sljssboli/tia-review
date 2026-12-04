"""N01 模式区配置（04.OpmodesConfig）一致性。

QRSICAR 的模式区配置是“模板壳 + 人工填表”，最容易出错的是编号/面板/安全区/
DryRun 互锁的对应关系。本规则检查：

  1. 模式号：`LSicar_Opmode` 的 `opmodeNo` 必须等于 `structOpmode` 的下标；
     `TRUE`/`FALSE` 与 `1`/`0` 等价（SICAR 首实例常用 BOOL 常量）；
  2. 面板号：`LQrcar_PanelHmiExt` 的 `numberPanelHmi` 必须等于 `panelHmi[N]` 的 N，
     且所有面板号唯一；
  3. 启动按钮：`startButtonOpmode[N]` 引用的面板集合必须等于该模式 `1st..16thPanel`
     的非零面板集合；不一致即 error（该面板启动不生效，或非本模式面板会误启动）；
  4. 安全映射：面板的 `estopButton` 必须指向该急停实例所在的安全区；
     非 false 的 `allPermOk` 也必须指向同一安全区；
  5. 报警/警告：`plantIdentifier` 与模式号一致，文本列表项按 100+m / 150+m 连续；
  6. DryRun：同一个 `*DryRunInterlock` 被多个网络赋值时，可选检查后续网络是否自引用
     （`check_dryrun_overwrite`，默认关闭；VU01/VU02 互为备用时最后一段覆盖是有意的）；
  7. 模式数量：`expected_mode_count`（RF-PLC19=10）必须与实际模式数一致；
  8. 模式功能结构：每个模式在 `05.UserProgram\\OPModeNN` 下必须有程序组，
     且含 `00._Main / 01._Diag / 02._Status / 90._UserDefine`；四类功能信号名未确认，
     只做结构检查并输出 info，不伪造“功能完整”；
  9. 报警完整性：每模式 100+m/150+m 各一项；报警/警告项编号与 `plantIdentifier` 唯一；
     文本内容不在 PLC 导出中，文本唯一性待 HMI 文本列表（只输出 info，不静默）。
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict

from ..base import Rule, RuleContext
from ...ir import Finding


class N01OpmodeConfig(Rule):
    id = "N01"
    title = "模式区配置：模式数量/面板/安全/报警完整性与 DryRun 一致性"
    level = "error"
    checkpoints = [30, 31, 32]
    basis = "评审表 30/31/32：模式数量与功能结构、面板映射、安全区映射、报警完备性、DryRun 自引用累加"
    author = "lead"
    status = "enabled"
    category = "模式区配置"
    requires = ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        cfg = ctx.standard.get("opmode_config") or {}
        mode_fb = cfg.get("mode_fb") or "LSicar_Opmode"
        panel_fb = cfg.get("panel_fb") or "LQrcar_PanelHmiExt"
        dry_key = cfg.get("dryrun_key") or "DryRunInterlock"
        alarm_base = int(cfg.get("alarm_base") or 100)
        warn_base = int(cfg.get("warn_base") or 150)
        expected_count = int(cfg.get("expected_mode_count") or 0)
        expected_source = "standards/opmode_config.json 的 expected_mode_count"
        if ctx.project_info:
            expected_count = int(ctx.project_info["opmodes"]["count"])
            expected_source = "工程师确认的 project-info.opmodes.count"
        check_structure = bool(cfg.get("check_mode_structure", False))
        check_alarm = bool(cfg.get("check_alarm_completeness", False))
        panel_diag_rx = cfg.get("panel_diag_regex") or r'InterfaceSafeToStnd\.SafetyZone(\d{2})Diag\.(.+)_Diag$'

        target = None
        for blk in ctx.blocks:
            if (getattr(blk, "group_path", "") or "").startswith("04.OpmodesConfig"):
                target = blk
                break
        if target is None:
            return [self.finding("全工程", "未找到 04.OpmodesConfig 块组，模式区配置无法判定",
                                 level="error")]

        stmts: list[tuple[int, str]] = []
        for net in getattr(target, "networks", []) or []:
            for st in getattr(net, "statements", []) or []:
                stmts.append((getattr(net, "index", 0), st or ""))

        out: list[Finding] = []
        bname = getattr(target, "name", "04.OpmodesConfig")
        modes = self._modes(stmts, mode_fb)
        if not modes:
            return [self.finding(bname, "未识别到 LSicar_Opmode 调用，模式区配置无法判定",
                                 level="error")]

        # 1/3. 模式编号 + 启动按钮面板集合
        nums = sorted(modes)
        miss = [n for n in range(1, nums[-1] + 1) if n not in modes]
        if nums[0] != 1 or miss:
            out.append(self.finding(
                bname, f"模式编号不连续：{nums}；缺少 {miss}", level="error"))
        if expected_count and len(modes) != expected_count:
            out.append(self.finding(
                bname, f"模式数量 {len(modes)} 与确认标准 {expected_count} 不一致",
                level="error", evidence=expected_source))
        for m, info in sorted(modes.items()):
            raw = info["opmodeNo"]
            val = self._num(raw)
            if val != m:
                out.append(self.finding(
                    bname, f"模式 {m:02d} 的 opmodeNo 写成 `{raw}`（应为 {m}）",
                    level="error", network=info["net"],
                    evidence="LSicar_Opmode(opmodeNo := ...)"))
            sb = self._start_panels(stmts, m)
            if sb is not None and sb != set(info["panels"]):
                miss = sorted(set(info["panels"]) - sb)
                extra = sorted(sb - set(info["panels"]))
                out.append(self.finding(
                    bname,
                    f"模式 {m:02d} 的启动面板集合与模式面板集合不一致："
                    f"startButtonOpmode={sorted(sb)}，模式面板={sorted(info['panels'])}；"
                    f"缺少 {miss or '无'}，多出 {extra or '无'}",
                    level="error", network=info["net"],
                    evidence="两个集合必须一致：模式面板的启动按钮都应计入该模式"))
        out.append(self.finding(
            bname, f"识别模式 {len(modes)} 个：{', '.join(f'{m:02d}' for m in sorted(modes))}",
            level="info"))
        if check_structure:
            out.extend(self._mode_structure(ctx, modes, bname))

        # 2/4. 面板调用
        panels, panel_err = self._panels(stmts, panel_fb)
        for p in panels:
            if p["number"] != p["struct"]:
                out.append(self.finding(
                    bname,
                    f"面板号与结构下标不一致：numberPanelHmi=`{p['number']}`，"
                    f"structPanelHmi=panelHmi[{p['struct']}]",
                    level="error", network=p["net"]))
        estop_zone = self._estop_zones(ctx)
        for p in panels:
            dm = re.match(panel_diag_rx, p["estop"])
            if not dm:
                out.append(self.finding(
                    bname, f"面板急停诊断格式异常：{p['estop']}", level="error", network=p["net"]))
                continue
            zone, member = dm.group(1), dm.group(2)
            real = estop_zone.get(member)
            if real is None:
                out.append(self.finding(
                    bname, f"面板急停 `{member}` 在安全程序中找不到对应实例",
                    level="error", network=p["net"], evidence=p["estop"]))
            elif real != zone:
                out.append(self.finding(
                    bname,
                    f"面板急停 `{member}` 指向 Zone{zone}，但安全程序实例在 Zone{real}",
                    level="error", network=p["net"], evidence=p["estop"]))
            ap = re.match(r'"InterfaceSafeToStnd\.SafetyZone(\d{2})\.safety\.allPermOk"', p["allPermOk"])
            if ap and ap.group(1) != zone:
                out.append(self.finding(
                    bname,
                    f"面板 allPermOk 指向 Zone{ap.group(1)}，与急停所在 Zone{zone} 不一致",
                    level="error", network=p["net"], evidence=p["allPermOk"]))
        uniq = len({str(p["number"]) for p in panels})
        out.append(self.finding(
            bname, f"识别面板 {len(panels)} 个（唯一编号 {uniq} 个）", level="info"))
        if panel_err:
            out.append(self.finding(bname, panel_err, level="error"))

        # 5. 报警/警告
        alarm_items, warn_items = [], []
        for net, st in stmts:
            m = re.search(r"plantIdentifier := WSTRING#'(OPMode(\d+))'", st)
            it = re.search(r"globalAlarmTextlistItem := (\d+)", st)
            if not m or not it:
                continue
            item = int(it.group(1))
            rec = (int(m.group(2)), item, net, m.group(1))
            if 100 <= item < warn_base:
                alarm_items.append(rec)
            else:
                warn_items.append(rec)
        for label, items, base in (("报警", alarm_items, alarm_base),
                                   ("警告", warn_items, warn_base)):
            for mode, item, net, _plant in items:
                if item != base + mode:
                    out.append(self.finding(
                        bname, f"模式 {mode:02d} 的{label}文本项 {item} 不等于 {base + mode}",
                        level="error", network=net))
        # plantIdentifier 的 OPModeNN 必须与实例名 InstAlarm/WarnOpmodeNN 的模式号一致
        for net, st in stmts:
            pm = re.search(r"plantIdentifier := WSTRING#'OPMode(\d+)'", st)
            im = re.search(r"Inst(?:Alarm|Warn)Opmode(\d+)", st)
            if pm and im and int(pm.group(1)) != int(im.group(1)):
                out.append(self.finding(
                    bname,
                    f"plantIdentifier OPMode{pm.group(1)} 与实例 Opmode{im.group(1)} 不一致",
                    level="error", network=net))
        out.append(self.finding(
            bname, f"报警文本项 {len(alarm_items)} 个、警告文本项 {len(warn_items)} 个",
            level="info"))
        if check_alarm:
            out.extend(self._alarm_completeness(modes, alarm_items, warn_items, cfg, bname))

        # 6. DryRun 覆盖（项目口径可关闭：VU01/VU02 可能互为备用，最后一段有意覆盖）
        if cfg.get("check_dryrun_overwrite", True):
            out.extend(self._dryrun(stmts, dry_key, bname))
        else:
            out.append(self.finding(
                bname, "DryRun 覆盖检查按项目口径关闭（standards/opmode_config.json）",
                level="info"))

        return out

    # ---------------- helpers ----------------
    def _mode_structure(self, ctx, modes, bname) -> list[Finding]:
        user_cfg = ctx.standard.get("user_program") or {}
        root = user_cfg.get("root") or "05.UserProgram"
        required = user_cfg.get("required") or {
            "00": "_Main", "01": "_Diag", "02": "_Status", "90": "_UserDefine"}
        groups: dict[int, list] = defaultdict(list)
        for blk in getattr(ctx, "blocks", []) or []:
            group = getattr(blk, "group_path", "") or ""
            if not group.startswith(root):
                continue
            m = re.search(r"OPMode(\d{2})", group)
            if m:
                groups[int(m.group(1))].append(blk)

        out: list[Finding] = []
        total_blocks = total_calls = 0
        for mode in sorted(modes):
            bs = groups.get(mode, [])
            if not bs:
                out.append(self.finding(
                    bname, f"模式 {mode:02d} 在 {root} 下没有程序组",
                    level="error", evidence="模式配置存在，但用户程序组缺失"))
                continue
            total_blocks += len(bs)
            calls = sum(len(getattr(net, "calls", []) or [])
                        for b in bs for net in getattr(b, "networks", []) or [])
            total_calls += calls
            missing = [f"{p}{s}" for p, s in required.items()
                       if not any((getattr(b, "name", "") or "").startswith(p)
                                  and (getattr(b, "name", "") or "").endswith(s)
                                  for b in bs)]
            if missing:
                out.append(self.finding(
                    bname, f"模式 {mode:02d} 程序组缺少标准块：" + "、".join(missing),
                    level="error", evidence=f"用户程序组 {root}\\OPMode{mode:02d}"))
            if calls == 0:
                out.append(self.finding(
                    bname, f"模式 {mode:02d} 程序组没有任何调用", level="warn",
                    evidence="模式功能可能只是空壳"))
        out.append(self.finding(
            bname,
            f"模式功能结构：{len(modes)} 个模式、{total_blocks} 个块、{total_calls} 个调用；"
            "启动/复位/停止/DryRun 四类功能未给信号名，只做结构检查",
            level="info"))
        return out

    def _alarm_completeness(self, modes, alarm_items, warn_items, cfg, bname) -> list[Finding]:
        out: list[Finding] = []
        for mode in sorted(modes):
            a = [x for x in alarm_items if x[0] == mode]
            w = [x for x in warn_items if x[0] == mode]
            if len(a) != 1:
                out.append(self.finding(
                    bname, f"模式 {mode:02d} 的报警文本项数量为 {len(a)}，应为 1",
                    level="error", evidence="100+m 段每模式一项"))
            if len(w) != 1:
                out.append(self.finding(
                    bname, f"模式 {mode:02d} 的警告文本项数量为 {len(w)}，应为 1",
                    level="error", evidence="150+m 段每模式一项"))
        for label, items in (("报警", alarm_items), ("警告", warn_items)):
            nums = [x[1] for x in items]
            dup = sorted(n for n, c in Counter(nums).items() if c > 1)
            if dup:
                out.append(self.finding(
                    bname, f"{label}文本项编号重复：{dup}", level="error",
                    evidence="每模式必须有唯一编号"))
            plants = [x[3] for x in items]
            dup_p = sorted(p for p, c in Counter(plants).items() if c > 1)
            if dup_p:
                out.append(self.finding(
                    bname, f"{label} plantIdentifier 重复：{dup_p}", level="error",
                    evidence="OPModeNN 必须与模式一一对应"))
        if cfg.get("alarm_text_unique", True):
            out.append(self.finding(
                bname, "报警文本内容不在 PLC 导出中：当前只查编号/plantIdentifier 唯一，"
                       "文本唯一性待 HMI 文本列表", level="info"))
        return out

    @staticmethod
    def _modes(stmts, mode_fb):
        modes = {}
        for net, st in stmts:
            if f"{mode_fb}(" not in st:
                continue
            m = re.search(r'structOpmode := "OpmodePanel\.opmode\[(\d+)\]"', st)
            if not m:
                continue
            no = re.search(r"opmodeNo := ([^,]+)", st)
            panels = {int(x) for x in re.findall(r"panelHmi\[(\d+)\]\.exchangeOpmode", st)
                      if x != "0"}
            modes[int(m.group(1))] = {
                "net": net, "opmodeNo": no.group(1).strip() if no else "?",
                "panels": panels}
        return modes

    @staticmethod
    def _start_panels(stmts, mode):
        rx = re.compile(rf'"OpmodePanel\.startButtonOpmode\[{mode}\]" := (.*);')
        for _, st in stmts:
            m = rx.match(st)
            if m:
                return {int(x) for x in re.findall(r"panelHmi\[(\d+)\]", m.group(1))}
        return None

    def _panels(self, stmts, panel_fb):
        panels, err = [], ""
        for net, st in stmts:
            if not st.startswith(f"{panel_fb}("):
                continue
            no = re.search(r"numberPanelHmi := ([^,]+)", st)
            sm = re.search(r'structPanelHmi := "OpmodePanel\.panelHmi\[(\d+)\]"', st)
            es = re.search(r'estopButton := "([^"]+)"', st)
            ap = re.search(r'allPermOk := ("[^"]+"|false|FALSE|true|TRUE)', st)
            if not (no and sm and es):
                err = "面板调用缺少 numberPanelHmi/structPanelHmi/estopButton"
                continue
            raw = no.group(1).strip()
            num = self._num(raw)
            panels.append({"net": net, "number": num if num is not None else raw,
                           "struct": int(sm.group(1)),
                           "estop": es.group(1), "allPermOk": ap.group(1) if ap else "false"})
        return panels, err

    @staticmethod
    def _num(raw):
        """TRUE/FALSE 与 1/0 等价（SICAR 模板首实例常用 BOOL 常量）。"""
        s = str(raw).strip().upper()
        if s == "TRUE":
            return 1
        if s == "FALSE":
            return 0
        try:
            return int(s)
        except ValueError:
            return None

    @staticmethod
    def _estop_zones(ctx):
        zones = {}
        for blk in ctx.blocks:
            m = re.match(r"SafetyZone(\d{2})_In$", getattr(blk, "name", "") or "")
            if not m:
                continue
            zone = m.group(1)
            for net in getattr(blk, "networks", []) or []:
                for part in ((getattr(net, "facts", {}) or {}).get("part_pins") or {}).values():
                    q = (part.get("pins", {}).get("Q") or {}).get("source") or ""
                    qm = re.match(r'"SafetyZone\d{2}\.(.+?)\.Q"$', q)
                    if qm:
                        zones[qm.group(1)] = zone
        return zones

    def _dryrun(self, stmts, key, bname):
        out: list[Finding] = []
        by_target: dict[str, list[tuple[int, str]]] = defaultdict(list)
        for net, st in stmts:
            m = re.match(r'"([^"]+)"\s*:=\s*(.*);$', st)
            if m and key in m.group(1):
                by_target[m.group(1)].append((net, m.group(2)))
        for target, assigns in by_target.items():
            nets = sorted({n for n, _ in assigns})
            if len(nets) < 2:
                continue
            short = target.split(".")[-1]
            for net in nets[1:]:
                first = next(rhs for n, rhs in assigns if n == net)
                if short not in first and target not in first:
                    out.append(self.finding(
                        bname,
                        f"DryRun 互锁 `{target}` 在 N{nets[0]} 建立后，N{net} 第一句未自引用，"
                        f"前序传感器结果被覆盖",
                        level="error", network=net,
                        evidence=first[:160]))
                    break
        if not out:
            out.append(self.finding(
                bname, "DryRun 互锁多网络赋值均自引用（通过）", level="info"))
        return out
