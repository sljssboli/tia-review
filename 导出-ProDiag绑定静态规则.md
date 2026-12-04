# ProDiag 绑定 · 静态规则导出（MD）

> 适用范围：客户焊装 S7-1500（SICAR 标准）工位程序下的**阀岛**与**机器人**实例
> 规则来源：[R03 规则实现](../src/tia_review/rules/impl/R03_prodiag_binding.py) + [standards/prodiag.json](../standards/prodiag.json)
> 判定依据数据：TIA Openness 全量导出 XML 中的 `InstanceDB/AttributeList/AssignedProDiagFB`
>
> **范围声明（2026-12-04）**：本文只覆盖 R03 的阀岛/机器人实例绑定口径；ProDiag OPMODE 与报警分类见 D02，完整清单以 [`rules.md`](rules.md) 为准。

---

## 0. 一句话结论

**检查的是一件很简单的事**：工位程序下每个阀岛、每个机器人的 FB/DB 实例，**都必须已经绑定了对应的 ProDiag 块**，而且绑定要和工位对得上。

**不检查 ProDiag 块本身的内容**（FB/DB 是按工位手工创建的），也**不追究历史遗留的 ProDiag 块**。

---

## 1. 规则清单

| ID | 规则名 | 级别 | 评审项 | 状态 | 对象数量 | 当前结果 |
|:--|:--|:--|:--|:--|--:|:--|
| **R03** | 工位程序下的阀岛与机器人实例必须绑定对应 ProDiag 块（一一对应） | error | 61 | enabled | 25 个实例 | **25/25 已绑定；0 错误；2 条命名遗留提示** |

---

## 2. 判定所依赖的技术事实

| # | 事实 | 说明 |
|:--|:--|:--|
| 1 | 绑定写在 **实例 DB** 上 | `<SW.Blocks.InstanceDB><AttributeList><AssignedProDiagFB>Opmode01_RF010_FLPD1</AssignedProDiagFB>` |
| 2 | 实例 DB 的根标签是 `SW.Blocks.InstanceDB` | 不是 `GlobalDB`；块名/块号在 `AttributeList` 里 |
| 3 | 命名规律（实测稳定） | 阀岛 ProDiag = `OpmodeNN_<工位>PD1`；机器人 ProDiag = `OpmodeNN_<工位>ROBPD1` |
| 4 | 全工程绑定总数 | **80 处**非空（含通用 `Diag_PrD` 22 处、`General_PrD` 5 处） |
| 5 | 范围限定 | 只查**工位程序下**的实例（名字或路径含 `RF数字`）；`Global_Robot_*` 等全局共享块**不在范围** |

---

## 3. 对象识别

| 类别 | 识别关键字（实例名） | 期望绑定的 ProDiag 后缀 |
|:--|:--|:--|
| **阀岛** | `_VU`、`MKG`、`_M3_` | `PD1`（如 `Opmode01_RF010_FLPD1`） |
| **机器人** | `_R01` / `_R02` / `_R03` / `_R04`、`_Robot` | `ROBPD1`（如 `Opmode03_RF020ROBPD1`） |

> 关键字全部在 [standards/prodiag.json](../standards/prodiag.json) 里，改标准不必改代码。

---

## 4. 判定表

| # | 情形 | 判定 | 级别 |
|--:|:--|:--|:--|
| 1 | 实例 DB 的 `AssignedProDiagFB` 为空 | **未绑定** | **error** |
| 2 | 绑定的 ProDiag 属于**别的工位**且 Opmode 号也不同 | **绑错工位** | **error** |
| 3 | 绑定的 ProDiag 工位名不同，但**所在组与目标的 Opmode 号一致** | **疑似块名遗留** | **warn** |
| 4 | 绑定目标不含工位标识 | 提示 | warn |
| 5 | 绑定的后缀与类别不符（阀岛绑到 `ROBPD1`） | 提示 | warn |

---

## 5. 当前实测结果

```
扫描 DB : 299
运行规则 : R01 / R02 / R03
结论    : 错误 0 / 警告 2 / 提示 2

[warn] Inst11.+RF010_VU01            疑似块名遗留：绑定到 'Opmode02_RF020PD1'
[warn] Inst30.+RF010_M3_SlidingTable 疑似块名遗留：绑定到 'Opmode02_RF020PD1'
[info] 全工程: 阀岛/机器人实例 25 个，已绑定 25 个
```

**核心结论：25 个阀岛/机器人实例，25 个全部已绑定，没有空着没绑的。**

### 5.1 两条 warn 的实情

| 块 | 所在组 | 绑定目标 | 判断 |
|:--|:--|:--|:--|
| `Inst11.+RF010_VU01` | `OPMode02+RF010上件口` | `Opmode02_RF020PD1` | 组名 Opmode 号 = **02**，与目标一致；块名里的 `RF010` 疑为历史遗留 |
| `Inst30.+RF010_M3_SlidingTable` | `OPMode02+RF010上件口` | `Opmode02_RF020PD1` | 同上 |

> 如果这两个块确认属于 **RF010**（应绑 `Opmode01_RF010_FLPD1`），则应升级为 error。**待确认。**

---

## 6. 绑定关系全景（25 个实例，逐个列出）

| 工位 | 类别 | 实例 DB | 绑定的 ProDiag |
|:--|:--|:--|:--|
| RF010_FL | 阀岛 | `Inst30.+RF010_FL_MKG` | `Opmode01_RF010_FLPD1` |
| RF010_FL | 阀岛 | `Inst11.+RF010_FL_VU01` | `Opmode01_RF010_FLPD1` |
| RF010_FL | 阀岛 | `Inst12.+RF010_FL_VU02` | `Opmode01_RF010_FLPD1` |
| RF010（±） | 阀岛 | `Inst30.+RF010_M3_SlidingTable` | `Opmode02_RF020PD1` ⚠️ |
| RF010（±） | 阀岛 | `Inst11.+RF010_VU01` | `Opmode02_RF020PD1` ⚠️ |
| RF020 | 机器人 | `Inst50.+RF020_R01` | `Opmode03_RF020ROBPD1` |
| RF020 | 机器人 | `Inst51.+RF020_R02` | `Opmode03_RF020ROBPD1` |
| RF020 | 阀岛 | `Inst11.+RF020_VU01` | `Opmode03_RF020PD1` |
| RF020 | 阀岛 | `Inst12.+RF020_VU02` | `Opmode03_RF020PD1` |
| RF020 | 阀岛 | `Inst13.+RF020_VU03` | `Opmode03_RF020PD1` |
| RF020 | 阀岛 | `Inst14.+RF020_VU04` | `Opmode03_RF020PD1` |
| RF020 | 阀岛 | `Inst15.+RF020_VU05` | `Opmode03_RF020PD1` |
| RF030_R1 | 机器人 | `Inst50.+RF030_R01` | `Opmode04_RF030_R1ROBPD1` |
| RF040 | 阀岛 | `Inst11.+RF040_VU01` | `Opmode05_RF040PD1` |
| RF050_R1 | 机器人 | `Inst50.+RF050_R01` | `Opmode06_RF050_R1ROBPD1` |
| RF060 | 阀岛 | `Inst11.+RF060_VU01` | `Opmode07_RF060PD1` |
| RF060_R1 | 机器人 | `Inst50.+RF060_R01` | `Opmode08_RF060_R1ROBPD1` |
| RF070_FL | 阀岛 | `Inst30.+RF070_FL_M3_SlidingTable` | `Opmode10_RF070_FLPD1` |
| RF070_FL | 阀岛 | `Inst11.+RF070_FL_VU01` | `Opmode10_RF070_FLPD1` |
| RF070_FL | 阀岛 | `Inst12.+RF070_FL_VU02` | `Opmode10_RF070_FLPD1` |
| RF070 | 机器人 | `Inst50.+RF070_R01` | `Opmode09_RF070ROBPD1` |
| RF070 | 机器人 | `Inst51.+RF070_R02` | `Opmode09_RF070ROBPD1` |
| RF070 | 机器人 | `Inst52.+RF070_R03` | `Opmode09_RF070ROBPD1` |
| RF070 | 阀岛 | `Inst11.+RF070_VU01` | `Opmode09_RF070PD1` |
| RF070 | 阀岛 | `Inst12.+RF070_VU02` | `Opmode09_RF070PD1` |

**分布**：阀岛 16 个、机器人 9 个；涉及 9 个工位。

---

## 7. 明确不检查的内容（边界）

| # | 不检查 | 原因 |
|--|:--|:--|
| 1 | **ProDiag 的 FB / DB 内容** | 按工位手工创建，内容不评审 |
| 2 | 历史遗留的 ProDiag 块（建了但没人用） | 例：`Opmode02_RF020ROBPD1` 是机器人挪到 Opmode03 后的残留，**不算问题** |
| 3 | `Global_Robot_Config/Fault/FrPLC/State/ToPLC` 等全局共享块 | 不属于工位程序下的实例 |
| 4 | 通用 `Diag_PrD` / `General_PrD` 的绑定对象 | 它们是全局诊断，不按工位判定 |
| 5 | 阀岛/机器人之外的 FB（如搬运、缓存） | 本规则只管这两类 |

---

## 8. 复现方式

```powershell
$env:PYTHONPATH = "C:\Users\yhuk\Desktop\工具\src"
# 只跑 ProDiag 绑定
python -m tia_review check --in C:\tx\run1 --out 检查结果-全规则 --only R03
# 三条规则一起跑
python -m tia_review check --in C:\tx\run1 --out 检查结果-全规则
```

产物：`check-report.md`（人看）+ `findings.csv`（机读，UTF-8-BOM，Excel 直接开）。

---

## 9. 待确认

| 项 | 现象 | 需确认 |
|:--|:--|:--|
| `Inst11.+RF010_VU01`、`Inst30.+RF010_M3_SlidingTable` | 块名含 RF010，所在组 `OPMode02+RF010上件口`，绑定 `Opmode02_RF020PD1` | 属于 **Opmode02 工位**（则现状正确，保留 warn）还是**确属 RF010**（则应改绑 `Opmode01_RF010_FLPD1`，升级为 error）？ |
