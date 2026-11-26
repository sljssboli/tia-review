# 解析覆盖率报告

- TIA 版本：**V19**
- 命名空间：`BlockTypeSupervisions v3`、`FlgNet v5`、`Graph v5`、`Interface v5`、`StatementList v5`、`StructuredText v4`
- 导出 XML：**753** 个；代码块 **206** 个
- 语句总数：**9928**（EMPTY 0、GRAPH 0、LAD 6248、SCL 150、STL 3530）
- 网络总数：**3237**（EMPTY 230、GRAPH 10、LAD 2898、SCL 8、STL 91）

## 1. 块语言分布

| 语言 | 块数 |
|---|---:|
| LAD | 161 |
| F_LAD | 22 |
| GRAPH | 10 |
| STL | 7 |
| SCL | 6 |

## 2. 有网络但 0 语句

共 **30** 个。

| 块 | 网络数 | 内容 |
|---|---:|---|
| 02.+RF010_Status | 1 | EMPTY |
| 80.+RF010_FL_Graph01 | 1 | GRAPH |
| 80.+RF030_R1_Graph01 | 1 | GRAPH |
| 80.+RF040_Graph01 | 1 | GRAPH |
| 80.+RF050_R1_Graph01 | 1 | GRAPH |
| 80.+RF060_Graph01 | 1 | GRAPH |
| 80.+RF060_R1_Graph01 | 1 | GRAPH |
| 80.+RF070_FL_Graph01 | 1 | GRAPH |
| 80.+RF070_Graph01 | 1 | GRAPH |
| 81.+RF020_Graph02_A面 | 1 | GRAPH |
| 82.+RF020_Graph03_B面 | 1 | GRAPH |
| 90.+RF010_FL_UserDefine | 1 | EMPTY |
| 90.+RF010_UserDefine | 1 | EMPTY |
| 90.+RF020_UserDefine | 1 | EMPTY |
| 90.+RF030_R1_UserDefine | 1 | EMPTY |
| 90.+RF040_UserDefine | 1 | EMPTY |
| 90.+RF050_R1_UserDefine | 1 | EMPTY |
| 90.+RF060_UserDefine | 1 | EMPTY |
| 90.+RF070_FL_UserDefine | 1 | EMPTY |
| 90.+RF070_UserDefine | 1 | EMPTY |
| COMPLETE RESTART | 1 | STL |
| CYCL_FLT | 1 | EMPTY |
| CYC_INT2 | 1 | EMPTY |
| CyclicInterupt100MS_OB | 1 | EMPTY |
| I/O_FLT1 | 1 | STL |
| I/O_FLT2 | 1 | STL |
| MOD_ERR | 1 | STL |
| PNDD_IL_Diag_V1_11 | 0 |  |
| PROG_ERR | 1 | EMPTY |
| RACK_FLT | 1 | STL |

其中**不为空**但产出 0 语句的网络：**250** 个

| 块 | 网络 | 原因 |
|---|---:|---|
| 01.+Production | 4 | CTU |
| 01.+Production | 5 | CTU |
| 01.+Production | 6 | CTU |
| 01.+Production | 7 | CTU |
| 01.+Production | 8 | CTU |
| 01.+Production | 9 | CTU |
| 01.+Production | 10 | CTU |
| 01.+Production | 11 | CTU |
| 01.+Production | 12 | CTU |
| 01.+Production | 13 | CTU |
| 01.+Production | 14 | CTU |
| 01.+Production | 15 | CTU |
| 01.+Production | 16 | CTU |
| 01.+Production | 17 | CTU |
| 01.+Production | 18 | CTU |
| 01.+Production | 19 | CTU |
| 01.+Production | 20 | CTU |
| 01.+Production | 21 | CTU |
| 01.+Production | 22 | CTU |
| 01.+Production | 23 | CTU |
| 01.+Production | 24 | CTU |
| 01.+Production | 25 | CTU |
| 01.+Production | 26 | CTU |
| 01.+Production | 27 | CTU |
| 01.+Production | 30 | Add |
| 01.+Production | 31 | Sub |
| 01.+Production | 32 | Sub |
| 01.+Production | 33 | Add |
| 01.+Production | 34 | Add |
| 01.+Production | 35 | Add |
| … | | 另有 220 条 |

## 3. 未支持元件（Top 20）

| 元件 | 次数 |
|---|---:|
| CONCAT | 323 |
| Mux | 127 |
| S_Move | 85 |
| Add | 71 |
| T_COMP | 71 |
| BLKMOV | 62 |
| Jump | 56 |
| Inc | 48 |
| SCATTER | 39 |
| PCoil | 27 |
| CTU | 24 |
| Convert | 23 |
| ESTOP1 | 19 |
| GATHER | 18 |
| GetSymbolName | 16 |
| T_CONV | 13 |
| NBox | 11 |
| T_SUB | 11 |
| (graph-parser-not-implemented) | 10 |
| FILL | 10 |

## 4. GRAPH

- 块：**10**
- 步 403 / 转换 405 / 分支 30 / 边 863
- 转换条件：**405/405** 已提取
- 校验未通过：**1** 个块
  - `80.+RF070_Graph01`：W-GRAPH:W012:SimBegin#9 card 4 vs SimEnd#11 card 3

## 5. 数据块

- DB 总数：**299**；含保持成员的 DB：49
  - `SW.Blocks.GlobalDB`：130
  - `SW.Blocks.InstanceDB`：169

## 7. 与基线对比

| 指标 | 基线 | 当前 | 变化 |
|---|---:|---:|---:|
| 代码块 | 206 | 206 | —0 |
| 语句总数 | 9928 | 9928 | —0 |
| 网络总数 | 3237 | 3237 | —0 |
| 0 语句块 | 30 | 30 | 0 |

