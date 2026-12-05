# AGENTS.md — tia-review 开发规范（给 Agent 读的）

> 本文件是**唯一权威开发契约**。任何人（人或 Agent）在这个目录里写代码前先读完它。
> 当前状态：**阶段 A、B1–B22 已完成**，已落地 SICAR 规则 **45 条**（`R01–R12`（R13 未使用）、`R14–R17`、`A01–A14`、`C01–C07`、`D01–D02`、`G01–G02`、`N01–N02`、`T01–T02`），SICAR **16 类可开关**，**56 个测试文件**；多标准框架已注册 SICAR/EDDI，EDDI 规则和分类待标准梳理。本地只读 Web 工作台已完成，并支持在用户确认后关联博途工程执行只读 SimaticML 导出（B22）。工程师项目信息模型、对账门禁与首批规则接线已实现。A2 降级为 A2′，A7 取消。B4 新增 A09–A12/C01/D01/N01/R15；B5 新增 A13/C02/G01/N02（A 类前 6 项）；B6 新增 C03（P0-1）并修复 Graph 动作/监控条件解析；B7 新增 A14（P0-2 区域安全区分）；B8 扩展 N01（P0-4 模式数量/功能结构/报警完整性）；B9 扩展 A06（P0-3 安全门区维度）；B10 新增 R16（P0-5 机器人调用管脚）；B11 新增 R17（P0-6 程序号/应答/完成链路）；B12 新增 G02（P0-7 Graph 结构/步数）；B13 新增 C04（P0-8 驱动器调用）；B14 新增 C05（P0-9 输送 FB 邻站/编号）；B15 新增 T01（P1-1 变量分类/类型/地址）；B16 新增 T02（P1-2 车型/阀岛 IO）；B17 新增 D02（P1-3 ProDiag OPMODE/IDB/报警类别）；B18 新增工程 profile（按焊装工艺段组织：RF/UB/FE/MB/L3；调整线不接）；B19 新增 C06/C07（传感器 check 条件、气缸打开/夹紧互锁不得直连 TRUE）；B20 建立 SICAR/EDDI 独立规则、分类、标准参数与 profile 选择框架（EDDI 尚无正式规则）；B21 增加本机只读 Web 前端与标准确认流程；C-0–C-2 增加项目信息对账/Excel 模板、可选 C# 导出器与导出 A/B 对比（`tools/csharp/`，非运行必需）；B22 增加本机 Web 端只读 SimaticML 导出（关联博途工程文件，调用 `tools/export_all.ps1`，默认不编译/不保存；开放脚本全部开关，含需单独授权的 `-Compile`），并把 version-check、verify、rules --md、newrule 与 check 全部筛选参数接入前端。
> 当前事实以本文 §10、源码、`standards/` 与 `rules.md` 为准；立项时期的估算与旧验收文档不再作为事实依据。

---

## 0. 30 秒上手

```powershell
# 环境（已验证，勿更换）
#   PowerShell 5.1.19041 x64   ← 只有它能加载 Openness 程序集
#   Python 3.10+（本机 3.12/3.14）← 只用标准库，禁止 pip install

# 1) 确认 TIA 已打开工程，并列出实例
#    A 无界面直开工程文件（实测 30s 打开，不需要先开博途；推荐）
#      -Project "D:\...\xxx.ap19"
#    B 附着已打开的实例（TIA 已开工程时才用）
#      powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\probe_instances.ps1

# 2) 全量导出（块 + UDT + 变量表 + AML + DB 快照）
powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\export_all.ps1 `
    -Out C:\tx\run1 -ProjectNameLike "*PLC19*" `
    -Dll "C:\Program Files\Siemens\Automation\Portal V17\PublicAPI\V17\Siemens.Engineering.dll"

# 3) 解析
python -m tia_review parse --in C:\tx\run1 --out model

# 4) 看缺口（这一步比看结论重要）
python -m tia_review report --model model --out rpt
```

期望产物：`model\project.json`、`model\blocks.jsonl`、`model\parse-report.json`、`rpt\coverage.md`。

## 0.1 静态规则适用范围与 SICAR 检查框架

当前已启用的 **45 条静态规则均以 T1TP 现场 SICAR 标准为基础**，面向焊装 SICAR 类工程；它们不是 Siemens 通用 PLC 规范，也不能默认套用到其他客户、工厂或工艺标准。新增/调整规则时，必须把依据、适用范围和项目参数放在 SICAR 框架中说明，不得把某一工程的偶然做法直接提升为通用规则。

现有规则按 SICAR 检查域归档如下（共 45 条；`rules.md` 是从规则元数据自动生成的明细清单，勿手改）：

| SICAR 检查域（规则分类） | 当前规则 | 规则数 |
|---|---|---:|
| 命名与结构 | N02 | 1 |
| 程序块调用 | C01、C03 | 2 |
| 安全程序 | A01–A14、R04、R08、R09 | 17 |
| 机器人程序 | C02、R06、R11、R12、R14、R16、R17 | 7 |
| Graph 程序 | G01、G02 | 2 |
| 输送/驱动器 | C04、C05 | 2 |
| 阀岛/气缸/传感器 | C06、C07、T02 | 3 |
| 完成信号 | R07、R10 | 2 |
| 断电保持 | R01、R02、R05 | 3 |
| PLC 变量 | T01 | 1 |
| 硬件组态/网络 | R15 | 1 |
| 报警与 ProDiag | D02、R03 | 2 |
| 调试与屏蔽 | D01 | 1 |
| 模式区配置 | N01 | 1 |
| AGV/物流接口 | 暂无规则 | 0 |
| LineMES 能源采集 | 暂无规则 | 0 |

规则体系分三层，维护时不得混用：

1. **规则逻辑**：`src/tia_review/rules/impl/` 中逐条规则负责判定；规则通过 `Rule.framework` 归属 `sicar` 或 `eddi`，执行时必须按框架隔离。
2. **标准分类与参数**：框架注册表见 `standards/frameworks.json`；SICAR 分类/参数沿用 `standards/categories.json` 与 `standards/*.json`，EDDI 分类/参数单独放 `standards/eddi/`。任何 EDDI 规则不得读取或继承 SICAR 参数。
3. **项目 profile**：SICAR profile 位于 `standards/profiles/`，其他框架使用各自目录内的 profile；profile 仅覆盖所属框架的参数，不改规则逻辑。
4. **证据与准入**：每条规则必须有依据、匹配对象计数和正反例测试；按项目确认的例外必须可追溯，不能靠静默跳过。

多标准框架当前已登记 `sicar` 和 `eddi`。现有 45 条规则全部属于 SICAR；EDDI 目前只有独立配置入口和空分类清单，尚未建立可运行规则。新增 EDDI 规则前，先根据 EDDI 标准确认分类、参数、profile 与正反例；不得把 SICAR 规则改名或默认复制为 EDDI 规则。`check` 必须显式传 `--standard sicar|eddi`；选择尚无规则的 EDDI 时明确返回“没有可运行规则”，绝不回退到 SICAR。

当前 SICAR profile 状态：RF（`plc19_rf`）和 UB（`plc13_ub`）已由工程实测验证并可自动识别；FE、MB、L3 均为待实测模板，不得描述为已验证标准。`--profile auto` 只尝试选择所选标准的 profile，无法确认目标项目采用哪套检查标准；未唯一识别时会落到该标准的默认参数。`--profile none` 也只是关闭 profile 覆盖，**不等于关闭当前所选框架的规则或切换检查标准**。EDDI profile 需在 EDDI 标准和项目资料确认后单独建设。

## 0.2 使用检查前必须完成标准确认（对话流程）

任何 Agent/助手在对项目运行 `check` 或输出静态检查结论前，必须先确认本次项目适用的标准。不得仅凭 PLC 编号、文件夹名、变量名或 `--profile auto` 推断用户已同意使用 SICAR 规则。

1. **先告知规则来源及边界**：明确告诉使用者：“当前 45 条静态规则是按 T1TP 现场 SICAR 标准建立的，适用于 SICAR 类焊装工程，不是通用 PLC 标准。”
2. **询问本次标准**：使用 `ask_user` 对话确认，不要把问题藏在普通说明或检查结果里。建议选项：
   - 按当前 T1TP SICAR 静态规则检查；
   - 目标工程采用 EDDI 标准，准备建立独立的 EDDI 静态规则；
   - 目标工程采用其他标准，准备建立一套新的静态规则；
   - 尚不确定，需要先确认标准资料/项目范围。
3. **选择 SICAR 时确认工程 profile 和检查范围**：
   - 确认工艺段/工程身份；RF、UB 可使用已验证 profile。
   - FE、MB、L3 目前只是模板。若用户选择这些工艺段，先告知模板未实测验证，并确认是按模板试运行、先补齐参数，还是暂不执行；不得把模板结果当作已验证合规结论。
   - 确认是否全量运行或只检查指定规则/分类，以及项目信息 JSON 中是否登记本项目的区—设备映射。明确标准并完成项目资料对账后才运行规则。
4. **选择其他标准时停止套用现有规则**：不要以 `--profile none`、默认 profile 或排除少数分类来伪装成新标准。EDDI 已有独立框架入口，但当前没有正式分类和规则；选 EDDI 时先停止检查，并用对话确认新规则建设的起点：提供标准/图纸/评审表等依据、提供代表性导出工程以提取现行约定、先梳理检查域与适用范围，或从用户指定检查项开始。随后只在 EDDI 独立目录建立标准参数、分类、profile、规则映射和测试；未经用户确认及正反例验证，不启用为正式规则。
5. **标准不明确时不做合规判断**：可先整理已提供的标准资料和工程事实、列出待确认项，但不能运行 SICAR 规则并把结果称为目标标准检查结论。
6. **记录确认结果**：在本轮对话中记录用户确认的标准、工程/工艺段、profile 状态、规则范围和未覆盖项；每个新工程/新标准都重新核对，不沿用其他工程的确认。

用户直接运行 CLI 时，CLI 本身不会弹出上述对话确认；操作者必须先完成标准确认，再显式选择合适的 profile/范围。SICAR `check` 还必须提供经工程师确认的 `--project-info <json>`，CLI 会校验资料、与导出内容对账，并要求资料中的 profile 与本次 `--profile` 一致；缺少或不一致时停止。助手通过对话代为运行时，必须使用 `ask_user` 完成确认。

本机 Web 前端也必须遵循同一标准边界：先选择框架并展示适用说明，再由使用者勾选确认后才能运行静态检查；切换框架或 profile 时清除确认。SICAR 静态检查还必须先登记 PLC、工位、安全区/相邻关系、设备层级与数量、OPMODE、PN/PN 配对及硬件信息；项目模型校验、导出对账与版本化保存全部通过后才启用检查。选择 FE/MB/L3 模板时须明确提示其未实测，并要求用户确认仅按模板试运行。EDDI 尚无可运行规则时禁用检查，不得回退至 SICAR。Web 端可在用户勾选只读确认、填写博途工程文件后调用 `tools/export_all.ps1` 执行 SimaticML 导出；默认只读、不编译、不保存、不下载、不导入，导出目录不得位于工程目录内。导出面板同时开放脚本的 `-WithDbSnapshot`、`-Plc`、`-WithAml`、附着实例模式与 `-Compile` 开关；`-Compile` 必须再单独勾选编译授权，仍永不保存。版本自检、基线校验、规则清单 Markdown、规则脚手架，以及 check 的 only/status/author/排除分类筛选均可在前端直接执行。解析与覆盖率报告是标准无关的数据覆盖检查，不代表任何标准的合规结论。

---

## 1. 不可违反的 6 条

| # | 规则 | 违反后果 |
|---|---|---|
| 1 | **只读**：禁止 `Save / Download / Delete / Import`。结束只 `Dispose()`。**唯一例外**：`-Compile`，且必须同时满足「自建无界面实例 + 显式开关 + 永不 Save + 编完即 Dispose」（见坑 22，已获用户授权） | 影响用户编辑现场，不可接受 |
| 2 | **不静默**：任何"没解析出来"必须落成 `warning` 或计数，禁止 `pass` / 空列表了事 | 会重演 23 个块静默归零的事故 |
| 3 | **零第三方依赖**：只用标准库（`xml.etree`、`dataclasses`、`json`、`argparse`、`re`） | 现场机器装不了包 |
| 4 | **按本地名匹配 XML**，禁止按命名空间 URI 硬编码 | V19 起 `FlgNet/v4→v5`，硬匹配会**静默返回 0 条** |
| 5 | **分层不跨界**：`parse/*` 只产出 `ir.*`；`rules/*` 只消费 `ir.*`；不得互传 ElementTree 节点 | IR 失去隔离意义，规则随 XML 形态腐烂 |
| 6 | **不复刻参考1 的 105 条规则** | 它在真实工程上 97% 是噪声，复刻=复刻噪声 |

---

## 2. 环境事实（已验证，别再试错）

| 项 | 事实 |
|---|---|
| TIA 已装版本 | V16 / V17 / V19（本机）；Openness DLL 路径规律：`C:\Program Files\Siemens\Automation\Portal V<n>\PublicAPI\V<n>\Siemens.Engineering.dll` |
| Openness 程序集 | 只有 `Siemens.Engineering.dll` + `Siemens.Engineering.Hmi.dll` |
| 加载方式 | **只能** `[System.Reflection.Assembly]::LoadFrom($dll)`；`Add-Type -Path` 会抛 `ReflectionTypeLoadException` |
| 解释器 | 必须 PowerShell **5.1 x64**；pwsh 7 加载不了 |
| 泛型服务 | 必须反射 `MakeGenericMethod`（`GetService<SoftwareContainer>` / `GetService<CaxProvider>` 同理） |
| `CaxProvider`（AML 导出） | **V17/V19 都有**（已探类型） |
| `InterfaceSnapshot`（DB 快照） | **V17/V19 都有** |
| `TestSuite`（Style Guide） | **V17/V19 都没有**（0 个类型）→ 不要设计这条路 |
| `CrossReference` | **仅 V19**（19 个类型）；V17 没有 |
| 白名单 | V19 实测**不需要**登记即可附着；但 V20/V21 未知，别写死假设 |
| 取工程方式 | **两种都可用**：①`-Project <xxx.ap19>` 无界面直开（实测 TIA 启动 11s + 打开 30s，不需要用户先开博途，**推荐**）；②附着已打开实例（需 TIA 已开该工程）。两种都只读、都 `Dispose` |
| 可选 C# 导出器 | `tools/csharp/`：Windows 自带 `csc.exe`（.NET Framework 4.x）即可编译，**不需要** .NET SDK/NuGet；`Main` 必须 `[STAThread]` 且 x64（见坑 36）；exe 与 `--dll` 必须同版本 |

---

## 3. 目录与文件职责

> 路径约定：以下目录均相对**本文件所在目录**（即工作区根）。文档放根，代码放 `src/`、`tools/`。

```
（工作区根）
├─ AGENTS.md                  ← 本文件
├─ pyproject.toml             # 无依赖；entry_points: tia-review = tia_review.cli:main
├─ tools/
│  ├─ probe_instances.ps1     # ✅ 已有：列实例 + 逐版本试附着（只读）
│  ├─ export_group.ps1        # ✅ 已有：按块组导出
│  ├─ export_all.ps1          # ✅ 块+UDT+变量表+AML+DB快照+manifest（含 -Compile 明细）
│  ├─ compare_export.ps1      # ✅ PS/C# 导出 A/B 对比（文件清单 + SHA256 + 计数）
│  ├─ csharp/                 # ✅ 可选 C# 导出器（TiaExport.cs + build.ps1，仅 csc.exe）
│  └─ build/                  # ✅ 分发版 exe 构建（entry.py + tia-review.spec + build_exe.ps1；PyInstaller 仅构建期用）
├─ src/tia_review/
│  ├─ ir.py                   # ★ 冻结契约（§4），其他人只 import
│  ├─ errors.py               # TiaReviewError / ParseError / ProjectFatal
│  ├─ xmlio.py                # loc()/children()/iter_local()/detect_namespaces()/check_namespaces()
│  ├─ project.py              # 遍历导出目录 → Project
│  ├─ cli.py                  # 子命令（§6）
│  ├─ parse/
│  │  ├─ blocks.py            # 块外壳 + NetworkSource 分派（★ 分派点唯一）
│  │  ├─ interface.py         # Interface/Sections/Section/Member
│  │  ├─ lad.py               # FlgNet → 表达式 + 引脚图
│  │  ├─ scl.py               # StructuredText token → 源码
│  │  ├─ stl.py               # StatementList token → STL 文本
│  │  ├─ graph.py             # Graph → 步/转换/分支/边 + validate()
│  │  ├─ db.py                # GlobalDB 成员树
│  │  ├─ udt.py               # UDT 载入 + 展开
│  │  ├─ tags.py              # 变量表
│  │  └─ aml.py               # AML 设备/IP/IO 区间
│  ├─ report/
│  │  ├─ parsereport.py       # 覆盖率 + 缺口 + 未支持元件
│  │  └─ checklist.py         # findings → MD/CSV
│  └─ verify.py               # 金标准/基线断言
├─ standards/
│  ├─ checkpoint_100.json     # 100 项评审表（序号/框架/块编号/内容/分值）
│  └─ sicar.json              # 模板常量：块号段、标准块名、管脚名、允许常量
├─ tests/                     # pytest 可用但非强依赖；也可纯 assert 脚本
└─ goldens/
   └─ parse_baseline.json     # 解析基线（块数/语句数/警告集）
```

> **现状校正（重要）**：上面是立项时的目标结构。实际**未创建**的模块：`parse/interface.py`、`parse/db.py`、`parse/udt.py`、`parse/aml.py`、`report/checklist.py`（`parse/tags.py` 已在 B15 创建）。DB 相关能力由 `parse/dbview.py` 承担（A2′ 定点读取）；`check` 的 MD/CSV 输出直接写在 `cli.py` 里；规则模板文案在 `scaffold.py`。C-1 新增 `xlsx.py`（标准库 xlsx 读写）、`projectinfo_tables.py`（JSON ↔ Excel 模板）、`projectinfo_derive.py`（从导出反向生成项目信息草稿）。
> **standards/ 现状**：`frameworks.json` 注册检查框架；SICAR 沿用根目录 `categories.json`、`rule_ids.json` 与各规则标准 JSON；EDDI 独立配置目录为 `standards/eddi/`（目前仅有空的 `categories.json`，不含 EDDI 检查规则或标准参数）。B4 新增 `reserved_devices.json`、`safety_summary.json`、`safety_naming.json`、`safety_debug.json`、`opmode_config.json`、`user_program.json`、`pn_coupler.json`、`confirmed_ignore.json`；B5 新增 `robot_safety_outputs.json`、`user_program_naming.json`、`robot_service.json`、`graph_call.json`；B6 新增 `call_pins.json`（C03 必填脚白名单，现为 9 个站级核心脚）；B7 新增 `safety_zone_devices.json`（A14 跨区口径；区—设备映射由工程师在确认项目信息中登记）；B18 新增 `standards/profiles/`（RF/UB/FE/MB/L3 工艺 profile + catalog；调整线不接）；B19 新增 `valve_checks.json`（C06 传感器类型/必配字段、C07 阀岛互锁管脚）。

**命名约定**：模块名全小写；公共函数小写+下划线；IR 类用大驼峰（与 `dataclass` 一致）；PS 脚本参数用 `-PascalCase`。

---

## 4. IR 契约（复制即用，改它要全员评审）

```python
# src/tia_review/ir.py
from dataclasses import dataclass, field
from typing import Optional

# ---------------- 操作数与引脚 ----------------
@dataclass(frozen=True)
class Operand:
    scope: str                    # "global" | "local" | "const" | "address"
    text: str                     # '"DB".Member' | '#Local' | '16#FF' | 'DB9999.DBX0.0'
    datatype: Optional[str] = None

@dataclass
class Pin:
    name: str
    section: str                  # "Input" | "Output" | "InOut" | "Return"
    connected: bool
    source: Optional[str]         # 已渲染的表达式文本
    is_constant: bool = False

@dataclass
class Call:
    callee: str
    callee_type: str              # "FC" | "FB" | "SFB" | "SFC"
    instance_db: Optional[str]
    pins: dict[str, Pin]
    network: int

# ---------------- 网络 / 块 ----------------
@dataclass
class Network:
    index: int
    title: str
    comment: str
    language: str                 # "LAD" | "FBD" | "SCL" | "STL"
    statements: list[str]
    calls: list[Call] = field(default_factory=list)
    reads: list[Operand] = field(default_factory=list)
    writes: list[Operand] = field(default_factory=list)
    unsupported_parts: dict[str, int] = field(default_factory=dict)   # ★ 不静默
    facts: dict = field(default_factory=dict)
    # ↑ 解析期结构事实，规则只读它、不碰 XML。已用键：
    #   "set:<目标>" -> {"edge_count": int, "terms": int, "terms_after_edge": int, "kind": "Coil|SCoil|RCoil"}
    #   "part_pins"  -> {"ESTOP1#28": {"name": str, "instance": str,
    #                                  "pins": {管脚: {"source": str, "is_const": bool, "direction": "in|out"}}}}

@dataclass
class Member:
    name: str
    datatype: str
    path: str                     # 扁平路径 "a.b[2].c"
    children: list["Member"] = field(default_factory=list)
    start_value: Optional[str] = None
    retain: bool = False
    comment: str = ""

@dataclass
class Block:
    name: str
    number: int
    block_type: str               # OB / FC / FB / DB / F_DB / ProDiag ...
    language: str                 # LAD / F_LAD / GRAPH / SCL / STL / DB / F_DB
    is_safety: bool
    group_path: str               # 相对 "Program blocks" 的组路径
    interface: dict[str, list[Member]]      # Input/Output/InOut/Static/Temp/Constant
    networks: list[Network] = field(default_factory=list)
    graph: Optional["Graph"] = None
    source: Optional[str] = None            # SCL/STL 还原文本
    warnings: list[str] = field(default_factory=list)

# ---------------- GRAPH ----------------
@dataclass
class GAction:
    qualifier: str                # 实测只有 "N" 与 ""
    event: Optional[str]
    interlock: bool
    text: str

@dataclass
class GStep:
    number: int
    name: str
    init: bool
    max_time: Optional[str]
    warn_time: Optional[str]
    actions: list[GAction] = field(default_factory=list)
    supervisions: list[str] = field(default_factory=list)   # 条件表达式
    interlocks: list[str] = field(default_factory=list)
    comment: str = ""

@dataclass
class GTransition:
    number: int
    name: str
    is_missing: bool
    language: str
    condition: Optional[str]      # FlgNet 还原的布尔表达式

@dataclass
class GBranch:
    number: int
    type: str                     # SimBegin | SimEnd | AltBegin | AltEnd
    cardinality: int

@dataclass
class GEdge:
    src_kind: str                 # "step" | "transition" | "branch"
    src_no: int
    dst_kind: str
    dst_no: int
    link: str                     # "Direct" | "Jump"

@dataclass
class Graph:
    steps: list[GStep] = field(default_factory=list)
    transitions: list[GTransition] = field(default_factory=list)
    branches: list[GBranch] = field(default_factory=list)
    edges: list[GEdge] = field(default_factory=list)
    alarms: dict = field(default_factory=dict)

# ---------------- 项目 ----------------
@dataclass
class Project:
    tia_version: str              # "V17" / "V19"，来自 <Engineering version="...">
    namespaces: dict[str, str]    # {"FlgNet": "v5", "StatementList": "v5", ...}
    plcs: list[str] = field(default_factory=list)
    blocks: dict[str, Block] = field(default_factory=dict)
    tags: list[dict] = field(default_factory=list)
    udts: dict[str, list[Member]] = field(default_factory=dict)
    devices: list[dict] = field(default_factory=list)   # 来自 AML
    warnings: list[str] = field(default_factory=list)
```

**IR 修改流程**：改字段 → 同步 `parse/*` 与 `rules/*` → 更新本文件 → 重跑 `verify`。任何字段语义变化必须在 PR 描述里写清"为什么现有字段不够"。

---

## 5. 解析器规范（每类：输入 → 输出 → 边界）

### 5.1 唯一的网络分派点（`parse/blocks.py`）

`SW.Blocks.CompileUnit` 的 `NetworkSource` 下**有且只有一个**内容子元素：

| 子元素（本地名） | 交给 | 产出 |
|---|---|---|
| `FlgNet` | `lad.parse()` | `Network`（LAD/FBD） |
| `StatementList` | `stl.parse()` | `Network`（STL，含 LAD 块内嵌的 STL 网络） |
| `StructuredText` | `scl.parse()` | `Network`（SCL） |
| `Graph` | `graph.parse()` | 整个 `Block.graph`（**不在 networks 里**） |
| 其他/空 | — | `Network` 空 + `unsupported_parts[名] += 1` + warning |

> ⚠️ 分派只看本地名。**不要**按 `xmlns` 判断语言。

### 5.2 LAD（`lad.py`）

- 输入：`FlgNet/Parts/*` + `FlgNet/Wires/*`
- 元件白名单（实测出现过的，按频次）：`Contact(15321) Coil(3528) Move(1205) O(1069) Eq(708) CONCAT(323) Ge(297) SCoil(256) RCoil(250) Not(199) Le(165) Ne(158) PBox(150) Mux(127) Gt(118) S_Move(85) TON(71) Add(71) T_COMP(71) BLKMOV(62) Lt(62) Sr(61) Jump(56) Inc(48) SCATTER(39) PCoil(27) CTU(24) Convert(23) ESTOP1(19) ...`
- GRAPH 专用元件：`SvCoil` / `IlCoil`（监控/互锁线圈，等价 `Coil` 的布尔输出）
- **必做性能件**：连线反向索引
  ```python
  self._rev: dict[tuple, tuple] = {}   # src -> dst，构造一次，查询 O(1)
  ```
  禁止像 `sml_core.Net.dest_of()` 那样每次全表扫描（大块 6307 条线会 O(n²)）
- 输出：`Network.statements`（可读文本）+ `calls` + `reads/writes` + `unsupported_parts`
- 未知元件：**必须** `unsupported_parts[name] += 1`，并在 `statements` 里留一行 `// unsupported: NAME`

### 5.3 STL（`stl.py`）

```xml
<StatementList><StlStatement UId="21"><StlToken Text="A"/>
  <Access Scope="LocalVariable" UId="22"><Symbol><Component Name="Start"/></Symbol></Access>
</StlStatement></StatementList>
```

- `StlToken/@Text` 是**枚举名**不是助记符：`Assign`→`=`、`Rise`→`FP`、`Fall`→`FN`、`OnDelay`→`SD`、`Open_DB`→`AUF`…（映射表见 `参考文档\SimaticML-Reading-Guide（MIT-Czarnak）.md` 的 STL 章节）
- 绝对地址：`<Access Scope="Address"><Address Area="Local" Type="Byte" BitOffset="0"/></Access>`——**只有 STL 块会出现 `Address` 元素**
- 关键场景：**LAD 块里内嵌 84 个 STL 网络 / 3763 条语句**，这是"0 语句块"的主要来源

### 5.4 SCL（`scl.py`）

- `StructuredText` 是 **token 流**：`Token/@Text`、`Access`、`Blank`、`NewLine`、`Comment`、`Instruction/@Name`
- 按文档序拼接 → 可读源码。**不等于原文，不可回导**
- 实测 **8 个 SCL 块全部有正文**（A5 实测，150 条语句）；**无 `SOURCE_NOT_EXPORTED`** —— 原以为缺正文的 `PNDD_IL_Diag_V1_11` 属 24 个固有导出失败（文件根本不存在）

### 5.5 GRAPH（`graph.py`）

结构（实测 + 规格双确认）：

```
Graph/
├─ PreOperations/ · PostOperations/   (PermanentOperation/FlgNet)
├─ Sequence/
│  ├─ Steps/Step[@Number,@Name,@Init,@MaximumStepTime,@WarningTime,@IsMissing]
│  │        ├─ Actions/Action[@Qualifier,@Event,@Interlock] → Token/@Text
│  │        ├─ Supervisions/Supervision/FlgNet      ← 复用 lad.parse
│  │        └─ Interlocks/Interlock/FlgNet          ← 复用 lad.parse
│  ├─ Transitions/Transition[@Number,@Name,@IsMissing,@ProgrammingLanguage]/FlgNet
│  ├─ Branches/Branch[@Number,@Type,@Cardinality]   Type∈{SimBegin,SimEnd,AltBegin,AltEnd}
│  └─ Connections/Connection/{NodeFrom,NodeTo}/{StepRef|TransitionRef|BranchRef|EndConnection} + LinkType
└─ AlarmsSettings/
```

- 实测规模（10 个块）：`Step` 403 / `Action` 1146 / `Transition` 405 / `Connection` 863 / `BranchRef` 55
- 实测取值：`Action/@Qualifier` 仅 `N`(736) 与空(410)；`LinkType` 仅 `Direct`(847)/`Jump`(16)；`IsMissing` 全 false
- **必须实现 `validate(g) -> list[str]`**：
  1. 节点数一致（steps+transitions+branches vs Ref 出现次数）
  2. 每条边端点可解析
  3. 从 `Init=True` 步出发 BFS 覆盖全部步（否则报孤立步）
  4. 分支配对（`SimBegin`↔`SimEnd` 且 `Cardinality` 相同）
  5. 禁止"步→步"直连（必须经转换）
- 输出到 `Block.graph`，**不要**塞进 `networks`

### 5.6 DB（`db.py` + `udt.py`）

```xml
<SW.Blocks.GlobalDB><AttributeList><Interface><Sections><Section Name="Static">
  <Member Name="X" Datatype="&quot;UDT_x&quot;"><Comment>…</Comment></Member>
  <Member Name="S" Datatype="Struct">
    <Subelement Name="b" Datatype="Bool"><StartValue>false</StartValue></Subelement>
  </Member>
</Section></Sections></Interface></AttributeList>
```

- 取：`Name` / `Datatype` / `StartValue` / `Comment`(zh-CN 优先) / `Subelement` / **`@Remanence`**（保持属性，见坑 24）
- **A2′ 实际口径（已降级）**：只做**定点读取**（按 DB 名称/编号取顶层成员与 `@Remanence`），**不做** 212 个 UDT 展开、不做全量成员台账 —— 因为程序已完整编译，变量必然存在，不存在性不是检查项
- **边界**：多维数组只记维度**不展开实例**；单 DB 成员上限 5000，超限 warning；UDT 环检测（深度上限 8）
- 覆盖 299 个 DB（276 全局 + 23 F_DB）

### 5.7 变量表 / AML

- 变量表：`TagTables` 必须**递归 `Groups`**（只取根级会漏分组表）；标签元素是 `SW.Tags.PlcTag`，名称在 `<Name>`、地址在 `<LogicalAddress>`
- AML：由 `CaxProvider` 导出，解析目标只有三样——设备名、IP/掩码、IO 区间

---

## 6. CLI 契约

```
tia-review version-check --in <export_dir>
tia-review parse         --in <export_dir> --out <model_dir>
tia-review report        --model <model_dir> --out <report_dir>
tia-review verify        --model <model_dir> --golden <json>
tia-review check         --standard <sicar|eddi> --in <export_dir> --out <report_dir>
                                                               # SICAR 必须传 --project-info <confirmed.json>
                                                               # --only/--status/--author/--category/--exclude-category/--list-categories/--profile
                                                               # --project-info（SICAR 必填，含区—设备映射）
```

| 退出码 | 含义 |
|---|---|
| 0 | 正常，无 warning |
| 1 | 完成但有 warning / 未覆盖项 |
| 2 | 参数错误 |
| 3 | 解析失败（不可恢复） |
| 4 | 存在 error 级 finding（阶段 B 起） |

**输出契约**

`model/project.json`
```json
{"tia_version":"V17","namespaces":{"FlgNet":"v4","StatementList":"v4","StructuredText":"v3"},
 "plcs":["QrSicar_RF010-070-PLC19-CN"],"warnings":[]}
```

`model/blocks.jsonl`：一行一个 `Block`（`json.dumps(asdict(block), ensure_ascii=False)`），**顺序按 `group_path + block_type + number` 排序**，保证两跑逐字节一致。

`model/parse-report.json`（★ 不静默的证据，必须包含）
```json
{"counts":{"blocks":505,"lad":183,"graph":10,"scl":6,"stl":7,"db":299},
 "statements_total":10400,
 "networks_without_statements":[{"block":"X","net":3,"reason":"unsupported:PROFINET"}],
 "unsupported_parts":{"CONCAT":323,"Mux":127},
 "unknown_namespaces":["FlgNet/v6"],
 "source_not_exported":["PNDD_IL_Diag_V1_11"],
 "parse_failures":[]}
```

---

## 7. 测试与回归

### 7.1 基线（防退化，必须维护）

`goldens/parse_baseline.json` 记录当前基线，`verify` 逐项断言：

| 指标 | 基线（V19 / RF-PLC19） |
|---|---|
| 导出 XML 总数 | **753（505 块 + 36 变量表 + 212 UDT）—— 已实测达成** |
| 块语言分布 | ① 按 `index.csv` 的 Language 列（含 DB）：DB 276 / LAD 161 / F_DB 23 / F_LAD 22 / ProDiag 22 / GRAPH 10 / SCL 7 / STL 7 / ProDiagOB 1；② 按 `blocks.py` 的**代码块**（不含 DB）：**206** 个 |
| 固有导出失败 | 24（22 ProDiag + ProDiagOB + FOB_Rtg1 50ms） |
| 有网络但 0 语句 | **30** = 20 真空壳（OB/UserDefine/Status，永久 0）+ 10 GRAPH（GRAPH 语句在 `Block.graph`，不在 networks，故恒为 0） |
| 语句总数 | **9 928 = LAD 6 248 + STL 3 530 + SCL 150**（按网络语言统计，A5 后实测）；未支持元件 1 197 + 未解析条件 10（`(unresolved_condition)`，合计 1 207） |
| DB 解析率 | **299/299 全部可读**（`GlobalDB` 130 + `InstanceDB` 169；A2′ 实测） |
| GRAPH 校验 | **9/10 通过**；1 个真发现：`80.+RF070_Graph01` 的 `SimBegin#9` cardinality=4 vs `SimEnd#11` cardinality=3（A4 实测） |

### 7.2 怎么做 fixture

- 从 `导出-V17-PLC19` / `导出-V19升级已编译` 里**裁剪**小样本（1 块 3 网络即可），放 `tests/fixtures/`，单个 < 50 KB
- 篡改型 fixture 用于验证"不静默"：删一条 `Wire`、改 `xmlns` 版本号、删 `<FlgNet>` 子元素
- **禁止**把 50 MB 真实导出提交进仓库（`导出-*` 是 junction，不入库）

### 7.3 必有的断言

```python
# 1) 未知命名空间必须报警
assert check_namespaces({"FlgNet": "v9"})   # 返回非空 warning

# 2) 未支持元件必须计数
assert net.unsupported_parts.get("CONCAT") == 3

# 3) GRAPH 校验能抓出断边
assert "unresolved_edge" in " ".join(validate(broken_graph))

# 4) 确定性
assert sha256(blocks_jsonl_run1) == sha256(blocks_jsonl_run2)
```

---

## 8. 已知坑清单（都是实测踩过的，照做即可）

| # | 现象 | 原因 | 做法 |
|---|---|---|---|
| 1 | V19 上解析出 0 条网络，无报错 | `FlgNet/v4 → v5` 命名空间升级 | **按本地名匹配**；未知版本报警 |
| 2 | 24 个块导不出 | ProDiag 语言不支持导出 + F-OB 带 ProDiag 属性 | 接受为固有缺口；**这些块连文件都没有**，不是 0 字节 |
| 3 | 升级到 V19 后突然多 30 个失败 | 块"不一致"（未编译） | 报错文本 `Inconsistent blocks ... cannot be exported`；**让用户先 Ctrl+B 编译全绿**。`-Compile` 会把每条 `CompilerResult.Messages`（严重级/对象路径/文本）写进 `compile-report.json`，用来定位具体是哪些块、为什么不一致 |
| 4 | `LoadFrom failed` | 用了 pwsh 7 或 32 位 | 必须 `C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe` x64；四个 `tools/*.ps1` 开头已加宿主自检，非 5.1 或非 x64 会直接报错并给出正确命令行 |
| 5 | `Add-Type -Path` 抛 `ReflectionTypeLoadException` | 已知 | 只用 `[Reflection.Assembly]::LoadFrom()` |
| 6 | `SoftwareContainer` / `CaxProvider` 取不到 | PS 5.1 调不了泛型 | 反射 `MakeGenericMethod` |
| 7 | 变量表导不全 | 只取根级 `TagTables` | 递归 `TagGroups.Groups` |
| 8 | `Cannot create file` | 导出路径 > 260 字符 | 导出到短根（`C:\tx\...`），不放中文长路径 |
| 9 | 控制台中文乱码 | 终端代码页 | 脚本统一写 UTF-8；读回 `Get-Content -Encoding UTF8` |
| 10 | 块语言被识别成 LAD | `ProgrammingLanguage` 在块的 `AttributeList` 里，不在块元素属性上 | 从 `AttributeList/ProgrammingLanguage` 读；读不到要报警，**别默认 LAD** |
| 11 | GRAPH 块解析出 0 语句 | 它不在 `FlgNet` 里 | `Graph` 是块级结构，走 `graph.py` |
| 12 | 转换条件读不到 | `Transition` 里嵌套 `FlgNet` | 复用 `lad.parse()`，不要另写 |
| 13 | GRAPH 建图错乱 | `BranchRef` 有 `In/Out` 属性、`EndConnection` 终止链 | 见 §5.5 校验五条 |
| 14 | 以为 `Action/@Qualifier` 有 S/R/D/L | 实测只有 `N` 与空 | 按实测实现，规格表兜未知 |
| 15 | 大块解析极慢 | `dest_of()` 每次全表扫描 | 建反向索引 |
| 16 | 想用 Test Suite 替代自研 | V17/V19 程序集里 0 个 `TestSuite` 类型 | 此路不通 |
| 17 | 想用交叉引用（谁读写变量） | V17 没有 `CrossReference`，V19 才有 | V17 只能自己从 XML 反推 |
| 18 | 直接改参考1 的规则 | 无源码，且 97% 噪声 | 参考1 只当"检查项清单"和"粗筛器" |
| 19 | PS 脚本莫名语法错误（中文被拆成引号） | 文件存为无 BOM 的 UTF-8，PS 5.1 按 ANSI 读 | **所有 .ps1 必须存 UTF-8 with BOM**（实测踩过） |
| 20 | AML 导出后 TIA 直接消失 | CaxProvider.Export(project,…) 项目级会遍历全部设备，遇 HMI 失败，**实测把 TIA 实例拖崩**（aml-log 停在某设备枚举中途） | **AML 默认关闭**；只在 -WithAml 时按**设备级**导、跳过 HMI/驱动/SCALANCE；且**永远放在块导出之后** |
| 21 | 导出目录里 Graph 命名空间缺席 | 该导出里一个 GRAPH 块都没成功（未编译/导出失败） | version-check 的命名空间指纹可当"是否导全"的体检：缺 Graph 就是 GRAPH 块没导出来 |
| 22 | 磁盘直开工程仍报 30 个 Inconsistent（即使 UI 里编译全绿） | **编译一致性不随自动保存落盘**：UI 里编译过但没 Ctrl+S，磁盘仍是旧的；打开时重新判定为不一致 | ①推荐：UI 编译后 **Ctrl+S 保存**，再无界面导出（得 753）；②备选：-Compile 在自建无界面实例里内存编译、**绝不 Save**、编完即导（需明确授权，属例外） |
| 23 | -Compile 报“permission to modify the safety program is missing” | 整体编译要求 F-CPU/项目级安全修改权限；**组级编译也不行**：含 F 块的组整体报同一错，且 GRAPH 块即使所在组编译 Success 仍保持“不一致” | 唯一可行：**UI 里编译 + Ctrl+S 保存**（一次），之后磁盘直开即可 753；否则 GRAPH/安全块永久缺失 |
| 24 | 全工程扫不到任何 Retain，误判“没做断电保持” | 保持属性是 `Member/@Remanence`（值 `Retain` / `SetInIDB` / 缺失），**不是** `AttributeList/BooleanAttribute[@Name="Retain"]`（全工程 0 处命中） | 读 `@Remanence`；`SetInIDB` 需单独口径（保持由 IDB 决定） |
| 25 | 扫不到 Graph 背景 DB | 实例 DB 的根标签是 `SW.Blocks.InstanceDB`（169 个），不是 `GlobalDB` | DB 识别要同时认 `GlobalDB` 与 `InstanceDB` |
| 26 | 规则“全部通过”其实是**匹配到 0 个对象** | Graph 背景 DB 的 `InstanceOfType` 实测**一律是 `FB`**，按“含 Graph”筛 = 0 个；曾据此误报 R02 “10/10 通过” | Graph 背景 DB **只能按名字含 `_Graph`** 判定；**任何规则必须输出“匹配到 N 个对象”的 info**，否则无法区分“通过”与“空转” |
| 27 | 规则报出“某输出恒为 TRUE”，实际程序里没有这行 | `render(None)` 曾兜底返回 `"TRUE"`，把“条件未解析”伪装成“恒为真” | **兜底绝不编造默认值**：返回 `?` 并计入 `unsupported_parts["(unresolved_condition)"]`；规则遇 `?` 判“无法判定”，不许当违规 |
| 28 | Coil 输入被解析出**假 AND 累积**（如 `true := alwaysFalse AND alwaysTrue`） | 一只 `<Wire>` 是**同一电位的星形连接**：首点为源，其余全部是汇（`POWER → 29.in / 31.in / 35.in` 是并联）。旧实现按相邻点串链，把并联当串联 | 取 `src = cps[0]`，其余全部连到 src；并联不串联，串联仍由多条 Wire 表达。修复后语句总数不变、未解析 16→10 |
| 29 | 生成的规则/测试一跑就 `TypeError: unhashable type: 'dict'` | 用 `.replace()` 做模板却按 `.format()` 的习惯把花括号写成 `{{ }}`，生成出“字典的集合” | **`.replace` 模板原文不转义 `{}`；只有 `.format` 才需要 `{{ }}`**。同一坑连踩两次，已记 |
| 30 | Call 输出参数丢失（`#FB(outReset := ?)`），目标变量“从未被写” | 输出参数连线方向是 `PIN → IdentCon`（与输入相反），只查 `sources` 查不到 | 输出参数用 `write_target()`，输入用 `pin_text()`；新增单测 |
| 31 | `Rs` 块渲染成 `IF ? AND NOT (?)` | 实测 `Rs` 的置位脚是 `s1`、复位脚是 `r`；旧代码按 `s/r1` 取 | 兼容 `s1/r`；新增单测 |
| 32 | 把 `opmodeNo := TRUE` / `numberPanelHmi := TRUE` 误报为类型错误 | SICAR 首实例常用 BOOL 常量，`TRUE` 与 `1` 等价、`FALSE` 与 `0` 等价 | 数值比较前归一 `TRUE/FALSE → 1/0`；只有非 0/1 才报 |
| 33 | Graph 403 步全部“无动作”，G02/G03 无法判定 | 动作文本在 `Token/@Text` 属性上，`xmlio.text()` 读元素文本恒为空；`SvCoil/IlCoil` 只接电源轨时也被静默丢弃 | 改读 `@Text`；无写目标的 `TrCoil/SvCoil/IlCoil` 统一落成条件语句（`render(expr)`，实测为 `TRUE`） |
| 34 | C03 若按“接口无默认值”自动判必填脚，会报 200+ 误报 | SICAR 大量 `cfg*` 可选输入没有默认值（`LSicar_PartPresent2S_PrD.cfgWarn` 在 211/211 调用点未接），接口默认值 ≠ 必填 | 必填脚只能来自 `standards/call_pins.json` 白名单（由口径确认单确认）；白名单为空时只出 info，不判违规 |
| 35 | PS 5.1 下 `@($list[object])` 抛 `ArgumentException: 参数类型不匹配` | 本机 5.1.19041 实测：`.NET List[object]` 直接套数组子表达式会失败；`List[string]`/`List[int]` 正常 | 对 `List[object]` 用管道 `@($list \| Where-Object {...})` 或 `$list.ToArray()`，不要直接 `@($list)` |
| 36 | C# 版导出停在 `new TiaPortal(...)` 不动（PS 版同一步骤正常） | Openness 要求调用线程是 **STA**；`powershell.exe` 控制台默认 STA，而 C# 控制台 `Main` 默认 MTA，构造 TIA 实例时挂起 | `Main` 加 `[STAThread]`；进程用 `/platform:x64` 编译（见 `tools/csharp/TiaExport.cs`） |
| 37 | 同一工程两次导出，逐文件 SHA256 全部不同 | TIA 把导出时刻写进每个 XML 的 `<DocumentInfo><Created>` | 比对前归一化 `<Created>...</Created>`（`tools/compare_export.ps1` 已实现），其余字节必须全等 |

---

## 9. 代码风格

- Python：类型标注必写；函数 < 50 行；`re` 只用于方言化文本，不用于解析 XML
- 错误处理：能恢复的 → `warnings.append(...)`；不能恢复的 → 抛 `ParseError(block, reason)` 并由 `project.py` 汇总到 `parse_failures`
- 日志：不引 logging 框架，`--verbose` 打 stderr 即可
- 提交信息：`feat(db): 成员树与 UDT 展开` / `fix(graph): BranchRef In/Out 解析`
- **禁止**：`except: pass`；魔法数字（块号/阈值放 `standards/*.json`）；在解析层写业务判断

---

## 10. 任务清单（按顺序，每条带 DoD）

> 表中每条记录的数字（规则数、测试文件数）均为**该任务完成时点**的快照，不代表当前总量；当前总量以文件头与 `rules.md` 为准。

| # | 任务 | 文件 | DoD |
|---|---|---|---|
| A1 | 导出链路 + 版本自检 | `tools/export_all.ps1`、`probe_open.ps1`、`xmlio.py`、`cli.py version-check` | ✅ **完成**：无界面直开 + 导出 **753 成功 / 24 固有失败**；version-check 六命名空间全已知；`-Compile` 已实现但对含 F 的工程无效（坑 23），正确路径＝UI 编译并保存（坑 22） |
| A2 | ~~DB 成员树 + UDT 展开~~ → **A2′** | `parse/dbview.py`（**不是** `db.py`/`udt.py`） | ✅ 降级完成：299 个 DB 全部可读（`GlobalDB`+`InstanceDB`），顶层成员 + `@Remanence` + `AssignedProDiagFB`；**不做** UDT 展开与全量台账（理由见 §5.6） |
| A3 | STL + 网络分派 | `parse/stl.py`、`parse/blocks.py` | ✅ STL 91 网络 → 4 418 语句（8 个纯 STL 块由 0 变正）；✅ 分派对 LAD/SCL/GRAPH 明确标注"解析器未实现"，不静默；✅ `lad.py` 已在 **A3.5** 补齐（见下） |
| A4 | GRAPH | `parse/graph.py`、`lad.py`(TrCoil) | ✅ 10 块结构全解析（步 403/转换 405/分支 26/边 863）；✅ **转换条件 405/405 全部提取**（靠 TrCoil + lad）；✅ 五条校验 9/10 通过，1 个真发现已记录；✅ 小图可打印 |
| A5 | SCL | `parse/scl.py`、`blocks.py` | ✅ **8/8 个 SCL 块全部出源码**（150 条语句）；✅ 无 `SOURCE_NOT_EXPORTED` —— 原先预期的 `PNDD_IL_Diag_V1_11` 属 24 个固有导出失败（ProDiag，**文件根本不存在**），不是解析缺陷 |
| A6 | CLI + 报告 + 回归 | `cli.py`、`project.py`、`report/parsereport.py`、`verify.py`、`goldens/parse_baseline.json` | ✅ `parse/report/verify` 三命令打通；✅ 产物 `model/{project.json,blocks.jsonl,parse-report.json}` + `rpt/coverage.md`；✅ **两跑逐字节一致**（hash 相同）；✅ `verify` 基线一致 exit 0 |
| A7 | ~~ProDiag 导出试验~~ **已取消** | — | 用户口径：ProDiag 的 FB/DB 内容**不检查**（按工位手工创建）。改为检查“绑定”：见 R03 |
| **B1** | **规则插件框架**（多人协同前置） | `rules/base.py`、`rules/registry.py`、`scaffold.py`、`standards/rule_ids.json`、`cli.py`(`newrule`/`rules`/`check`) | ✅ 零注册表自动发现：新增规则**只加文件**（实测生成→运行→删除，`registry.py`/`cli.py` 一行未改）；✅ `newrule` 生成 3 件套（规则/断言/样本）且断言骨架**可直接跑通**；✅ `check --only/--status/--author` 均可用；✅ `rules --md` 自动生成 `rules.md`（当时 **3** 条 enabled：R01–R03；现为 45 条） |
| **B2** | **安全类静态规则**（A01–A08） | `rules/impl/A01…A08_*.py`、`rules/safety_util.py`、`parse/lad.py`(facts)、`standards/safety_{zones,numbers,framework,chain,pins,out}.json` | ✅ 8 条规则全部 enabled，新增 44 条断言；✅ 解析层把 ESTOP1/SFDOOR/MUT_P 引脚图落入 `Network.facts["part_pins"]`（规则不碰 XML）；✅ V17/V19/PLC13 三工程回归：RF 工程 0 违规，PLC13 发现 3 个 `MUT_P.QBAD_MUT` 未接线；✅ `verify` 基线更新并一致 |
| **B3** | **规则分类开关**（16 类，降噪） | `rules/categories.py`、`standards/categories.json`、`rules/base.py`(`category`)、`rules/registry.py`、`cli.py`(`--category`/`--exclude-category`/`--list-categories`)、`scaffold.py` | ✅ 33 条规则全部归入 16 类之一；✅ 支持中文类名与英文 alias、逗号/重复传参；✅ include/exclude 组合生效；✅ 0 条规则的分类仍出现在列表中；✅ 36 个测试文件全绿 |
| **B4** | **2026-11-28 扩展**（安全/模式/用户程序/PNPN/豁免） | `rules/impl/A09…A12_*.py`、`C01_*.py`、`D01_*.py`、`N01_*.py`、`R15_*.py`；`standards/{reserved_devices,safety_summary,safety_naming,safety_debug,opmode_config,user_program,pn_coupler,confirmed_ignore}.json`；`parse/lad.py` | ✅ 新增 8 条规则（A09–A12/C01/D01/N01/R15），总数 **29**；✅ 修复 LAD 星形连线 / Call 输出 / Rs 引脚 3 个解析缺陷；✅ 32 个测试文件全绿、`verify` exit 0；✅ D01 豁免清单可审计；✅ 真实工程 RF-PLC19 出报告 |
| **B5** | **A 类前 6 项**（评审表 18/26/44/45/54/61） | `rules/impl/A13_robot_safety_outputs.py`、`N02_block_naming.py`、`C02_robot_service.py`、`G01_graph_call.py`；`R10_finish_instruction.py`（补 44）；`standards/{robot_safety_outputs,user_program_naming,robot_service,graph_call}.json` | ✅ 新增 A13/C02/G01/N02，R10 增补 44，总数 **33**；✅ RF-PLC19：8 台机器人安全输出成对、10 个站名、8 台机器人服务调用、10 个 Graph 调用均通过；✅ 36 个测试文件全绿、`verify` exit 0 |
| **B6** | **P0-1 C03**（评审表 21/43） | `rules/impl/C03_call_pins.py`、`standards/call_pins.json`、`parse/graph.py`、`parse/lad.py` | ✅ 新增 C03，总数 **34**；✅ RF-PLC19：主 OB 调完 10 个站 Main；必填脚白名单为空时只出 info；✅ 契约外修复 Graph `Token/@Text` 与 SvCoil/IlCoil 条件（此前 403 步全“无动作”）；✅ 39 个测试文件全绿、`verify` exit 0 |
| **B7** | **P0-2 A14**（评审表 28） | `rules/impl/A14_safety_zone_devices.py`、`standards/safety_zone_devices.json`、`tests/test_rule_A14.py` | ✅ 新增 A14，总数 **35**；✅ RF-PLC19：6 区 / 8 台机器人 / 16 个安全输出；2 条跨区 OR 判 error（RF050/RF060，符合 P0-2 用户口径）；✅ 驱动器/阀岛待 PLC13 第二工程；✅ 40 个测试文件全绿 |
| **B8** | **P0-4 N01 扩**（评审表 30/32） | `rules/impl/N01_opmode_config.py`、`standards/opmode_config.json`、`tests/test_rule_N01.py` | ✅ 模式数量=10 校验；✅ 模式结构：10 组/80 块/560 调用，00/01/02/90 标准块齐全；✅ 报警完整性：10+10 项，每模式各一项且编号/plantIdentifier 唯一；✅ 5 处面板差异仍 error；⚠️ 四类功能信号名未给、报警文本待 HMI，只出 info |
| **B9** | **P0-3 A06 扩**（评审表 38） | `rules/impl/A06_safety_pin_values.py`、`standards/safety_pins.json`、`tests/test_rule_A06.py` | ✅ A06 增加 `zone_scope`：安全门 DIAG/ACK/IN 通道不得跨区复用，常量取值按区一致；✅ RF-PLC19：6 区/9 个 SFDOOR，跨区复用 0、常量区不一致 0；⚠️ SFDOOR 无 zone-stop/mode 管脚，只按可得的 DIAG/ACK/通道检查；✅ 242 个测试函数全绿 |
| **B10** | **P0-5 R16**（评审表 56） | `rules/impl/R16_robot_call_pins.py`、`standards/robot_call_pins.json`、`tests/test_rule_R16.py` | ✅ 新增 R16，总数 **36**；✅ RF-PLC19：8 台机器人、8 个控制调用、16 个故障调用、8 个消息调用；名称/车型/模式/故障必填脚全部连接；✅ 背景 DB 类型因接口 IR 未导出，只查实例名非空且为局部实例；✅ 41 个测试文件 / 250 个测试函数全绿 |
| **B11** | **P0-6 R17**（评审表 60） | `rules/impl/R17_robot_program_chain.py`、`standards/robot_program_chain.json`、`tests/test_rule_R17.py` | ✅ 新增 R17，总数 **37**；✅ RF-PLC19：8 台机器人程序号/应答/完成四项齐全；✅ `ActualStyle` 来源、`StartSendPgno` 写入/读取、`ACKFinishServic_Active`、`DoFinishSegment`、`JobFinish/FinishSeg` 全查；✅ 42 个测试文件 / 260 个测试函数全绿 |
| **B12** | **P0-7 G02**（评审表 63） | `rules/impl/G02_graph_steps.py`、`standards/graph_steps.json`、`tests/test_rule_G02.py` | ✅ 新增 G02，总数 **38**；✅ 空步/步号连续/孤立步/分支基数；✅ RF-PLC19：10 个 Graph，2 条 warn（RF070 步号缺 54、SimBegin/End 基数 4 vs 3）；✅ 步数范围未配置，只出 info；✅ 43 个测试文件 / 268 个测试函数全绿 |
| **B13** | **P0-8 C04**（评审表 66/70） | `rules/impl/C04_driver_calls.py`、`standards/driver_calls.json`、`tests/test_rule_C04.py` | ✅ 新增 C04，总数 **39**；✅ RF-PLC19：61B 8 个调用/8 实例，07B 0 对象 warning；✅ PLC13：07B 7 个调用/7 实例，61B 0 对象 warning；✅ 两个工程互补覆盖 61B/07B |
| **B14** | **P0-9 C05**（评审表 75） | `rules/impl/C05_conveyor_calls.py`、`standards/conveyor_calls.json`、`tests/test_rule_C05.py` | ✅ 新增 C05，总数 **40**；✅ RF-PLC19：7 个 StyleConvey，邻站/编号 0 违规；✅ PLC13：16 个，10/11 的 Pre_Transfer 未接，2 条 warn；⚠️ StyleConvey 无 HW_ID 管脚，硬件 ID 转人工/roller FB；✅ 45 个测试文件 / 278 个测试函数全绿 |
| **B15** | **P1-1 T01**（评审表 19/20） | `parse/tags.py`、`rules/impl/T01_tag_classification.py`、`standards/tag_rules.json`、`tests/test_rule_T01.py` | ✅ 新增 tags 解析（29 表 / 1112 变量）与 T01，总数 **41**；✅ RF-PLC19：DI 798/DO 291/M 20/T 3，类型/地址/名称 0 违规；⚠️ FDI/FDO 0 对象 info；✅ 46 个测试文件 / 287 个测试函数全绿 |
| **B16** | **P1-2 T02**（评审表 41/50） | `rules/impl/T02_style_valve_mapping.py`、`standards/valve_style.json`、`tests/test_rule_T02.py` | ✅ 新增 T02，总数 **42**；✅ 车型数组上界 [0..16] 6 个成员一致；✅ RF-PLC19：14 张阀岛表 / 855 变量，%I/%Q/V 0 违规；⚠️ 地址与图纸一致性人工；✅ 47 个测试文件 / 293 个测试函数全绿 |
| **B17** | **P1-3 D02**（评审表 17） | `rules/impl/D02_prodiag_modes.py`、`standards/prodiag_d02.json`、`tests/test_rule_D02.py` | ✅ 新增 D02，总数 **43**；✅ RF-PLC19：20 个 ProDiag 实例覆盖 OPMODE01–10，PD1+ROBPD1 成对，命名/路径一致，阀岛 Merr+Mtxt 齐全；⚠️ FB 内容/报警语义人工；✅ 48 个测试文件 / 300 个测试函数全绿 |
| **B18** | **焊装工艺 profile**（真实案例优化） | `profile.py`、`standards/profiles/{catalog,plc19_rf,plc13_ub,fe,mb,l3_front_dash_water_tank,l3_front_floor}.json`、`rules/naming.py`、`tests/test_profile.py` | ✅ `check --profile auto` 按工艺站标识自动识别 RF/UB；✅ RF/UB 已验证；FE/MB/L3 为 template，参数待导出实测；调整线不接；✅ UB profile 覆盖 5 模式、`91.UserDefine`、UB 安全区映射、子工位别名、诊断命名、GlobalDB 保持范围；✅ PLC13 由 **74 error/105 warn** 降至 **22 error/46 warn**；✅ RF 保持 **9 error/19 warn**；✅ 49 个测试文件 / 305 个测试函数全绿 |
| **B19** | **C06/C07 阀岛传感器与气缸互锁**（现场追加） | `rules/impl/C06_sensor_check_conditions.py`、`C07_valve_interlock_true.py`、`standards/valve_checks.json`、`tests/test_rule_C06.py`、`tests/test_rule_C07.py` | ✅ 新增 C06/C07，总数 **45**；✅ C06：传感器 `LSicar_PartPresent*` 必须在本块内配置 `interface.checkON/checkOFF`，RF-PLC19 发现 22 个传感器共 **44 条 error**（VU02/VU03 各 7 个、VU04/VU05 各 4 个）；✅ C07：79 个阀岛调用，`enableWork/enableHome` 直连 TRUE **0 处**；✅ 51 个测试文件 / 314 个测试函数全绿 |
| **B20** | **SICAR/EDDI 多标准框架隔离** | `frameworks.py`、`rules/base.py`、`rules/registry.py`、`rules/categories.py`、`profile.py`、`cli.py`、`standards/frameworks.json`、`standards/eddi/categories.json`、`tests/test_frameworks.py` | ✅ `check` 必须显式选择 `--standard`；✅ 规则、分类、参数与 profile 按框架隔离；✅ 现有规则归属 SICAR，EDDI 无配置时明确不运行 SICAR 规则；✅ 脚手架可指定框架 |
| **B21** | **本机只读 Web 工作台** | `web.py`、`web_ui/`、`profile.py`、`pyproject.toml`、`README.md`、`tests/test_web.py` | ✅ loopback 页面支持标准确认、解析/覆盖率报告、静态检查/报告与规则目录；✅ EDDI 无规则时禁用检查且不回退；✅ SICAR 与模板 profile 有适用边界确认；✅ 可选输入 SICAR 区—设备映射；✅ 同源/请求大小/内容类型门禁；✅ 不增加运行依赖；当阶段不含 TIA 导出操作（由 B22 增加） |
| **C-0** | **项目基础信息与因果链** | `projectinfo.py`、`standards/project_info.schema.json`、`standards/project_info.example.json`、`web.py`、`web_ui/`、`cli.py`、`tests/test_projectinfo.py`、`tests/test_web.py` | ✅ 工程师向导采集 PLC/OPMODE/安全区及相邻/工位/设备层级/PN 对端/硬件；校验数量、父子、双向邻接及唯一性；确认后版本化保存并与已导出块、DB、变量表对账；SICAR CLI/Web 检查缺少或未对账资料时停止；A06/A13/A14/C01/C02/N01/R15/R16/R17 接入已确认字段。⚠️ 未登记设备的全量自动发现仍受工程命名/导出覆盖限制；对账报告必须展示缺口，不得宣称完整硬件盘点。A14 区—设备映射通过项目信息登记，不再使用旧 `--zone-map` 参数 |
| **C-1** | **工程信息表格模板与反向生成** | `xlsx.py`、`projectinfo_tables.py`、`projectinfo_derive.py`、`web.py`、`web_ui/`、`standards/project_info.{schema,example}.json`、`tests/test_projectinfo_tables.py`、`tests/test_web_workbook.py` | ✅ 设备链路 `阀岛 → 阀片/传感器 → 气缸` 在页面预览且 Excel 设备表按链路排序（含只读层级/链路列）；✅ 8 个工作表模板可下载/导出/导入（纯标准库 xlsx，无第三方依赖）；✅ 新增 `hw_id`/`slot`/`channel`、`io_points`、`collision_zones`，校验引用、唯一性与跨表一致性，并以明细重算数量；✅ 从导出反向生成机器人/阀岛/传感器/阀片/干涉区/IO 草稿，无法推断项列为 gaps；✅ 自动补全 PLC 编号/TIA 版本、按“工位+VU 编号”匹配阀岛父链、按 SafetyZone 文本与工位启发式归属安全区，使草稿可通过对账保存；⚠️ 启发式归属会写入 gaps，仍需工程师按图纸复核确认，不得直接作为检查结论 |
| **C-2** | **可选 C# 导出器与 A/B 对比** | `tools/csharp/TiaExport.cs`、`tools/csharp/build.ps1`、`tools/compare_export.ps1`、`tests/`（无 Python 改动） | ✅ 单文件 C# 5 源码，用 Windows 自带 `csc.exe` 编译（零 SDK/NuGet 依赖）；✅ 同一源码对 V16/V17/V19 程序集**全部编译通过**（反射逐成员核对 API 面）；✅ 真实工程 A/B：625/5 计数一致、625 文件归一化 SHA256 全等、`--self-test` 13/13；✅ 修掉两个真实坑：C# 默认 MTA 导致 `new TiaPortal` 挂起（需 `[STAThread]`）、编译时引用/运行时 `--dll` 版本必须一致；⚠️ 性能无实质收益（PS 147.1s / C# 130.0s，属噪声），建议仅作为对照实现保留，不替换 PS 主线 |
| **B22** | **Web 端只读 SimaticML 导出与后端能力全覆盖** | `web.py`（`/api/tia/environments`、`/api/tia/export`、`/api/tia/export/status`、`/api/version-check`、`/api/verify`、`/api/rules/markdown`、`/api/newrule`）、`web_ui/`、`tests/test_web.py`、`README.md`、`AGENTS.md` | ✅ 页面可关联 `.ap16/.ap17/.ap19` 工程文件或只填工程目录（自动查找并识别版本），也可选择 Openness 版本或附着已打开实例；分发版内置 `tools/export_all.ps1`；✅ 后台线程调用 `tools/export_all.ps1`，轮询日志与状态，完成后自动填入导出目录；✅ 导出脚本写入 `.export-progress.json`（按对象计数 total/done/percent），前端显示百分比进度条与阶段；✅ 暴露脚本全部开关：`-WithDbSnapshot`、`-Plc`、`-WithAml`、`-ProjectNameLike`、`-Compile`（编译需单独授权，永不保存）；✅ 门禁：只读确认、同一时间仅一个导出任务、导出目录不得位于工程目录内、校验 DLL 文件名与 PowerShell 5.1 x64；✅ 导出后读取 `manifest.json` 汇总对象数与失败数；✅ 前端可直接运行 version-check、verify、rules --md、newrule，并支持 check 的 only/status/author/分类/排除分类筛选与规则目录状态筛选；✅ 不保存/不下载/不导入，导出结束释放实例；✅ 分发版内置 `standards/`、规则源码、`goldens/parse_baseline.json` 与 `tools/export_all.ps1`，`newrule` 在分发版中明确不可用；⚠️ 需 Windows + TIA + PowerShell 5.1，且工程须先在博途中编译并保存 |

**每完成一条**：更新 `goldens/parse_baseline.json` → 跑 `verify` → 在本文件 §10 打勾。

---

## 11. 禁止事项（会被打回）

1. 引入 pip 依赖
2. 写入/编译/保存工程
3. 按命名空间 URI 匹配
4. 静默吞掉解析失败
5. 把业务判断写进 `parse/`
6. 把 IR 换成 `dict`/裸 XML 传递
7. 复刻参考1 的 105 条规则
8. 提交 >50 MB 的导出物
9. 用 GUI 自动化操作 TIA Portal/PLC；允许的例外是本地 loopback Web 工作台：仅处理用户指定的工程与已导出文件、调用现有只读解析/检查 CLI，并可在用户显式确认后调用 `tools/export_all.ps1` 执行只读 SimaticML 导出。该导出不得编译、保存、下载、导入或写入 PLC，导出目录不得位于工程目录内，结束必须释放博途实例。服务必须只监听 `127.0.0.1`，不得开放到局域网或公网。

---

## 12. 多人协同：规则插件化（硬要求）

> 业务目标：**规则可以由不同同事并行开发、互不冲突、可独立评审与启停**，以便最快把规则库铺开。
> 这条要求**改变了规则层的架构**：规则不是"写在一个大文件里的 105 个函数"，而是"一条规则一个可独立交付的插件"。

### 12.1 一条规则 = 三个文件（铁律）

```
src/tia_review/rules/impl/N07_block_name_prefix.py    # 规则实现（唯一入口）
tests/test_rule_N07.py                                # 该规则的断言（≥2 条：正例+反例）
tests/fixtures/N07/                                   # 样本（正例不报 / 反例必报）
```

**禁止**：多条规则写进同一文件；维护中心注册表；在公共文件里 `import` 具体规则。

### 12.2 自动发现，零注册表

```python
# rules/registry.py —— 唯一加载器，永不因"新增规则"而修改
def discover(package: str = "tia_review.rules.impl") -> list[Rule]:
    out = []
    for info in pkgutil.iter_modules(importlib.import_module(package).__path__):
        mod = importlib.import_module(f"{package}.{info.name}")
        for obj in vars(mod).values():
            if isinstance(obj, type) and issubclass(obj, Rule) and obj is not Rule:
                out.append(obj())
    return out
```

→ 新人只**新增文件**，不改任何既有文件 → **git 零冲突**，这是能多人并行的前提。

### 12.3 规则必须自带元数据

```python
class Rule:
    id: str                    # "N07"，与文件名强一致
    title: str                 # 一句话说明
    level: str                 # "error" | "warn" | "info"
    framework: str             # "sicar" | "eddi"，必须归属一个标准框架
    category: str              # 所属框架的类别，见对应 categories.json
    checkpoints: list[int]     # 对应评审表项号，如 [18]
    basis: str                 # 依据（所属标准条款/教材页）
    author: str                # 作者（谁改谁负责）
    status: str = "draft"      # draft | review | enabled  ← 只有 enabled 计入清单与评分
    requires: tuple[str, ...] = ()   # 依赖的 IR 能力，如 ("graph",) 或 ("db",)
    def check(self, ctx: RuleContext) -> list[Finding]: ...
    def selftest(self) -> list[tuple[str, bool]]: ...   # 可选：正/反例自检
```

- `requires` 命中缺失能力时**跳过并记 warning**（"该规则需要 GRAPH 解析，本次未启用"），不静默、不算通过
- `status` 语义：`draft` 只在 `--status draft` 时跑；`review` 进评审但不算分；`enabled` 才进复核清单与评分

### 12.4 脚手架生成器（降低上手门槛）

```
python -m tia_review newrule N07 --standard sicar --title "块名前缀必须为 序号." --checkpoint 18 --level warn --author 张三
```
一次生成 §13.1 的三个文件，含可运行的空白 `check()` 与两条断言骨架。**新人 5 分钟能交一条。**

### 12.5 独立运行与独立验收

| 命令 | 用途 |
|---|---|
| `tia-review check --standard sicar --only N07` | 在指定标准中只跑一条规则（开发时用） |
| `tia-review check --standard sicar --status draft` | 跑该标准的草稿规则，不计分 |
| `tia-review check --standard sicar --author 张三` | 只看该标准下某人的规则 |
| `tia-review check --standard sicar --category safety` | **只跑该标准某类规则**（可重复/逗号分隔，支持中文名或 alias） |
| `tia-review check --standard sicar --exclude-category retention` | 排除该标准某类规则（降噪） |
| `tia-review check --standard sicar --list-categories` | 列出所选标准的分类及规则数（不跑检查） |
| `tia-review rules --md` | 扫描生成含标准归属的 `rules.md`（**不手写**） |

**准入条件（缺一不可）**：≥2 条断言（正例不报 + 反例必报）、元数据齐全、`requires` 声明正确、无硬编码常量。

### 12.6 常量外置（多人协作的另一个冲突源）

块号、块名、管脚名、阈值、允许常量一律进 `standards/*.json`，规则代码**禁止硬编码**。
标准改版时只改 JSON；多人同时新增常量时按 `standards/<类别>.json` 分文件，减少冲突。

规则分类按标准隔离：SICAR 分类登记在 `standards/categories.json`，EDDI 及其他标准登记在各自目录的 `categories.json`；规则元数据写所属标准中的 canonical 名称，命令行可用该标准的 alias（如 SICAR 的 `safety`/`robot`/`retention`）。新增分类先改对应框架的 categories JSON，再给规则补 `framework` 和 `category`。

### 12.7 PR 门禁

- **新增规则实现 PR 只新增规则/测试/fixture 文件**（`git diff --name-status` 里不得出现对既有规则实现的修改；`rules/registry.py`、`cli.py` 不得改动）。新增标准类别或参数时，先单独提交对应框架的 standards 配置，再开发规则。
- 规则文件名 `ID_关键词.py`，ID 与 `Rule.id` 一致；ID 全局唯一，分配表见 `standards/rule_ids.json`
- 改别人的规则必须在该 PR 里写明原因并 @ 原作者

---

## 13. 术语表

| 术语 | 含义 |
|---|---|
| 参考1 | 用户提供的 `PLC程序检查插件.exe` v1.13.0（105 条规则，闭源） |
| 评审表 | `参考1\离线评审标准.xlsx`，100 项 / 100 分 |
| 边界表 | `分析-评审表自动化覆盖边界.md`，逐项标注可自动/只能人工 |
| 固有缺口 | ProDiag 24 个块导不出（语言限制），非本工具缺陷 |
| 不静默 | 任何解析缺失必须产出一条 warning 或一个计数 |
| IR | `ir.py` 里的对象模型，跨层唯一接口 |
| 0 语句块 | 有网络但 `statements` 为空——当前 **30** 个 = 20 真空壳（永久 0）+ 10 GRAPH（语句在 `Block.graph`，不进 `networks`）；**已到底，不再追求清零** |


