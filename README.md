# tia-review

> **TIA Portal 静态规则检查工具** —— 把 PLC 工程导出为 SimaticML XML，用可插拔的静态规则做合规检查。
>
> 面向焊装线 SICAR 类工程：断电保持、ProDiag 绑定、安全程序、GRAPH 流程、机器人管脚等。

**当前状态**：21 条规则、16 类开关、124 条断言、零第三方依赖。在真实工程（TIA V19，753 个 XML、9 928 条语句、299 个 DB）上**0 错误**。

---

## 为什么不用现成工具

| 现成方案 | 问题 |
|:--|:--|
| TIA Openness 自带的检查 | 只能查"能不能编译"，查不了规范符合性 |
| 商业静态检查插件 | 规则黑盒、噪声极大（实测某插件 8 432 条告警里 97% 是噪声），且不能按企业标准改 |
| 人工评审 | 100 项评审表，人工要 2–3 天/工程 |

本工具的目标是：**规则可自己写、结论可复现、噪声可控**。

---

## 核心设计

| 设计 | 说明 |
|:--|:--|
| **只读** | 从不 Save / Download / Delete 工程；无界面直开 `.ap19`，不开博图也能导 |
| **零依赖** | 只用 Python 标准库，现场机器不需要 pip |
| **命名空间无关** | 按 XML 本地名匹配，`FlgNet/v4→v5` 升级不会静默返回 0 条 |
| **不静默** | 任何"没解析出来"都落成 warning 或计数，绝不编造默认值 |
| **规则插件化** | 一条规则 = 一个文件；零注册表自动发现 → 多人并行零 git 冲突 |
| **IR 隔离** | 解析层只产出 `ir.*`，规则只消费 `ir.*`，不碰 XML |

---

## 快速开始

```powershell
# 1) 全量导出工程（PowerShell 5.1 x64，不需要先开博途）
powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\export_all.ps1 `
    -Out C:\tx\run1 -ProjectNameLike "*PLC19*" `
    -Dll "C:\Program Files\Siemens\Automation\Portal V19\PublicAPI\V19\Siemens.Engineering.dll"

# 2) 解析成模型
$env:PYTHONPATH = "<repo>\src"
python -m tia_review parse --in C:\tx\run1 --out model

# 3) 跑规则
python -m tia_review check --in C:\tx\run1 --out 检查结果-全规则

# 4) 看结果
#    检查结果-全规则\check-report.md   （人看）
#    检查结果-全规则\findings.csv      （机读，Excel 可开）
```

---

## 内置规则（21 条）

| ID | 规则 | 依据（SICAR 逻辑规范） |
|:--|:--|:--|
| A01 | 安全区编号必须从 01 连续，数量不超模板上限 | 02.SafeOB 解析 A02/A03 |
| A02 | 安全区块编号必须与区号对应 | 02.SafeOB 解析 A20 |
| A03 | 安全框架块与接口数据块必须齐全 | A10 / A14 / A22 |
| A04 | 安全区调用链必须完整 | A15 / A16 / A18 |
| A05 | 安全设备系统块必填管脚必须完整 | A05–A08 |
| A06 | 安全设备系统块关键常量取值必须符合标准 | A09 |
| A07 | 安全接口转换块（FC9900/FC9901）必须被调用 | A19 |
| A08 | 安全区输出块必须包含安全 24V 输出 | A11 |
| R01 | 工位 MainDB 完成记忆保持信号必须断电保持 | 8.13-3 |
| R02 | Graph 背景 DB 除 7 项白名单外必须断电保持 | 8.13-1 |
| R03 | 工位程序下阀岛/机器人实例必须绑定 ProDiag | 评审项 61 |
| R04 | 安全设备必须调用标准系统块（ESTOP1 / MUT_P / SFDOOR） | 4.1.1 / 4.2.1 / 4.3.1 / 4.4.1 |
| R05 | 车型相关数据块必须断电保持 | 8.13-2 |
| R06 | 机器人完工信号上升沿必须唯一且在最后 | 8.7-1 |
| R07 | 完工信号必须由 MemoryDisplay FC 产生 | 8.7 |
| R08 | 安全程序结构：分区三件套 + 系统块只在安全程序内 | 第 4 章 |
| R09 | 阀岛安全 24V 输出：安全不满足必须立即切断 | 8.12 要求 1/3 |
| R10 | 完工信号必须用置复位指令且不得混用 | 6.1.2 |
| R11 | `RobotTechnology` 必须符合位定义 | 5.7 |
| R12 | `Tool_NO` 必须符合位定义 | 5.8 |
| R14 | 机器人干涉区必须一对一 | 5.4 |

---

## 按类开关（降噪）

16 类规则可按项目范围开/关，避免“全量跑”产生无关告警：

```powershell
# 列出 16 类及规则数
python -m tia_review check --list-categories

# 只跑安全程序（中文名或英文 alias 都行）
python -m tia_review check --in C:\tx\run1 --out rpt --category safety

# 排除断电保持 + 完成信号
python -m tia_review check --in C:\tx\run1 --out rpt --exclude-category retention,finish
```

分类：命名与结构、程序块调用、安全程序、机器人程序、Graph程序、输送/驱动器、
阀岛/气缸/传感器、完成信号、断电保持、PLC变量、硬件组态/网络、报警与ProDiag、
调试与屏蔽、模式区配置、AGV/物流接口、LineMES能源采集。

规则元数据用 canonical 中文名；命令行 alias 见 `standards/categories.json`。

---

## 写一条新规则（多人协同）

```powershell
# 领号（standards\rule_ids.json 里有 next_free）
python -m tia_review newrule R15 --title "规则一句话" --checkpoint 65 `
    --level warn --basis "标准条款" --author 你的名字

# 实现 check() 后单跑
python -m tia_review check --in <导出目录> --out rpt --only R15 --status draft
```

**一条规则 = 三个文件**：

```
src/tia_review/rules/impl/R15_关键词.py   # 实现（唯一入口）
tests/test_rule_R15.py                    # 断言：正例不报 + 反例必报
tests/fixtures/R15/                       # 样本
```

新增规则**只加文件、不改既有文件** → 多人并行零冲突。

---

## 目录

```
src/tia_review/
├─ ir.py              冻结的 IR 契约
├─ xmlio.py           命名空间无关的 XML 读取 + 版本自检
├─ parse/             blocks(分派) / lad / stl / scl / graph / dbview
├─ rules/             base / registry(自动发现) / categories(16 类) / consts / safety_util / impl(21 条规则)
├─ report/            覆盖率与缺口报表
└─ cli.py             version-check / parse / report / verify / check / rules / newrule

standards/            规则常量（改标准不必改代码；含 categories.json）
tools/                只读导出脚本（PowerShell）
tests/                124 条断言
```

---

## 已知边界

| # | 边界 | 说明 |
|--:|:--|:--|
| 1 | ProDiag 的 FB/DB 内容不检查 | 只查绑定关系；且 24 个 ProDiag 块因 TIA 语言限制**导不出** |
| 2 | 未解析条件 16 / 9 928（0.16%） | 均为并行分支（`OpenCon`）结构，已显式标记而非静默 |
| 3 | HMI 画面未纳入 | 无 HMI 解析能力，属独立工作量 |
| 4 | 组合逻辑的工艺合理性 | 语义级，仍需人工评审 |

详见 [整理-文件清单与冲突清单.md](整理-文件清单与冲突清单.md) 与 [AGENTS.md](AGENTS.md) 的 29 条实测坑。

---

## 文档

| 文档 | 内容 |
|:--|:--|
| [AGENTS.md](AGENTS.md) | 开发契约：6 条硬规则、IR 契约、29 条实测坑、任务表 |
| [检查报告-静态规则总报告.md](检查报告-静态规则总报告.md) | 一次完整检查的结论与证据 |
| [检查报告-安全类规则.md](检查报告-安全类规则.md) | A01–A08 安全类规则专项结论（含 PLC13 真发现） |
| [导出-安全程序静态规则.md](导出-安全程序静态规则.md) | 安全类规则规格、管脚常量与不覆盖清单 |
| [标准拆解-PLC重点逻辑规范V1.3.md](标准拆解-PLC重点逻辑规范V1.3.md) | 标准条文 → 可判定规则的 A/B/C/D 分流方法 |
| [开发说明-模块实现规格.md](开发说明-模块实现规格.md) | 模块级实现规格 |
| [交付说明.md](交付说明.md) | 包内容导览 |

---

## 许可

代码采用 [MIT](LICENSE)。
文档中引用的行业标准条款仅用于技术说明，**版权归原标准发布方**；如需按其编写企业规则，请以正式标准文本为准。
