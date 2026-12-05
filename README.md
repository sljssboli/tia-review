# tia-review

> **TIA Portal 工程静态检查工具**：把 PLC 工程只读导出为 SimaticML XML，离线解析成 IR，再用可插拔规则做合规检查。
>
> 当前已实现 T1TP 现场 SICAR 焊装规则；同时提供 SICAR/EDDI 相互隔离的标准框架入口。EDDI 规则集需依据 EDDI 标准和项目资料另行建立。

---

## 当前状态

| 项 | 数值 |
|---|---|
| 标准框架 | `sicar`（45 条 SICAR 规则）与 `eddi`（框架入口已建，规则/分类待梳理） |
| SICAR 规则 | **45 条**（`A01–A14`、`C01–C07`、`D01–D02`、`G01–G02`、`N01–N02`、`R01–R12`（R13 未使用）、`R14–R17`、`T01–T02`） |
| SICAR 规则分类 | **16 类**，支持 include / exclude 开关 |
| 测试 | **57 个测试文件**（pytest） |
| 依赖 | **零运行时依赖**（仅 Python 标准库）；开发测试可选安装 pytest |
| 实测工程 | TIA V19 / RF-PLC19：753 个 XML、9 928 条语句、299 个 DB |
| 规则清单 | 由 `python -m tia_review rules --md --out rules.md` 自动生成，勿手改 |

---

## 它能检查什么

| 范围 | 典型规则 |
|---|---|
| **安全程序（02.SafeOB）** | 安全区编号/框架/调用链、ESTOP1/SFDOOR/MUT_P 必填管脚与常量、安全 24V 输出、汇总覆盖与 `powerOn01` 链、实例/DB/诊断命名、调试位旁路 |
| **用户程序（05.UserProgram）** | 站结构（Main/Diag/Status/UserDefine）、Main 是否调完本组块、孤儿块、块号与名称前缀、机器人工艺位/工具号/干涉区 |
| **模式区配置（04.OpmodesConfig）** | 模式号/`opmodeNo`、面板号/结构下标、`startButtonOpmode` 面板集合、急停与 `allPermOk` 安全区映射、报警文本项、DryRun 互锁 |
| **PN/PN 安全交换** | `RCVDP`/`SENDDP` 首末网络位置、`LADDR`、`DP_DP_ID` 成对编码、收发字节互补 |
| **阀岛/气缸/传感器** | 传感器 `checkON`/`checkOFF` 条件、气缸打开/夹紧互锁不得直接接 `TRUE`、车型 IO 映射 |
| **断电保持** | MainDB 完成记忆、Graph 背景 DB、车型相关 DB 的 `Remanence` |
| **ProDiag** | 阀岛/机器人实例与 ProDiag 块一一绑定（块内容本身不检查） |
| **完成信号** | MemoryDisplay 调用、完工信号置复位/普通线圈是否混用、机器人上升沿 |
| **Graph** | 步/转换/分支/边结构与分支开闭基数校验 |
| **豁免清单** | 已人工确认的未支持元件（CONCAT/S_Move/BLKMOV/Graph marker）可审计地跳过；未确认的仍报警告 |

---

## 核心设计

| 设计 | 说明 |
|---|---|
| **只读** | 从不 Save / Download / Delete / Import；无界面直开 `.ap19`，结束只 `Dispose()` |
| **零依赖** | 只用 Python 标准库，现场机器不需要 pip |
| **命名空间无关** | 按 XML 本地名匹配；`FlgNet/v4→v5` 升级不会静默返回 0 条 |
| **不静默** | 任何“没解析出来”都落成 warning、计数或 `?`，绝不编造默认值 |
| **规则插件化** | 一条规则 = 一个文件；零注册表自动发现 → 多人并行零 git 冲突 |
| **IR 隔离** | `parse/*` 只产出 `ir.*`，`rules/*` 只消费 `ir.*`，不互传 XML 节点 |
| **可审计豁免** | `standards/confirmed_ignore.json` 记录确认人/时间/原因；未列入清单的元件仍报警 |

---

## 快速开始

### 环境

- Windows + **PowerShell 5.1 x64**（只有它能加载 Openness 程序集）
- Python **3.10+**（只用标准库）
- TIA Portal V16/V17/V19（Openness DLL 随安装提供）

### 1. 克隆

```powershell
git clone https://github.com/sljssboli/tia-review.git
cd tia-review
```

### 2. 只读导出

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\export_all.ps1 `
    -Out C:\tx\run1 `
    -Project "D:\2.项目\地区\程序检查\RF-PLC19_20261123_1038_V19\RF-PLC19_20261123_1038_V19.ap19"--> `
    -Dll "C:\Program Files\Siemens\Automation\Portal V19\PublicAPI\V19\Siemens.Engineering.dll"
```

> 也可以附着已打开的 TIA 实例：把 `-Project` 换成 `-ProjectNameLike "*PLC19*"`。
> 导出路径建议用短根（如 `C:\tx\...`），避免 Windows 260 字符限制。
> 脚本开头会自检宿主：非 PowerShell 5.1 x64 直接报错并给出正确命令行。
> 产出：`index.csv`、`manifest.json`、`export-log.txt`；带 `-Compile` 时另有 `compile-report.json`（逐块编译状态 + 每条编译消息）。

#### 可选：C# 导出器（A/B 验证）

同一套导出逻辑有一个 C# 对等实现（`tools/csharp/TiaExport.cs`），用于对照验证与性能比较。它**不是**运行必需项，Python 侧与规则层完全不依赖它。

```powershell
# 1) 编译：用 Windows 自带的 csc.exe，不装 .NET SDK、不用 NuGet
powershell -NoProfile -ExecutionPolicy Bypass -File tools\csharp\build.ps1 -AllVersions
#    或只编一个版本：-Dll "<...>\Portal V19\PublicAPI\V19\Siemens.Engineering.dll"

# 2) 单独跑
tools\csharp\bin\TiaExport-V19.exe --dll "<...>\V19\Siemens.Engineering.dll" `
    --out C:\tx\cs --project "D:\...\xxx.ap19"

# 3) 与 PS 版做 A/B（文件清单 + 逐文件 SHA256 + index 计数）
powershell -File tools\compare_export.ps1 -Project "D:\...\xxx.ap19" `
    -Dll "<...>\V19\Siemens.Engineering.dll" -Exe tools\csharp\bin\TiaExport-V19.exe `
    -WorkRoot C:\tx\ab
```

实测（`QrSicar_Demo-PLCXXX-CN_V19`，V19）：两版均为 **625 成功 / 5 失败**、625 个导出文件清单一致；每个 XML 只有 `<DocumentInfo><Created>` 时间戳不同，归一化后逐文件 SHA256 **全等**。耗时（同机各跑一次）：PS 147.1s / C# 130.0s（墙钟 195s / 176s），差异主要来自 TIA 打开工程的波动，**未见量级提升**——导出耗时由 TIA 自身主导。详见 `tools\csharp\TiaExport.cs` 头注释。

> 版本约束：C# exe 必须用**同一个** Openness 程序集编译与运行（V16/V17/V19 各自一份产物）；混用会打印版本不匹配警告。

### 3. 解析 + 覆盖率报告

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m tia_review parse  --in C:\tx\run1 --out model
python -m tia_review report --model model  --out rpt
```

产物：

- `model\project.json`、`model\blocks.jsonl`、`model\parse-report.json`
- `rpt\coverage.md`（先看缺口，再看结论）

### 4. 跑规则

> **标准适用性确认**：当前 45 条静态规则均按 T1TP 现场 SICAR 标准建立，适用于 SICAR 类焊装工程，不是通用 PLC 标准。运行前先确认目标工程确实采用这套标准，并选择对应工艺 profile；RF/UB profile 已验证，FE/MB/L3 仍是待实测模板。`--profile auto` 只选择 profile，不会确认项目标准。对话使用流程见 [AGENTS.md](AGENTS.md) §0.2。

```powershell
python -m tia_review check --standard sicar --in C:\tx\run1 `
  --project-info C:\tx\project-info.json --out 检查结果-全规则
```

产物：

- `检查结果-全规则\check-report.md`（人看）
- `检查结果-全规则\findings.csv`（机读，Excel 可开）

### 开发与测试

核心工具只依赖 Python 标准库。开发者可安装可编辑包及 pytest 测试依赖：

```powershell
python -m pip install -e ".[dev]"
python -m pytest
```

仓库 CI 在 Python 3.10 和 3.12 上运行同一套 pytest 测试，并验证 SICAR enabled 规则数与分类预留状态。

### 本机 Web 前端

可在浏览器中使用项目检查工作台。工作台可直接关联博途工程文件或**只填工程所在目录**（自动查找 `.ap16/.ap17/.ap19`）并调用内置的 `export_all.ps1` 执行**只读 SimaticML 导出**：默认不编译、不保存、不下载、不导入，导出结束即释放博途实例；导出的目录随后用于解析、反向生成与静态检查。导出面板开放脚本全部开关（DB 快照、PLC 过滤、AML、附着实例、编译），其中编译需单独授权且永不保存。前端同时提供 `version-check` 导出完整性自检、`verify` 基线校验、`rules --md` 规则清单、`newrule` 规则脚手架，以及 `check` 的 only/status/author/分类/排除分类筛选。导出需要 Windows、PowerShell 5.1 x64、已安装的 TIA Portal 与 Openness，并且工程已在博途中编译并保存；分发版已内置导出脚本、`standards/`、规则源码与解析基线，放到可写目录即可运行（`newrule` 规则脚手架需要源码仓库，分发版会明确提示不可用）。

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m tia_review.web
```

打开终端显示的 `http://127.0.0.1:8765`。服务仅监听本机地址；使用完成后回到终端按 `Ctrl+C` 停止。

前端包含标准确认、只读 SimaticML 导出、解析/覆盖率报告、静态检查与规则目录，并覆盖后端 CLI 的全部维护命令（version-check、verify、rules、newrule）。SICAR 检查前必须登记 PLC、工位、安全区与相邻关系、机器人、阀岛、传感器、阀片、气缸、OPMODE、PN/PN 对端和硬件信息；系统校验数量及父子关系，与导出内容对账后才允许保存并运行检查。项目信息以版本化 JSON 保存在导出目录之外，默认保存到已加入 `.gitignore` 的 `projects\`，并由 A06、A13、A14、C01、C02、N01、R15、R16、R17 等规则读取适用字段。

**设备链路与表格模板**：设备按 `阀岛 → 阀片 / 传感器 → 气缸` 通过 `parent` 形成链路，页面提供链路预览；表格模板包含“工程信息 / 安全区 / 工位 / 设备 / IO点位 / 干涉区 / PN对端 / 说明”工作表，可下载空白模板、导出当前表单、用 Excel/WPS 编辑后导入。新增字段包括设备 `hw_id`（硬件标识符/PN 设备名）、`slot`（槽位）、`channel`（通道），以及 `io_points`（机器人/阀岛/变频器 IO）与 `collision_zones`（机器人干涉区一对一登记）。**从工程反向生成表单**只做预填：机械手、阀岛、传感器、阀片、干涉区和阀岛/机器人 IO 可自动推导；PLC 编号/TIA 版本、阀岛父链与安全区归属会按程序/工位启发式补全，所有启发式项都列入“待补齐”，必须由工程师按图纸确认，不能直接当作检查结论。**只读导出**会按对象数写入进度文件，前端显示百分比进度条；导出过程中主要占用 CPU 的是 `Siemens.Automation.Portal`（无界面博途实例），PowerShell 只负责调度。

字段定义见 [`project_info.schema.json`](standards/project_info.schema.json)，示例 [`project_info.example.json`](standards/project_info.example.json) 仅用于参考，不能作为实际确认资料。切换标准或 profile 会重置确认状态。RF/UB profile 已验证；FE/MB/L3 模板需要明确确认仅用于试运行，结果不能视为已验证合规结论。EDDI 当前没有正式规则，前端不会回退运行 SICAR 规则。

---

## CLI 命令

| 命令 | 用途 |
|---|---|
| `tia-review version-check --in <导出目录>` | 检查命名空间指纹与导出完整性 |
| `tia-review parse --in <导出目录> --out <model>` | 解析成 IR（`blocks.jsonl` / `parse-report.json`） |
| `tia-review report --model <model> --out <rpt>` | 生成覆盖率与缺口报告 |
| `tia-review verify --model <model> --golden <json>` | 与解析基线逐项断言 |
| `tia-review check --standard sicar --in <导出目录> --project-info <确认 JSON> --out <rpt>` | 完成工程师项目确认并对账后运行 SICAR 规则 |
| `tia-review check --standard eddi --in <导出目录> --out <rpt>` | 运行 EDDI 规则；当前无规则时明确停止 |
| `tia-review check --standard sicar ... --project-info <确认 JSON> --profile <auto\|plc19_rf\|plc13_ub>` | 按已确认的 profile 覆盖 SICAR 项目参数（默认 auto） |
| `tia-review rules [--standard <sicar\|eddi>] [--md]` | 列出指定标准规则；省略标准时列出全部规则并显示归属 |
| `tia-review newrule <ID> --standard <sicar\|eddi> ...` | 在指定标准分类下生成规则三件套骨架 |

`check` 必须先选标准；SICAR 还必须传入经工程师确认、并与本次 profile 一致的项目信息 JSON。以下分类选项需附加完整的 `--in`、`--out` 与 `--project-info` 参数：

```powershell
--standard sicar --only A05                 # 只跑一条
--standard sicar --category 安全程序         # 只跑一类（中文名或 alias）
--standard sicar --exclude-category retention,finish
--standard sicar --status draft             # 只跑草稿规则
--standard sicar --author 张三
--standard sicar --list-categories          # 列出所选标准的分类及规则数
```

退出码：`0` 正常；`1` 完成但有 warning/未覆盖；`2` 参数错误；`3` 解析失败；`4` 存在 error 级 finding。

### 多标准框架隔离

- 当前 45 条规则全部属于 `sicar`；`eddi` 目前只有独立的框架注册和分类配置入口，尚无 EDDI 规则。
- 每条规则通过 `framework` 元数据归属标准；类别、参数 JSON 和 profile 目录也按标准隔离。
- `check` 必须传 `--standard sicar` 或 `--standard eddi`。EDDI 规则未建立时会明确提示无可运行规则，不会回退到 SICAR。
- SICAR 参数位于 `standards/*.json`，EDDI 参数与分类位于 `standards/eddi/`；新标准规则必须依据 EDDI 标准和项目证据建立，不能复制 SICAR 口径。

---

## 项目 profile（按焊装工艺段）

profile 按焊装车间的工艺段/层级组织，不是按 PLC 编号组织：

| profile | 适用 | 关键覆盖 |
|---|---|---|
| `plc19_rf` | L2 二级后地板 | 10 个 OPMODE、`90.*_UserDefine`、RF 安全区映射 |
| `plc13_ub` | L1 一级车身下部 | 5 个 OPMODE、`91.*_UserDefine`、UB 安全区映射、`UB055/UB065` 子工位 |
| `fe` | L2 二级机舱 | template：模式数/安全区/白名单待 FE 导出实测 |
| `mb` | L2 白车身主线 | template：侧围合拼、OPENGATE、顶盖、涂胶、门槛/shotgun、翼子板、大灯支架、四门铰链 |
| `l3_front_dash_water_tank` | L3 前挡板+水箱框架小岛 | template：待实测 |
| `l3_front_floor` | L3 前地板制造 | template：待实测 |
| `none` | 对比/调试 | 不套 profile，使用 `standards/` 默认值 |

> 调整线公司不接，不建 profile；`standards/profiles/catalog.json` 的 `excluded` 已登记。
> `auto` 只自动识别已验证的 RF/UB；FE/MB/L3 在参数补齐前需显式 `--profile fe` 等。

```powershell
# 默认自动识别
python -m tia_review check --standard sicar --in ..\导出-V19-PLC13 `
  --project-info ..\项目资料\plc13-ub.json --out rpt

# 强制指定；项目信息中的 profile 也必须是 plc13_ub
python -m tia_review check --standard sicar --in ..\导出-V19-PLC13 `
  --project-info ..\项目资料\plc13-ub.json --out rpt --profile plc13_ub
```

SICAR profile 文件在 `standards/profiles/*.json`，只覆盖 SICAR 的标准参数段（模式数、UserDefine、安全区映射、命名归一化、保持范围），**不改规则代码**。其他标准只能读取各自框架目录下的 profile，不得共用 SICAR profile。

## SICAR 规则清单（45 条）

| ID | 分类 | 规则 | 级别 |
|---|---|---|---|
| A01 | 安全程序 | 安全区编号从 01 连续，数量不超模板上限 | warn |
| A02 | 安全程序 | 安全区块编号与区号对应（10000+区号×1000+偏移） | warn |
| A03 | 安全程序 | 安全框架块与接口数据块齐全 | error |
| A04 | 安全程序 | 安全区调用链完整（_Call→In/Out，主块→全部 _Call） | error |
| A05 | 安全程序 | ESTOP1/SFDOOR/MUT_P 必填管脚完整 | error |
| A06 | 安全程序 | 系统块关键常量管脚取值 + 安全门按安全区区分 | warn |
| A07 | 安全程序 | 安全接口转换块 FC9900/FC9901 被调用 | warn |
| A08 | 安全程序 | 安全区输出块包含 `*_Safety_Power` | error |
| A09 | 安全程序 | 模板预留安全设备开关：未启用不检查，启用后必须实现 | info |
| A10 | 安全程序 | 汇总覆盖本区全部设备，安全电输出必须用 `powerOn01` | error |
| A11 | 安全程序 | 实例名 / DB 成员 / 诊断成员对应 | warn |
| A12 | 安全程序 | 安全程序内不得引用通用调试/屏蔽位 | warn |
| A13 | 安全程序 | 机器人急停/安全门安全输出必须成对且已赋值 | error |
| A14 | 安全程序 | 区域安全必须按安全区区分机器人/驱动器/阀岛的安全输出 | error |
| C01 | 程序块调用 | 用户程序站结构：Main 调完本组块、无孤儿、编号对应 | error |
| C02 | 机器人程序 | 机器人块必须调用机器人服务程序 | warn |
| C03 | 程序块调用 | OB/站 Main 调用完整；被调块必填管脚已连接（9 个站级核心脚） | info |
| C04 | 输送/驱动器 | 61B/07B 驱动器调用唯一、名称/关键管脚完善 | warn |
| C05 | 输送/驱动器 | 输送 FB 邻站状态/变量编号完善 | warn |
| C06 | 阀岛/气缸/传感器 | 传感器必须配置 checkON 与 checkOFF 条件 | error |
| C07 | 阀岛/气缸/传感器 | 气缸打开/夹紧互锁不得直接连接 TRUE | error |
| T01 | PLC变量 | PLC 变量分类、类型完整性、地址重复 | warn |
| T02 | 阀岛/气缸/传感器 | 车型最大数量/工位名、阀岛 IO 映射 | warn |
| D01 | 调试与屏蔽 | 已人工确认无需检查项（豁免清单） | warn |
| D02 | 报警与ProDiag | ProDiag 按 OPMODE 细分、IDB 命名、报警类别 | warn |
| G01 | Graph程序 | Graph 块必须被调用且关键管脚已连接 | error |
| G02 | Graph程序 | Graph 步数/空步/步号连续性/分支结构 | warn |
| N01 | 模式区配置 | 模式数量/面板映射/安全映射/报警完整性/DryRun 一致 | error |
| N02 | 命名与结构 | 用户程序块名必须含本站/设备标识 | error |
| R01 | 断电保持 | 工位 MainDB 完成记忆保持信号必须断电保持 | error |
| R02 | 断电保持 | Graph 背景 DB 除白名单外必须断电保持 | error |
| R03 | 报警与 ProDiag | 阀岛/机器人实例必须绑定对应 ProDiag | error |
| R04 | 安全程序 | 安全设备必须调用标准系统块 | error |
| R05 | 断电保持 | 车型相关数据块必须断电保持 | error |
| R06 | 机器人程序 | 机器人完工信号上升沿唯一且在最后 | error |
| R07 | 完成信号 | 完工信号必须由 MemoryDisplay FC 产生 | error |
| R08 | 安全程序 | 安全程序结构：三件套 + 系统块只在安全程序内 | error |
| R09 | 安全程序 | 阀岛安全 24V：安全不满足立即切断 | error |
| R10 | 完成信号 | 完工信号必须用置位/复位，且不得与普通线圈混用 | error |
| R11 | 机器人程序 | `RobotTechnology` 位定义 | warn |
| R12 | 机器人程序 | `Tool_NO` 位定义 | warn |
| R14 | 机器人程序 | 机器人干涉区一对一 | error |
| R15 | 硬件组态/网络 | PN/PN 耦合器：网络位置、LADDR、DP_DP_ID 成对 | error |
| R16 | 机器人程序 | 机器人调用块的名称/车型/模式/故障管脚完善 | warn |
| R17 | 机器人程序 | 机器人程序号发送/应答/完成链路完整 | warn |

完整元数据（评审项、作者、依赖）见 [`rules.md`](rules.md)。

---

## 16 类开关

命名与结构、程序块调用、安全程序、机器人程序、Graph 程序、输送/驱动器、
阀岛/气缸/传感器、完成信号、断电保持、PLC 变量、硬件组态/网络、报警与 ProDiag、
调试与屏蔽、模式区配置、AGV/物流接口、LineMES 能源采集。

```powershell
python -m tia_review check --standard sicar --list-categories
python -m tia_review check --standard sicar --in C:\tx\run1 --out rpt --category safety
python -m tia_review check --standard sicar --in C:\tx\run1 --out rpt --exclude-category retention,finish
```

分类常量见 [`standards/categories.json`](standards/categories.json)。

---

## 写一条新规则

```powershell
python -m tia_review newrule A14 --standard sicar --title "规则一句话" --checkpoint 65 `
    --level warn --basis "标准条款" --author 你的名字
```

一条规则 = 三个文件：

```text
src/tia_review/rules/impl/A13_关键词.py   # 实现（唯一入口）
tests/test_rule_A13.py                    # 断言：正例不报 + 反例必报
tests/fixtures/A13/                       # 样本（可选，小样本 < 50 KB）
```

规则元数据必须写全：`id / framework / title / level / category / checkpoints / basis / author / status / requires`。
新增规则**只加文件、不改既有文件**；`rules/registry.py` 自动发现。

---

## 输出与判读

| 文件 | 内容 |
|---|---|
| `model/parse-report.json` | 块数、语句数、未支持元件、未解析条件、0 语句块、解析失败 |
| `rpt/coverage.md` | 覆盖率与缺口（先看这个） |
| `检查结果-全规则/check-report.md` | 每条规则的发现（MD） |
| `检查结果-全规则/findings.csv` | 标准、规则、级别、块、评审项、问题、证据（CSV） |

- **error**：确定的违规，需修。
- **warn**：需人工确认的偏差/风险。
- **info**：检查通过、匹配数量、或“无法判定”的说明。
- 规则必须输出“匹配到 N 个对象”；0 个对象不能算通过。
- 表达式解析失败返回 `?`，规则遇到 `?` 判“无法判定”，不得当通过或违规。

---

## 目录结构

```text
src/tia_review/
├─ ir.py                冻结的 IR 契约（Operand/Pin/Call/Network/Block/Graph）
├─ xmlio.py             命名空间无关的 XML 读取 + 版本自检
├─ project.py           导出目录 → Project
├─ parse/               blocks(唯一分派) / lad / stl / scl / graph / dbview / tags
├─ rules/               base / registry(自动发现) / categories / consts / safety_util / impl
├─ report/              覆盖率与缺口
├─ scaffold.py          newrule 模板
├─ verify.py            基线断言
└─ cli.py               version-check / parse / report / verify / check / rules / newrule

standards/              规则常量（块号、管脚、分类、豁免清单、PN/PN）+ profiles/ + eddi/
tools/                  只读导出脚本（PowerShell 5.1）
tests/                  54 个测试文件 / 352 个测试函数（规则正反例 + LAD 连线 + Graph 动作 + 分类）
goldens/                解析基线
评审表分析-20261128/    100 项评审表覆盖矩阵、A2 执行计划/台账、P0 五份口径确认单
```

---

## 已知边界

| # | 边界 | 说明 |
|---|---|---|
| 1 | **FOB 可能导不出** | TIA 对 `FOB_Rtg1 50ms` 可能直接拒绝导出；项目可用 `fob_check=false` 关闭检查 |
| 2 | **ProDiag 内容不检查** | 只查绑定关系；24 个 ProDiag 块因 TIA 语言限制本身导不出 |
| 3 | **无硬件组态/HMI** | 无法验证 F-DI 1oo2、ET200SP 从站类型、HMI 变量连接、物理地址与设备铭牌对应 |
| 4 | **解析缺口** | `CONCAT`/`S_Move`/`BLKMOV` 在部分工程已人工确认（D01 豁免）；`Add`/`Sub`/`Sf`/`Sd`/未解析条件仍可能为 `?` |
| 5 | **Graph 只做结构校验** | 不仿真步序/时序语义 |
| 6 | **工艺合理性** | 联锁时序、安全响应时间、机器人示教逻辑仍需人工评审 |
| 7 | **豁免清单要复核** | `standards/confirmed_ignore.json` 的记录应随项目/标准更新，不能一劳永逸 |

---

## 文档

| 文档 | 内容 |
|---|---|
| [`AGENTS.md`](AGENTS.md) | 开发契约：只读、零依赖、IR、34 条实测坑、任务表 |
| [`rules.md`](rules.md) | 规则清单（自动生成） |
| [`标准拆解-PLC重点逻辑规范V1.3.md`](标准拆解-PLC重点逻辑规范V1.3.md) | 标准条文 → 可判定规则的 A/B/C/D 分流 |
| [`交付说明.md`](交付说明.md) | 包内容导览 |

---

## 许可

代码采用 [MIT](LICENSE)。

文档中引用的行业标准条款仅用于技术说明，**版权归原标准发布方**；如需按其编写企业规则，请以正式标准文本为准。

