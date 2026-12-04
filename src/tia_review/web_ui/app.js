"use strict";

const byId = (id) => document.getElementById(id);
const state = { frameworks: [], rules: [], projectInfoSaved: false, projectInfoPath: "" };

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
  const rulesStandard = byId("rulesStandard");
  standardSelect.replaceChildren();
  rulesStandard.replaceChildren();
  for (const framework of state.frameworks) {
    addOption(standardSelect, framework.id, `${framework.label} (${framework.id})`);
    addOption(rulesStandard, framework.id, `${framework.label} (${framework.id})`);
  }
  standardSelect.value = state.frameworks.some((item) => item.id === "sicar")
    ? "sicar" : state.frameworks[0]?.id || "";
  rulesStandard.value = standardSelect.value;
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
  byId("projectWizard").hidden = framework.id !== "sicar";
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
  renderProfileConfirmation();
  byId("standardConfirmed").checked = false;
  invalidateProjectInfo();
  updateCheckButton();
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
  byId("checkButton").disabled = !(confirmed && ready && projectReady);
  byId("checkHint").textContent = !ready
    ? "所选标准尚无可运行规则。"
    : !projectReady ? "先完成项目信息填写、导出对账并保存确认。"
      : confirmed ? "标准与项目信息均已确认，可以运行。" : "先确认检查标准后才能运行。";
}

function invalidateProjectInfo() {
  state.projectInfoSaved = false;
  byId("projectInfoStatus").textContent = "未确认";
  byId("projectInfoStatus").className = "status-pill";
  updateCheckButton();
}

function numberValue(value) {
  return value.trim() === "" ? null : Number(value);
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
  invalidateProjectInfo();
  byId("projectInfoStatus").textContent = "正在校验";
  try {
    const result = await requestJson("/api/project-info/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        project_confirmed: byId("projectInfoConfirmed").checked,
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
    updateCheckButton();
  } catch (error) {
    state.projectInfoSaved = false;
    byId("projectInfoStatus").textContent = "未通过";
    byId("projectInfoStatus").className = "status-pill invalid";
    byId("projectInfoOutput").textContent = error.message;
    updateCheckButton();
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
      rule.checkpoints.join(" / "),
      rule.status,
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
  const standard = byId("rulesStandard").value;
  const category = byId("rulesCategory").value;
  const params = new URLSearchParams({ standard });
  if (category) params.set("category", category);
  byId("rulesNotice").textContent = "正在读取规则目录…";
  try {
    const result = await requestJson(`/api/rules?${params.toString()}`);
    state.rules = result.rules;
    renderRules();
    byId("rulesNotice").textContent = result.rules.length
      ? `显示 ${result.rules.length} 条 enabled 规则。`
      : "该标准尚未配置可浏览的正式规则；SICAR 规则不会在此显示。";
  } catch (error) {
    state.rules = [];
    renderRules();
    byId("rulesNotice").textContent = error.message;
  }
}

function updateRuleCategories() {
  const framework = state.frameworks.find((item) => item.id === byId("rulesStandard").value);
  setSelectOptions(byId("rulesCategory"), framework?.categories || [], true);
  loadRules();
}

function setupTabs() {
  for (const tab of document.querySelectorAll(".tab")) {
    tab.addEventListener("click", () => {
      for (const item of document.querySelectorAll(".tab")) {
        item.classList.toggle("active", item === tab);
      }
      for (const panel of document.querySelectorAll(".panel")) {
        panel.classList.toggle("active", panel.id === `panel-${tab.dataset.tab}`);
      }
    });
  }
}

async function initialize() {
  setupTabs();
  byId("version").textContent = "· local";
  try {
    const data = await requestJson("/api/frameworks");
    state.frameworks = data.frameworks;
    renderFrameworkSelects();
    renderFrameworkDetails();
    updateRuleCategories();
    byId("rulesStandard").addEventListener("change", updateRuleCategories);
    byId("rulesCategory").addEventListener("change", loadRules);
    byId("rulesSearch").addEventListener("input", renderRules);
    byId("standardSelect").addEventListener("change", () => {
      renderFrameworkDetails();
      updateRuleCategories();
    });
    byId("profileSelect").addEventListener("change", () => {
      renderProfileConfirmation();
      byId("standardConfirmed").checked = false;
      invalidateProjectInfo();
      updateCheckButton();
    });
    byId("standardConfirmed").addEventListener("change", updateCheckButton);
    byId("saveProjectInfoButton").addEventListener("click", saveProjectInfo);
    byId("loadProjectInfoButton").addEventListener("click", loadProjectInfo);
    byId("downloadTemplateButton").addEventListener("click", downloadTemplate);
    byId("exportWorkbookButton").addEventListener("click", exportWorkbook);
    byId("deriveButton").addEventListener("click", deriveFromProject);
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
      "#reservedSlideDoor, #reservedRobotOutputs, #fdiType, #fdiChannels, #projectInfoConfirmed"
    )) {
      input.addEventListener("input", invalidateProjectInfo);
      input.addEventListener("change", invalidateProjectInfo);
    }
    byId("parseButton").addEventListener("click", runParseReport);
    byId("checkButton").addEventListener("click", runCheck);
  } catch (error) {
    setResult("前端初始化失败", "失败", error.message);
    byId("resultStatus").className = "status-pill error";
  }
}

initialize();
