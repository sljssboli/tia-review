"use strict";

const byId = (id) => document.getElementById(id);
const state = {
  frameworks: [],
  rules: [],
  projectInfoSaved: false,
  formReady: false,
  projectInfoPath: "",
  step: 1,
  tia: { jobId: null, timer: 0, env: null },
};
const DRAFT_KEY = "tia-review:draft";
const STEP_COUNT = 4;
const STATUS_LABELS = { enabled: "已启用", draft: "草稿", review: "评审中" };
const NUMBER_LABELS = {
  plcNumber: "PLC 编号", opmodeCount: "OPMODE 数量",
  countZones: "安全区数量", countStations: "工位数量", countRobots: "机器人数量",
  countDrivers: "驱动器数量", countValveIslands: "阀岛数量", countSensors: "传感器数量",
  countValvePieces: "阀片数量", countCylinders: "气缸数量", fdiChannels: "F-DI 通道数",
};

async function requestJson(url, options) {
  const response = await fetch(url, options);
  let payload = {};
  try {
    payload = await response.json();
  } catch {
    payload = {};
  }
  if (!response.ok) {
    const detail = payload.output ? `\n${payload.output}` : "";
    const errors = Array.isArray(payload.errors) ? `\n- ${payload.errors.join("\n- ")}` : "";
    throw new Error((payload.error || `HTTP ${response.status}`) + errors + detail);
  }
  return payload;
}

function selectedFramework() {
  return state.frameworks.find((item) => item.id === byId("standardSelect").value);
}

function addOption(select, value, label) {
  const option = document.createElement("option");
  option.value = value;
  option.textContent = label;
  select.append(option);
}

function renderFrameworkSelects() {
  const standardSelect = byId("standardSelect");
  standardSelect.replaceChildren();
  for (const framework of state.frameworks) {
    addOption(standardSelect, framework.id, `${framework.label} (${framework.id})`);
  }
  standardSelect.value = state.frameworks.some((item) => item.id === "sicar")
    ? "sicar" : state.frameworks[0]?.id || "";
}

function setSelectOptions(select, categories, includeAll) {
  select.replaceChildren();
  if (includeAll) addOption(select, "", "全部分类");
  for (const category of categories) {
    addOption(select, category.name, `${category.name} (${category.count})`);
  }
}

function renderFrameworkDetails() {
  const framework = selectedFramework();
  if (!framework) return;
  const notice = byId("standardNotice");
  const isSicar = framework.id === "sicar";
  byId("projectWizard").hidden = !isSicar;
  byId("nonSicarNote").hidden = isSicar;
  if (isSicar) maybeShowDraft();
  else byId("draftBanner").hidden = true;
  byId("rulesStandardLabel").textContent = `${framework.label} (${framework.id})`;
  if (framework.id === "sicar") {
    notice.textContent =
      "当前 45 条规则基于 T1TP 现场 SICAR 标准，不是通用 PLC 规范。RF/UB profile 已验证；FE/MB/L3 仍是模板。";
    byId("confirmText").textContent =
      "我已确认本次工程采用 T1TP 现场 SICAR 标准，并核对了工程工艺段与检查范围。";
  } else {
    notice.textContent = framework.rule_count
      ? `${framework.label} 当前已配置 ${framework.rule_count} 条规则。请先确认本次工程采用该标准。`
      : `${framework.label} 已独立注册，但尚无正式分类和规则；此时不能运行 SICAR 规则。`;
    byId("confirmText").textContent =
      `我已确认本次工程采用 ${framework.label} 标准；若该框架尚无规则，检查仍会停止。`;
  }

  const profiles = byId("profileSelect");
  profiles.replaceChildren();
  addOption(profiles, "auto", "auto · 自动识别");
  addOption(profiles, "none", "none · 不覆盖 profile");
  for (const item of framework.profiles) {
    const stateLabel = item.status === "validated" ? "已验证" : "模板/待验证";
    addOption(profiles, item.id, `${item.label} · ${stateLabel}`);
  }
  setSelectOptions(byId("checkCategory"), framework.categories, true);
  setSelectOptions(byId("checkExcludeCategory"), framework.categories, true);
  setSelectOptions(byId("rulesCategory"), framework.categories, true);
  setSelectOptions(byId("rulesMdCategory"), framework.categories, true);
  setSelectOptions(byId("rulesMdExclude"), framework.categories, true);
  setSelectOptions(byId("newRuleCategory"), framework.categories, false);
  renderProfileConfirmation();
  byId("standardConfirmed").checked = false;
  state.step = 1;
  invalidateProjectInfo();
  loadRules();
}

function renderProfileConfirmation() {
  const framework = selectedFramework();
  if (!framework) return;
  const selected = framework.profiles.find((item) => item.id === byId("profileSelect").value);
  let text = framework.id === "sicar"
    ? "我已确认本次工程采用 T1TP 现场 SICAR 标准，并核对了工程工艺段与检查范围。"
    : `我已确认本次工程采用 ${framework.label} 标准；若该框架尚无规则，检查仍会停止。`;
  if (selected?.status === "template") {
    text = `我已知晓 ${selected.label} 是未实测模板，并确认仅按此模板试运行；结果不作为已验证合规结论。`;
  }
  byId("confirmText").textContent = text;
}

function updateCheckButton() {
  const framework = selectedFramework();
  const confirmed = byId("standardConfirmed").checked;
  const ready = Boolean(framework && framework.rule_count > 0);
  const projectReady = framework?.id !== "sicar" || state.projectInfoSaved;
  const unlocked = stepAccessible(4);
  byId("checkButton").disabled = !(confirmed && ready && projectReady && unlocked);
  byId("checkHint").textContent = !ready
    ? "所选标准尚无可运行规则。"
    : framework?.id === "sicar" && !projectReady
      ? "先完成工程信息对账并保存确认。"
      : !confirmed ? "先确认检查标准后才能运行。"
        : !unlocked ? "请先完成前面的步骤。" : "标准与项目信息均已确认，可以运行。";
}

function stepDone() {
  const framework = selectedFramework();
  const sicar = framework?.id === "sicar";
  const first = Boolean(framework) && byId("standardConfirmed").checked;
  const second = sicar ? state.formReady && first : first;
  const third = sicar ? state.projectInfoSaved && second : second;
  return { 1: first, 2: second, 3: third, 4: false };
}

function stepAccessible(step) {
  if (step === 1) return true;
  return Boolean(stepDone()[step - 1]);
}

function refreshSteps() {
  const done = stepDone();
  for (const link of document.querySelectorAll(".step-link")) {
    const step = Number(link.dataset.step);
    link.classList.toggle("is-active", step === state.step);
    link.classList.toggle("is-done", Boolean(done[step]));
    link.classList.toggle("is-locked", !stepAccessible(step));
    link.setAttribute("aria-current", step === state.step ? "step" : "false");
  }
  for (const card of document.querySelectorAll(".step-card")) {
    const step = Number(card.dataset.step);
    card.classList.toggle("is-active", step === state.step);
    card.classList.toggle("is-locked", !stepAccessible(step));
  }
  for (const status of document.querySelectorAll("[data-status-for]")) {
    const step = Number(status.dataset.statusFor);
    const text = step === state.step ? "进行中"
      : done[step] ? "已完成" : stepAccessible(step) ? "待完成" : "未解锁";
    status.textContent = text;
    status.className =
      `step-status ${step === state.step ? "is-current" : done[step] ? "is-done" : ""}`;
  }
  const doneCount = [1, 2, 3, 4].filter((step) => done[step]).length;
  const fill = byId("railBarFill");
  if (fill) fill.style.width = `${Math.max(8, (doneCount / STEP_COUNT) * 100)}%`;
  byId("stepProgress").textContent = `${Math.min(state.step, STEP_COUNT)} / ${STEP_COUNT}`;
  byId("step1Next").disabled = !done[1];
  byId("step2Next").disabled = !stepAccessible(2);
  byId("step3Next").disabled = !done[3];
  byId("saveProjectInfoButton").disabled = !byId("projectInfoConfirmed").checked;
  updateReconcileSummary();
  updateCheckButton();
}

function setStep(step) {
  if (!stepAccessible(step)) {
    showToast(`请先完成第 ${step - 1} 步`);
    return;
  }
  state.step = step;
  refreshSteps();
  const card = document.querySelector(`.step-card[data-step="${step}"]`);
  if (card) card.scrollIntoView({ block: "start", behavior: "smooth" });
}

let toastTimer = 0;
function showToast(message) {
  const toast = byId("stepToast");
  toast.textContent = message;
  toast.hidden = false;
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => { toast.hidden = true; }, 2600);
}

function invalidateProjectInfo() {
  state.projectInfoSaved = false;
  state.formReady = false;
  byId("projectInfoConfirmed").checked = false;
  byId("projectInfoStatus").textContent = "未确认";
  byId("projectInfoStatus").className = "status-pill";
  refreshSteps();
  scheduleDraftSave();
}

function updateReconcileSummary() {
  const box = byId("reconcileSummary");
  if (!box) return;
  let info;
  try {
    info = collectProjectInfo();
  } catch {
    info = null;
  }
  if (!info) {
    box.textContent = "工程信息尚未填写完整。";
    return;
  }
  const counts = info.counts;
  const rows = [
    ["PLC / 编号", `${info.plc.name || "—"} / ${info.plc.number ?? "—"}`],
    ["TIA 版本", info.plc.tia_version || "—"],
    ["导出目录", byId("exportDir").value.trim() || "—"],
    ["安全区 / 工位", `${counts.zones ?? 0} / ${counts.stations ?? 0}`],
    ["机器人 / 驱动器", `${counts.robots ?? 0} / ${counts.drivers ?? 0}`],
    ["阀岛 / 阀片", `${counts.valve_islands ?? 0} / ${counts.valve_pieces ?? 0}`],
    ["传感器 / 气缸", `${counts.sensors ?? 0} / ${counts.cylinders ?? 0}`],
  ];
  box.replaceChildren();
  const list = document.createElement("dl");
  for (const [label, value] of rows) {
    const term = document.createElement("dt");
    term.textContent = label;
    const detail = document.createElement("dd");
    detail.textContent = value;
    list.append(term, detail);
  }
  box.append(list);
}

function validateStep2() {
  if (!byId("exportDir").value.trim()) return "请在第 1 步填写 SimaticML 导出目录。";
  if (!byId("plcName").value.trim()) return "请填写 PLC / 工程名称。";
  if (!byId("plcNumber").value.trim()) return "请填写 PLC 编号。";
  for (const [id, label] of Object.entries(NUMBER_LABELS)) {
    const input = byId(id);
    if (!input) continue;
    const raw = input.value.trim();
    const valid = raw === "" || Number.isFinite(Number(raw));
    input.setAttribute("aria-invalid", valid ? "false" : "true");
    if (!valid) return `${label}不是有效数字。`;
  }
  try {
    collectProjectInfo();
  } catch (error) {
    return error.message;
  }
  return "";
}

function setupSubtabs() {
  for (const button of document.querySelectorAll(".subtab")) {
    button.addEventListener("click", () => {
      for (const item of document.querySelectorAll(".subtab")) {
        item.classList.toggle("is-active", item === button);
      }
      for (const panel of document.querySelectorAll(".subtab-panel")) {
        panel.classList.toggle("is-active", panel.dataset.subpanel === button.dataset.subtab);
      }
    });
  }
}

let draftTimer = 0;
function hasDraftContent(info) {
  if (!info?.plc) return false;
  return Boolean(
    info.plc.name || info.plc.number
    || info.devices?.length || info.zones?.length
    || info.stations?.length || info.io_points?.length,
  );
}

function saveDraft() {
  let info;
  try {
    info = collectProjectInfo();
  } catch {
    return;
  }
  try {
    if (!hasDraftContent(info)) return;
    localStorage.setItem(DRAFT_KEY, JSON.stringify({
      savedAt: Date.now(),
      path: byId("projectInfoPath").value,
      info,
    }));
  } catch {
    /* 本地存储不可用时忽略草稿 */
  }
}

function scheduleDraftSave() {
  window.clearTimeout(draftTimer);
  draftTimer = window.setTimeout(saveDraft, 800);
}

function readDraft() {
  try {
    const raw = localStorage.getItem(DRAFT_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function clearDraft() {
  try {
    localStorage.removeItem(DRAFT_KEY);
  } catch {
    /* 忽略 */
  }
}

function maybeShowDraft() {
  const draft = readDraft();
  byId("draftBanner").hidden = !draft?.info || !hasDraftContent(draft.info);
}

function restoreDraft() {
  const draft = readDraft();
  if (!draft?.info) return;
  fillProjectInfo(draft.info);
  byId("draftBanner").hidden = true;
  showToast("已恢复上次草稿，请核对后重新确认并保存。");
}

function discardDraft() {
  clearDraft();
  byId("draftBanner").hidden = true;
}

function numberValue(value) {
  const text = value.trim();
  if (text === "") return null;
  const parsed = Number(text);
  return Number.isFinite(parsed) ? parsed : null;
}

function splitValues(value) {
  return value.split(",").map((item) => item.trim()).filter(Boolean);
}

function addProjectRow(kind, values = {}) {
  const template = byId(`${kind}Template`);
  const row = template.content.firstElementChild.cloneNode(true);
  byId(`${kind}Rows`).append(row);
  row.querySelector(".remove-row").addEventListener("click", () => {
    row.remove();
    invalidateProjectInfo();
    if (kind === "device") scheduleDeviceTreeRefresh();
  });
  for (const input of row.querySelectorAll("[data-field], [data-count], [data-children]")) {
    const key = input.dataset.field || input.dataset.count || input.dataset.children;
    if (values[key] !== undefined && values[key] !== null) {
      input.value = Array.isArray(values[key]) ? values[key].join(",") : values[key];
    }
    input.addEventListener("input", invalidateProjectInfo);
    input.addEventListener("change", invalidateProjectInfo);
  }
  for (const checkbox of row.querySelectorAll("[data-safety-output]")) {
    checkbox.checked = (values.safety_outputs || []).includes(checkbox.dataset.safetyOutput);
    checkbox.addEventListener("change", invalidateProjectInfo);
  }
  const deviceType = row.querySelector('[data-field="type"]');
  if (deviceType) {
    const updateChildren = () => {
      for (const group of row.querySelectorAll("[data-child-counts]")) {
        group.hidden = group.dataset.childCounts !== deviceType.value;
      }
    };
    deviceType.addEventListener("change", updateChildren);
    updateChildren();
  }
  return row;
}

function collectRows(kind) {
  return [...byId(`${kind}Rows`).children];
}

const DEVICE_TYPE_LABELS = {
  robot: "机器人", driver: "驱动器", valve_island: "阀岛", sensor: "传感器",
  valve_piece: "阀片", cylinder: "气缸", conveyor: "输送/滚床", press: "压机",
  agv: "AGV/物流", scanner: "扫描仪", safety_door: "安全门",
  light_curtain: "光栅", push_button: "按钮", other: "其他",
};

function refreshDeviceTree() {
  const container = byId("deviceTree");
  if (!container) return;
  const devices = collectDevices().filter((device) => device.id);
  container.replaceChildren();
  if (!devices.length) {
    container.textContent = "添加设备后在此查看阀岛 → 阀片/传感器 → 气缸的链路。";
    return;
  }
  const byIdMap = new Map(devices.map((device) => [device.id, device]));
  const children = new Map();
  const roots = [];
  for (const device of devices) {
    if (device.parent && byIdMap.has(device.parent)) {
      if (!children.has(device.parent)) children.set(device.parent, []);
      children.get(device.parent).push(device);
    } else {
      roots.push(device);
    }
  }
  const order = { valve_island: 0, valve_piece: 1, sensor: 1, cylinder: 2 };
  const sortDevices = (list) => list.sort((a, b) =>
    (order[a.type] ?? 5) - (order[b.type] ?? 5) || a.id.localeCompare(b.id));
  sortDevices(roots);
  let rendered = 0;
  const render = (device, depth, seen) => {
    rendered += 1;
    const row = document.createElement("div");
    row.className = "tree-row";
    row.style.paddingLeft = `${depth * 18}px`;
    const label = document.createElement("strong");
    label.textContent = device.id;
    const kind = document.createElement("span");
    kind.className = "tree-kind";
    kind.textContent = DEVICE_TYPE_LABELS[device.type] || device.type || "未选类型";
    row.append(label, kind);
    row.classList.add(`tree-${device.type || "other"}`);
    if (device.parent && !byIdMap.has(device.parent)) {
      const warn = document.createElement("span");
      warn.className = "tree-warning";
      warn.textContent = `⚠ 父设备 ${device.parent} 未登记`;
      row.append(warn);
    }
    if (seen.has(device.id)) {
      const warn = document.createElement("span");
      warn.className = "tree-warning";
      warn.textContent = "⚠ 链路循环";
      row.append(warn);
      container.append(row);
      return;
    }
    container.append(row);
    const nextSeen = new Set(seen).add(device.id);
    for (const child of sortDevices([...(children.get(device.id) || [])])) {
      render(child, depth + 1, nextSeen);
    }
  };
  for (const root of roots) render(root, 0, new Set());
  if (rendered < devices.length) {
    const note = document.createElement("p");
    note.className = "tree-warning";
    note.textContent = `⚠ 有 ${devices.length - rendered} 个设备未接入链路（父子关系成环或父设备缺失）`;
    container.append(note);
  }
  const summary = document.createElement("p");
  summary.className = "tree-summary";
  summary.textContent =
    `设备 ${devices.length} 个：阀岛 ${devices.filter((d) => d.type === "valve_island").length}、`
    + `阀片 ${devices.filter((d) => d.type === "valve_piece").length}、`
    + `传感器 ${devices.filter((d) => d.type === "sensor").length}、`
    + `气缸 ${devices.filter((d) => d.type === "cylinder").length}`;
  container.append(summary);
}

let deviceTreeTimer = 0;
function scheduleDeviceTreeRefresh() {
  window.clearTimeout(deviceTreeTimer);
  deviceTreeTimer = window.setTimeout(refreshDeviceTree, 120);
}

function collectDevices() {
  return collectRows("device").map((row) => {
    const value = (name) => row.querySelector(`[data-field="${name}"]`).value.trim();
    const type = value("type");
    const expectedChildren = {};
    for (const group of row.querySelectorAll("[data-child-counts]")) {
      if (group.dataset.childCounts === type) {
        for (const input of group.querySelectorAll("[data-children]")) {
          expectedChildren[input.dataset.children] = numberValue(input.value);
        }
      }
    }
    return {
      id: value("id"),
      type,
      station: value("station"),
      zone: value("zone"),
      parent: value("parent"),
      block: value("block"),
      prodiag: value("prodiag"),
      hw_id: value("hw_id"),
      slot: numberValue(value("slot")),
      channel: value("channel"),
      safety_outputs: [...row.querySelectorAll("[data-safety-output]:checked")]
        .map((input) => input.dataset.safetyOutput),
      expected_children: expectedChildren,
    };
  });
}

function collectProjectInfo() {
  const devices = collectDevices();
  const zones = collectRows("zone").map((row) => {
    const value = (name) => row.querySelector(`[data-field="${name}"]`).value.trim();
    const id = value("id");
    return {
      id,
      name: value("name"),
      adjacent: splitValues(value("adjacent")),
      expected_device_count: numberValue(value("expected_device_count")),
      devices: devices.filter((device) => device.zone === id).map((device) => device.id),
    };
  });
  const stations = collectRows("station").map((row) => {
    const value = (name) => row.querySelector(`[data-field="${name}"]`).value.trim();
    const expectedCounts = {};
    for (const input of row.querySelectorAll("[data-count]")) {
      expectedCounts[input.dataset.count] = numberValue(input.value);
    }
    return {
      code: value("code"),
      zone: value("zone"),
      opmode: value("opmode"),
      block_base: numberValue(value("block_base")),
      aliases: splitValues(value("aliases")),
      kind: value("kind"),
      expected_counts: expectedCounts,
    };
  });
  const pnPairs = collectRows("pn").map((row) => {
    const value = (name) => row.querySelector(`[data-field="${name}"]`).value.trim();
    const toNumbers = (text) => splitValues(text).map((item) => Number(item));
    return {
      peer_plc: numberValue(value("peer_plc")),
      peer_name: value("peer_name"),
      recv_bytes: toNumbers(value("recv_bytes")),
      send_bytes: toNumbers(value("send_bytes")),
      dp_id: { recv: numberValue(value("dp_recv")), send: numberValue(value("dp_send")) },
    };
  });
  const ioPoints = collectRows("io").map((row) => {
    const value = (name) => row.querySelector(`[data-field="${name}"]`).value.trim();
    return {
      device: value("device"),
      direction: value("direction"),
      address: value("address"),
      signal: value("signal"),
      description: value("description"),
    };
  });
  const collisionZones = collectRows("collision").map((row) => {
    const value = (name) => row.querySelector(`[data-field="${name}"]`).value.trim();
    return {
      robot: value("robot"),
      zone: numberValue(value("zone")),
      peer_robot: value("peer_robot"),
      note: value("note"),
    };
  });
  let panels;
  try {
    panels = JSON.parse(byId("opmodePanels").value);
  } catch {
    throw new Error("OPMODE 面板清单不是有效 JSON 对象");
  }
  return {
    schema: 1,
    revision: 1,
    draft: false,
    confirmed_by: byId("engineerName").value.trim(),
    confirmed_at: "",
    profile: byId("profileSelect").value,
    plc: {
      name: byId("plcName").value.trim(),
      number: numberValue(byId("plcNumber").value),
      tia_version: byId("tiaVersion").value,
    },
    counts: {
      zones: numberValue(byId("countZones").value),
      stations: numberValue(byId("countStations").value),
      robots: numberValue(byId("countRobots").value),
      drivers: numberValue(byId("countDrivers").value),
      valve_islands: numberValue(byId("countValveIslands").value),
      sensors: numberValue(byId("countSensors").value),
      valve_pieces: numberValue(byId("countValvePieces").value),
      cylinders: numberValue(byId("countCylinders").value),
    },
    opmodes: { count: numberValue(byId("opmodeCount").value), panels },
    zones,
    stations,
    devices,
    io_points: ioPoints,
    collision_zones: collisionZones,
    pn_pairs: pnPairs,
    reserved: {
      allSlideDoorOk: byId("reservedSlideDoor").checked,
      robotSafetyOutputs: byId("reservedRobotOutputs").checked,
    },
    fdi_module: {
      type: byId("fdiType").value.trim(),
      channels_per_module: numberValue(byId("fdiChannels").value),
    },
  };
}

function fillProjectInfo(info) {
  byId("engineerName").value = info.confirmed_by || "";
  byId("plcName").value = info.plc.name;
  byId("plcNumber").value = info.plc.number;
  byId("tiaVersion").value = info.plc.tia_version;
  byId("profileSelect").value = info.profile || "auto";
  byId("opmodeCount").value = info.opmodes.count;
  byId("opmodePanels").value = JSON.stringify(info.opmodes.panels);
  const countControls = {
    zones: "countZones",
    stations: "countStations",
    robots: "countRobots",
    drivers: "countDrivers",
    valve_islands: "countValveIslands",
    sensors: "countSensors",
    valve_pieces: "countValvePieces",
    cylinders: "countCylinders",
  };
  for (const [field, controlId] of Object.entries(countControls)) {
    byId(controlId).value = info.counts[field];
  }
  for (const kind of ["zone", "station", "device", "pn", "io", "collision"]) {
    byId(`${kind}Rows`).replaceChildren();
  }
  for (const zone of info.zones) {
    addProjectRow("zone", {
      id: zone.id, name: zone.name, adjacent: zone.adjacent,
      expected_device_count: zone.expected_device_count,
    });
  }
  for (const station of info.stations) {
    addProjectRow("station", {
      ...station, aliases: station.aliases,
      ...station.expected_counts,
    });
  }
  for (const device of info.devices) {
    addProjectRow("device", {
      ...device,
      ...device.expected_children,
    });
  }
  for (const pair of info.pn_pairs) {
    addProjectRow("pn", {
      peer_plc: pair.peer_plc, peer_name: pair.peer_name,
      recv_bytes: pair.recv_bytes, send_bytes: pair.send_bytes,
      dp_recv: pair.dp_id.recv, dp_send: pair.dp_id.send,
    });
  }
  for (const point of info.io_points || []) {
    addProjectRow("io", point);
  }
  for (const zone of info.collision_zones || []) {
    addProjectRow("collision", zone);
  }
  byId("reservedSlideDoor").checked = Boolean(info.reserved.allSlideDoorOk);
  byId("reservedRobotOutputs").checked = Boolean(info.reserved.robotSafetyOutputs);
  byId("fdiType").value = info.fdi_module.type;
  byId("fdiChannels").value = info.fdi_module.channels_per_module;
  byId("projectInfoConfirmed").checked = false;
  invalidateProjectInfo();
  refreshDeviceTree();
}

function showProjectInfoFindings(findings, title) {
  const output = byId("projectInfoOutput");
  output.replaceChildren();
  const heading = document.createElement("p");
  heading.className = "project-report-title";
  heading.textContent = title;
  output.append(heading);
  if (!findings.length) {
    const summary = document.createElement("p");
    summary.textContent = "未发现对账差异。";
    output.append(summary);
    return;
  }
  const list = document.createElement("ul");
  list.className = "project-findings";
  for (const finding of findings) {
    const item = document.createElement("li");
    const level = document.createElement("span");
    level.className = `finding-level ${finding.level}`;
    level.textContent = finding.level;
    const target = document.createElement("span");
    target.className = "finding-target";
    target.textContent = finding.target;
    const message = document.createElement("span");
    message.textContent = finding.message;
    item.append(level, target, message);
    list.append(item);
  }
  output.append(list);
}

async function saveProjectInfo() {
  const confirmed = byId("projectInfoConfirmed").checked;
  state.projectInfoSaved = false;
  state.formReady = true;
  byId("projectInfoStatus").textContent = "正在校验";
  try {
    const result = await requestJson("/api/project-info/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        project_confirmed: confirmed,
        project_info: collectProjectInfo(),
        export_dir: byId("exportDir").value,
        path: byId("projectInfoPath").value,
      }),
    });
    state.projectInfoSaved = true;
    state.projectInfoPath = result.path;
    byId("projectInfoPath").value = result.path;
    byId("projectInfoStatus").textContent = `已确认 · v${result.revision}`;
    byId("projectInfoStatus").className = "status-pill saved";
    showProjectInfoFindings(
      result.findings,
      `已保存：${result.path}\n历史版本：${result.history_path}\nPLC 信息版本：${result.revision}`,
    );
    clearDraft();
    refreshSteps();
    showToast("项目信息已保存，可进入下一步。");
  } catch (error) {
    state.projectInfoSaved = false;
    byId("projectInfoStatus").textContent = "未通过";
    byId("projectInfoStatus").className = "status-pill invalid";
    byId("projectInfoOutput").textContent = error.message;
    refreshSteps();
  }
}

async function loadProjectInfo() {
  try {
    const result = await requestJson("/api/project-info/load", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: byId("projectInfoPath").value }),
    });
    fillProjectInfo(result.project_info);
    byId("projectInfoPath").value = result.path;
    byId("projectInfoOutput").textContent =
      `已载入 ${result.path}（版本 ${result.project_info.revision}）。请核对后重新确认并对账保存。`;
  } catch (error) {
    byId("projectInfoOutput").textContent = error.message;
  }
}

function downloadBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

async function fetchBlob(url, options) {
  const response = await fetch(url, options);
  if (!response.ok) {
    let message = `HTTP ${response.status}`;
    try {
      const payload = await response.json();
      message = payload.error || message;
    } catch {
      /* 非 JSON 错误响应，保留状态码 */
    }
    throw new Error(message);
  }
  return response.blob();
}

function bytesToBase64(arrayBuffer) {
  const bytes = new Uint8Array(arrayBuffer);
  const chunk = 0x8000;
  let binary = "";
  for (let index = 0; index < bytes.length; index += chunk) {
    binary += String.fromCharCode(...bytes.subarray(index, index + chunk));
  }
  return btoa(binary);
}

function showDerivationNotes(title, notes, gaps) {
  const findings = [
    ...notes.map((message) => ({ level: "info", target: "反向生成", message })),
    ...gaps.map((message) => ({ level: "warn", target: "待补齐", message })),
  ];
  showProjectInfoFindings(findings, title);
}

async function downloadTemplate() {
  try {
    const blob = await fetchBlob("/api/project-info/template");
    downloadBlob(blob, "project-info-template.xlsx");
  } catch (error) {
    byId("projectInfoOutput").textContent = error.message;
  }
}

async function exportWorkbook() {
  try {
    const blob = await fetchBlob("/api/project-info/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ project_info: collectProjectInfo() }),
    });
    downloadBlob(blob, "project-info.xlsx");
  } catch (error) {
    byId("projectInfoOutput").textContent = error.message;
  }
}

async function importWorkbook(file) {
  byId("projectInfoStatus").textContent = "正在导入";
  try {
    const result = await requestJson("/api/project-info/import", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        filename: file.name,
        content_base64: bytesToBase64(await file.arrayBuffer()),
      }),
    });
    fillProjectInfo(result.project_info);
    showDerivationNotes(
      `已导入 ${file.name}。请核对表格内容，重新确认后保存才能用于检查。`,
      result.notes || [], [],
    );
  } catch (error) {
    byId("projectInfoOutput").textContent = error.message;
    byId("projectInfoStatus").textContent = "导入失败";
    byId("projectInfoStatus").className = "status-pill invalid";
  }
}

async function deriveFromProject() {
  byId("projectInfoStatus").textContent = "正在反向生成";
  try {
    const result = await requestJson("/api/project-info/derive", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ export_dir: byId("exportDir").value }),
    });
    result.project_info.profile =
      byId("profileSelect").value || result.project_info.profile;
    result.project_info.confirmed_by =
      result.project_info.confirmed_by || byId("engineerName").value.trim();
    fillProjectInfo(result.project_info);
    byId("projectInfoStatus").textContent = "待确认";
    byId("projectInfoStatus").className = "status-pill";
    showDerivationNotes(
      "已根据导出程序生成草稿。草稿中的空值和“待补齐”项必须由工程师按图纸确认。",
      result.notes || [], result.gaps || [],
    );
  } catch (error) {
    byId("projectInfoOutput").textContent = error.message;
    byId("projectInfoStatus").textContent = "生成失败";
    byId("projectInfoStatus").className = "status-pill invalid";
  }
}

function setTiaStatus(text, kind = "") {
  const pill = byId("tiaExportStatus");
  pill.textContent = text;
  pill.className = kind ? `status-pill ${kind}` : "status-pill";
}

function setTiaProgress(job) {
  const wrap = byId("tiaProgressWrap");
  if (!wrap) return;
  wrap.hidden = false;
  const total = Number(job.total);
  const percent = Number(job.percent);
  const hasPercent = Number.isFinite(percent) && Number.isFinite(total) && total > 0;
  wrap.classList.toggle("indeterminate", !hasPercent && job.status === "running");
  const fill = byId("tiaProgressFill");
  const text = byId("tiaProgressText");
  if (hasPercent) {
    fill.style.width = `${Math.max(0, Math.min(100, percent))}%`;
    const seconds = Number(job.elapsed_seconds);
    const suffix = Number.isFinite(seconds) && seconds > 0 ? ` · ${Math.round(seconds)}s` : "";
    text.textContent = `${percent.toFixed(1)}% · ${job.done}/${job.total}${suffix}`;
  } else {
    fill.style.width = "";
    text.textContent = job.phase === "compile" ? "编译中…" : "准备中…";
  }
}

async function loadTiaEnvironments() {
  try {
    const env = await requestJson("/api/tia/environments");
    state.tia.env = env;
    const select = byId("tiaDllSelect");
    select.replaceChildren();
    for (const item of env.versions) {
      addOption(select, item.dll, `${item.label}${item.exists ? "" : " · 缺少 DLL"}`);
    }
    if (!env.versions.length) addOption(select, "", "未检测到 TIA Portal V16/V17/V19");
    if (env.frozen) {
      const newRuleButton = byId("newRuleButton");
      newRuleButton.disabled = true;
      newRuleButton.title = "分发版不包含源码目录，无法生成规则脚手架";
      byId("newRuleConfirmed").disabled = true;
    }
    const problems = [];
    if (!env.powershell_exists) problems.push(`未找到 PowerShell 5.1 x64：${env.powershell}`);
    if (!env.export_script_exists) problems.push(`未找到导出脚本：${env.export_script}`);
    if (!env.versions.length) problems.push("未检测到已安装的 TIA Portal");
    byId("tiaEnvNotice").textContent = problems.length
      ? `无法导出：${problems.join("；")}`
      : `已检测到 ${env.versions.length} 个 TIA 版本；导出使用 PowerShell 5.1 x64，Python ${env.python_bits} 位。`;
    syncTiaDllToProject();
  } catch (error) {
    byId("tiaEnvNotice").textContent = error.message;
  }
}

function syncTiaDllToProject() {
  const value = state.tia.projectPath || byId("tiaProjectPath").value.trim();
  const match = value.match(/\.ap(\d+)$/i);
  if (!match || !state.tia.env) return;
  const wanted = `V${match[1]}`;
  const version = state.tia.env.versions.find(
    (item) => item.id.toLowerCase() === wanted.toLowerCase() && item.exists,
  );
  if (version) byId("tiaDllSelect").value = version.dll;
}

async function detectTiaProject() {
  const path = byId("tiaProjectPath").value.trim();
  if (!path) {
    state.tia.projectPath = "";
    byId("tiaProjectHint").textContent = "请填写工程目录或 .ap19 文件。";
    return;
  }
  byId("tiaProjectHint").textContent = "正在查找工程文件…";
  try {
    const result = await requestJson("/api/tia/resolve-project", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path }),
    });
    state.tia.projectPath = result.project_path;
    byId("tiaProjectHint").textContent =
      `已识别：${result.project_path}${result.version ? `（${result.version}）` : ""}`;
    syncTiaDllToProject();
  } catch (error) {
    state.tia.projectPath = "";
    byId("tiaProjectHint").textContent = error.message;
  }
}

async function startTiaExport() {
  if (!byId("tiaReadonlyConfirmed").checked) {
    byId("tiaEnvNotice").textContent = "请先勾选只读导出确认。";
    return;
  }
  const mode = byId("tiaMode").value;
  if (mode === "headless") {
    if (!state.tia.projectPath) await detectTiaProject();
    if (!state.tia.projectPath) return;
  }
  if (mode === "headless" && !byId("tiaProjectPath").value.trim()) {
    byId("tiaEnvNotice").textContent = "无界面模式需要填写博途工程文件或目录。";
    return;
  }
  if (byId("tiaCompile").checked && !byId("tiaCompileAuthorized").checked) {
    byId("tiaEnvNotice").textContent = "勾选编译时必须单独确认编译授权。";
    return;
  }
  let outDir = byId("tiaOutDir").value.trim() || byId("exportDir").value.trim();
  if (!outDir) {
    byId("tiaEnvNotice").textContent = "请填写导出输出目录（建议 C:\\tx\\run1）。";
    return;
  }
  byId("tiaOutDir").value = outDir;
  byId("tiaExportButton").disabled = true;
  byId("tiaExportLog").hidden = false;
  byId("tiaExportLog").textContent = "正在启动导出…";
  byId("tiaProgressWrap").hidden = false;
  byId("tiaProgressWrap").classList.add("indeterminate");
  byId("tiaProgressFill").style.width = "";
  byId("tiaProgressText").textContent = "准备中…";
  setTiaStatus("启动中", "busy");
  try {
    const result = await requestJson("/api/tia/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        mode,
        project_path: state.tia.projectPath || byId("tiaProjectPath").value,
        project_name_like: byId("tiaProjectLike").value,
        plc: byId("tiaPlc").value,
        out_dir: outDir,
        dll: byId("tiaDllSelect").value,
        with_db_snapshot: byId("tiaDbSnapshot").checked,
        with_aml: byId("tiaAml").checked,
        compile: byId("tiaCompile").checked,
        compile_authorized: byId("tiaCompileAuthorized").checked,
        readonly_confirmed: true,
      }),
    });
    state.tia.jobId = result.job_id;
    pollTiaExport();
  } catch (error) {
    byId("tiaExportButton").disabled = false;
    setTiaStatus("启动失败", "invalid");
    byId("tiaExportLog").textContent = error.message;
  }
}

function syncTiaMode() {
  const attach = byId("tiaMode").value === "attach";
  byId("tiaProjectField").hidden = attach;
  byId("tiaLikeField").hidden = !attach;
  if (attach) byId("tiaCompile").checked = false;
  byId("tiaCompile").disabled = attach;
  syncTiaCompileAuth();
}

function syncTiaCompileAuth() {
  byId("tiaCompileAuthRow").hidden = !byId("tiaCompile").checked;
  if (!byId("tiaCompile").checked) byId("tiaCompileAuthorized").checked = false;
}

function pollTiaExport() {
  window.clearTimeout(state.tia.timer);
  state.tia.timer = window.setTimeout(async () => {
    if (!state.tia.jobId) return;
    try {
      const job = await requestJson(
        `/api/tia/export/status?job_id=${encodeURIComponent(state.tia.jobId)}`,
      );
      const log = byId("tiaExportLog");
      log.textContent = job.log || "（暂无输出）";
      log.scrollTop = log.scrollHeight;
      setTiaProgress(job);
      if (job.status === "running") {
        setTiaStatus(job.progress || "导出中", "busy");
        pollTiaExport();
        return;
      }
      byId("tiaExportButton").disabled = false;
      state.tia.jobId = null;
      if (job.status === "completed") {
        byId("tiaProgressWrap").classList.remove("indeterminate");
        byId("tiaProgressFill").style.width = "100%";
        byId("tiaProgressText").textContent = "100% · 完成";
        const manifest = job.manifest || {};
        setTiaStatus(`完成 · ${manifest.total ?? "?"} 项 / 失败 ${manifest.failed ?? "?"}`, "done");
        byId("exportDir").value = job.out_dir;
        byId("tiaOutDir").value = job.out_dir;
        invalidateProjectInfo();
        showToast("SimaticML 导出完成，已填入导出目录。");
      } else {
        setTiaStatus("导出失败", "error");
        byId("tiaProgressWrap").classList.remove("indeterminate");
        byId("tiaProgressText").textContent = "已中断";
        log.textContent += `\n\n${job.error || "导出失败"}`;
      }
    } catch (error) {
      setTiaStatus("状态查询失败", "error");
      byId("tiaExportLog").textContent = error.message;
      byId("tiaExportButton").disabled = false;
    }
  }, 1500);
}

function setToolResult(title, status, message, kind = "") {
  byId("toolResultTitle").textContent = title;
  byId("toolResultStatus").textContent = status;
  byId("toolResultStatus").className = kind ? `status-pill ${kind}` : "status-pill";
  byId("toolResultOutput").textContent = message;
}

async function runVersionCheck() {
  const exportDir = byId("versionCheckDir").value.trim() || byId("exportDir").value.trim();
  if (!exportDir) {
    setToolResult("导出完整性自检", "缺少参数", "请填写导出目录。", "invalid");
    return;
  }
  byId("versionCheckButton").disabled = true;
  setToolResult("导出完整性自检", "处理中", "正在检查命名空间指纹与导出完整性…", "busy");
  try {
    const result = await requestJson("/api/version-check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ export_dir: exportDir }),
    });
    const warning = result.exit_code === 1;
    setToolResult(
      "导出完整性自检",
      warning ? "完成 · 有警告" : "完成",
      result.output || "（无输出）",
      warning ? "" : "done",
    );
  } catch (error) {
    setToolResult("导出完整性自检", "失败", error.message, "error");
  } finally {
    byId("versionCheckButton").disabled = false;
  }
}

async function runVerify() {
  byId("verifyButton").disabled = true;
  setToolResult("解析基线校验", "处理中", "正在与解析基线逐项比对…", "busy");
  try {
    const result = await requestJson("/api/verify", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        model_dir: byId("verifyModelDir").value,
        golden: byId("verifyGolden").value,
      }),
    });
    const warning = result.exit_code === 1;
    setToolResult(
      "解析基线校验",
      warning ? "完成 · 基线不一致" : "完成 · 基线一致",
      result.output || "（无输出）",
      warning ? "" : "done",
    );
  } catch (error) {
    setToolResult("解析基线校验", "失败", error.message, "error");
  } finally {
    byId("verifyButton").disabled = false;
  }
}

async function runRulesMarkdown() {
  byId("rulesMdButton").disabled = true;
  byId("rulesMdOutput").hidden = true;
  setToolResult("规则清单生成", "处理中", "正在生成 Markdown 规则清单…", "busy");
  try {
    const result = await requestJson("/api/rules/markdown", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        standard: byId("standardSelect").value,
        status: byId("rulesMdStatus").value,
        category: byId("rulesMdCategory").value,
        exclude_category: byId("rulesMdExclude").value,
        only: byId("rulesMdOnly").value,
        author: byId("rulesMdAuthor").value,
        out: byId("rulesMdOut").value,
      }),
    });
    byId("rulesMdOutput").textContent = result.markdown || "（未生成内容）";
    byId("rulesMdOutput").hidden = false;
    setToolResult(
      "规则清单生成",
      "完成",
      `已写入 ${result.path}\n\n${result.output || ""}`,
      "done",
    );
  } catch (error) {
    setToolResult("规则清单生成", "失败", error.message, "error");
  } finally {
    byId("rulesMdButton").disabled = false;
  }
}

async function runNewRule() {
  if (!byId("newRuleConfirmed").checked) {
    setToolResult("新建规则脚手架", "未确认", "请先勾选写操作确认。", "invalid");
    return;
  }
  byId("newRuleButton").disabled = true;
  setToolResult("新建规则脚手架", "处理中", "正在生成规则、测试与 fixture…", "busy");
  try {
    const result = await requestJson("/api/newrule", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        confirmed: true,
        id: byId("newRuleId").value.trim(),
        standard: byId("standardSelect").value,
        title: byId("newRuleTitle").value,
        author: byId("newRuleAuthor").value,
        category: byId("newRuleCategory").value,
        checkpoints: byId("newRuleCheckpoints").value,
        level: byId("newRuleLevel").value,
        basis: byId("newRuleBasis").value,
        status: byId("newRuleStatus").value,
        slug: byId("newRuleSlug").value,
      }),
    });
    setToolResult("新建规则脚手架", "完成", result.output || "已生成规则文件。", "done");
  } catch (error) {
    setToolResult("新建规则脚手架", "失败", error.message, "error");
  } finally {
    byId("newRuleButton").disabled = false;
  }
}

function setResult(title, status, message, path = "") {
  byId("resultTitle").textContent = title;
  byId("resultStatus").textContent = status;
  byId("resultStatus").className = `status-pill ${status === "处理中" ? "busy" : ""}`;
  byId("resultPath").textContent = path;
  byId("resultOutput").textContent = message;
}

function setBusy(busy) {
  byId("parseButton").disabled = busy;
  updateCheckButton();
  if (busy) byId("checkButton").disabled = true;
}

async function runParseReport() {
  setBusy(true);
  setResult("解析与覆盖率报告", "处理中", "正在解析导出文件并生成覆盖率报告…");
  try {
    const result = await requestJson("/api/parse-report", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        export_dir: byId("exportDir").value,
        model_dir: byId("modelDir").value,
        coverage_dir: byId("coverageDir").value,
        golden: byId("coverageGolden").value,
      }),
    });
    const warning = result.parse_exit_code === 1;
    setResult(
      "解析与覆盖率报告",
      warning ? "完成 · 有提示" : "完成",
      [result.output, result.report].filter(Boolean).join("\n\n"),
      result.report_path,
    );
    byId("resultStatus").className = `status-pill ${warning ? "" : "done"}`;
  } catch (error) {
    setResult("解析失败", "失败", error.message);
    byId("resultStatus").className = "status-pill error";
  } finally {
    setBusy(false);
  }
}

async function runCheck() {
  const framework = selectedFramework();
  if (!framework || !byId("standardConfirmed").checked) return;
  if (framework.id === "sicar" && !state.projectInfoSaved) {
    setResult("静态规则检查", "未就绪", "请先在步骤 3 完成工程信息对账并保存确认。");
    byId("resultStatus").className = "status-pill invalid";
    return;
  }
  setBusy(true);
  setResult("静态规则检查", "处理中", "正在运行所选标准的规则…");
  try {
    const result = await requestJson("/api/check", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        standard: framework.id,
        standard_confirmed: true,
        export_dir: byId("exportDir").value,
        check_dir: byId("checkDir").value,
        profile: byId("profileSelect").value,
        category: byId("checkCategory").value,
        exclude_category: byId("checkExcludeCategory").value,
        only: byId("checkOnly").value.trim(),
        status: byId("checkStatus").value,
        author: byId("checkAuthor").value.trim(),
        project_info: state.projectInfoPath,
      }),
    });
    setResult(
      "静态规则检查",
      `完成 · CLI ${result.exit_code}`,
      [result.output, result.report].filter(Boolean).join("\n\n"),
      result.report_path,
    );
    byId("resultStatus").className = "status-pill done";
  } catch (error) {
    setResult("静态检查失败", "失败", error.message);
    byId("resultStatus").className = "status-pill error";
  } finally {
    setBusy(false);
  }
}

function renderRules() {
  const body = byId("rulesBody");
  body.replaceChildren();
  const query = byId("rulesSearch").value.trim().toLocaleLowerCase();
  const visible = state.rules.filter((rule) => {
    const text = `${rule.id} ${rule.title} ${rule.category} ${rule.basis}`.toLocaleLowerCase();
    return text.includes(query);
  });
  byId("ruleCount").textContent = `${visible.length} 条规则`;
  if (!visible.length) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 7;
    cell.className = "empty-row";
    cell.textContent = "该标准暂无匹配规则。";
    row.append(cell);
    body.append(row);
    return;
  }
  for (const rule of visible) {
    const row = document.createElement("tr");
    const values = [
      rule.id,
      rule.category,
      rule.title,
      rule.level,
      rule.checkpoints.map((item) => `#${item}`).join(" / "),
      STATUS_LABELS[rule.status] || rule.status,
      rule.basis,
    ];
    for (let index = 0; index < values.length; index += 1) {
      const cell = document.createElement("td");
      cell.textContent = values[index] || "—";
      if (index === 3) {
        const level = document.createElement("span");
        level.className = `level ${rule.level}`;
        level.textContent = rule.level;
        cell.replaceChildren(level);
      }
      row.append(cell);
    }
    body.append(row);
  }
}

async function loadRules() {
  const standard = byId("standardSelect").value;
  if (!standard) return;
  const category = byId("rulesCategory").value;
  const params = new URLSearchParams({ standard });
  if (category) params.set("category", category);
  const status = byId("rulesStatus").value;
  if (status) params.set("status", status);
  const author = byId("rulesAuthor").value.trim();
  if (author) params.set("author", author);
  const only = byId("rulesOnly").value.trim();
  if (only) params.set("only", only);
  byId("rulesNotice").textContent = "正在读取规则目录…";
  try {
    const result = await requestJson(`/api/rules?${params.toString()}`);
    state.rules = result.rules;
    renderRules();
    const scope = status === "all" ? "全部状态" : status || "enabled";
    byId("rulesNotice").textContent = result.rules.length
      ? `显示 ${result.rules.length} 条 ${scope} 规则。`
      : "该标准在当前筛选条件下没有规则；SICAR 规则不会在 EDDI 下显示。";
  } catch (error) {
    state.rules = [];
    renderRules();
    byId("rulesNotice").textContent = error.message;
  }
}

function updateRuleCategories() {
  const framework = selectedFramework();
  setSelectOptions(byId("rulesCategory"), framework?.categories || [], true);
  loadRules();
}

function setDrawer(open) {
  const drawer = byId("rulesDrawer");
  const backdrop = byId("drawerBackdrop");
  const trigger = byId("openRulesButton");
  if (open) {
    drawer.hidden = false;
    backdrop.hidden = false;
    drawer.setAttribute("aria-hidden", "false");
    trigger.setAttribute("aria-expanded", "true");
    requestAnimationFrame(() => drawer.classList.add("is-open"));
    updateRuleCategories();
    window.setTimeout(() => byId("rulesSearch").focus(), 80);
  } else {
    if (drawer.contains(document.activeElement)) trigger.focus();
    drawer.classList.remove("is-open");
    drawer.setAttribute("aria-hidden", "true");
    trigger.setAttribute("aria-expanded", "false");
    window.setTimeout(() => {
      drawer.hidden = true;
      backdrop.hidden = true;
    }, 220);
  }
}

async function initialize() {
  byId("version").textContent = "· local";
  try {
    const data = await requestJson("/api/frameworks");
    state.frameworks = data.frameworks;
    renderFrameworkSelects();
    renderFrameworkDetails();
    setupSubtabs();

    byId("rulesCategory").addEventListener("change", loadRules);
    byId("rulesStatus").addEventListener("change", loadRules);
    byId("rulesAuthor").addEventListener("input", loadRules);
    byId("rulesOnly").addEventListener("input", loadRules);
    byId("rulesSearch").addEventListener("input", renderRules);
    byId("openRulesButton").addEventListener("click", () => setDrawer(true));
    byId("closeRulesButton").addEventListener("click", () => setDrawer(false));
    byId("drawerBackdrop").addEventListener("click", () => setDrawer(false));
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && !byId("rulesDrawer").hidden) setDrawer(false);
    });

    byId("standardSelect").addEventListener("change", () => renderFrameworkDetails());
    byId("profileSelect").addEventListener("change", () => {
      renderProfileConfirmation();
      byId("standardConfirmed").checked = false;
      invalidateProjectInfo();
    });
    byId("standardConfirmed").addEventListener("change", refreshSteps);

    for (const link of document.querySelectorAll(".step-link")) {
      link.addEventListener("click", () => setStep(Number(link.dataset.step)));
    }
    byId("step1Next").addEventListener("click", () => setStep(2));
    byId("step2Prev").addEventListener("click", () => setStep(1));
    byId("step2Next").addEventListener("click", () => {
      const error = validateStep2();
      const message = byId("step2Message");
      if (error) {
        message.textContent = error;
        message.hidden = false;
        return;
      }
      message.hidden = true;
      state.formReady = true;
      refreshSteps();
      setStep(3);
    });
    byId("step3Prev").addEventListener("click", () => setStep(2));
    byId("step3Next").addEventListener("click", () => setStep(4));
    byId("step4Prev").addEventListener("click", () => setStep(3));

    byId("projectInfoConfirmed").addEventListener("change", refreshSteps);
    byId("restoreDraftButton").addEventListener("click", restoreDraft);
    byId("discardDraftButton").addEventListener("click", discardDraft);

    byId("saveProjectInfoButton").addEventListener("click", saveProjectInfo);
    byId("loadProjectInfoButton").addEventListener("click", loadProjectInfo);
    byId("downloadTemplateButton").addEventListener("click", downloadTemplate);
    byId("exportWorkbookButton").addEventListener("click", exportWorkbook);
    byId("deriveButton").addEventListener("click", deriveFromProject);
    byId("tiaExportButton").addEventListener("click", startTiaExport);
    byId("tiaDetectButton").addEventListener("click", detectTiaProject);
    byId("tiaProjectPath").addEventListener("input", () => {
      state.tia.projectPath = "";
      syncTiaDllToProject();
    });
    byId("tiaProjectPath").addEventListener("change", detectTiaProject);
    byId("tiaMode").addEventListener("change", syncTiaMode);
    byId("tiaCompile").addEventListener("change", syncTiaCompileAuth);
    byId("versionCheckButton").addEventListener("click", runVersionCheck);
    byId("verifyButton").addEventListener("click", runVerify);
    byId("rulesMdButton").addEventListener("click", runRulesMarkdown);
    byId("newRuleButton").addEventListener("click", runNewRule);
    byId("importWorkbookInput").addEventListener("change", async (event) => {
      const file = event.target.files?.[0];
      event.target.value = "";
      if (file) await importWorkbook(file);
    });
    byId("deviceRows").addEventListener("input", scheduleDeviceTreeRefresh);
    byId("deviceRows").addEventListener("change", scheduleDeviceTreeRefresh);
    for (const button of document.querySelectorAll("[data-add-row]")) {
      button.addEventListener("click", () => {
        addProjectRow(button.dataset.addRow);
        if (button.dataset.addRow === "device") scheduleDeviceTreeRefresh();
      });
    }
    for (const input of document.querySelectorAll(
      "#exportDir, #projectInfoPath, #engineerName, #plcName, #plcNumber, #tiaVersion, " +
      "#opmodeCount, #opmodePanels, #countZones, #countStations, #countRobots, " +
      "#countDrivers, #countValveIslands, #countSensors, #countValvePieces, #countCylinders, " +
      "#reservedSlideDoor, #reservedRobotOutputs, #fdiType, #fdiChannels"
    )) {
      input.addEventListener("input", invalidateProjectInfo);
      input.addEventListener("change", invalidateProjectInfo);
    }
    byId("parseButton").addEventListener("click", runParseReport);
    byId("checkButton").addEventListener("click", runCheck);

    maybeShowDraft();
    refreshSteps();
    loadTiaEnvironments();
    syncTiaMode();
  } catch (error) {
    setResult("前端初始化失败", "失败", error.message);
    byId("resultStatus").className = "status-pill error";
  }
}

initialize();
