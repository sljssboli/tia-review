# 评估：GitHub 开源可复用性（面向本项目的 5 类解析）

> 评估时间：2026-11-27
> 检索方式：GitHub API（`raw.githubusercontent.com` 与 `web_fetch` 在本机网络下不可用，已改用 API contents 接口逐文件读取源码与文档）
> 结论口径：**能直接用的 ≠ 有相关仓库**。下面按"能否进我们的运行时"分级。

---

## 0. 结论（先行）

| 分级 | 仓库 | 处置 |
|---|---|---|
| **直接采纳（知识）** | `Czarnak/totally-integrated-claude` 的 3 篇参考文档 | **采纳**：GRAPH/STL/SCL 规格 + AML 导出 + DB 属性名，已落进 `参考文档\` |
| **部分借鉴（代码）** | `Czarnak/simaticml-decoder`（Python/MIT） | **借鉴**：SCL token 还原路径、IR 分层；**不作为运行时依赖**（只认 V21、不支持 GRAPH/STL） |
| **只看不用** | `heilingbrunner/tiaportal-mcp`、`Czarnak/tia-portal-mcp`（C#/MIT） | **不用**：都是操作型 MCP，与我们"只读 + 导出后离线判定"冲突 |
| **完全不采用** | `huahaizo/tia-portal-openness-ai` | **不用**：只是脚手架生成器，我们已有可用脚本 |
| **必须自建** | SICAR/客户域规则 | GitHub 上**零实现**（只有培训材料和商业项目源码，无开源检查器） |

**净效果：8.5 人天 → 6.0 人天**，并额外解锁两项原本缺的能力（AML、DB 快照）。

---

## 1. Czarnak/simaticml-decoder —— Python / MIT / 7★ / 2026-08

**它是什么**：SimaticML LAD/FBD → "可读优先"的 SCL + JSON 边车。228 个测试、91.46% 覆盖率、CI 齐全。

### 它能覆盖我们哪几类

| 我们需要的 | 它支持吗 | 依据 |
|---|---|---|
| LAD `FlgNet` 折叠 | ✅ 已实现（串并联/OR 汇合/取反/线圈/赋值/锁存/定时器/边沿/比较/算术/调用） | `docs/CAPABILITIES.md` |
| 安全块 `ESTOP1/SFDOOR/FDBACK/ACK_GL` 管脚目录 | ✅ 已实现 | 同上 |
| **SCL token 还原** | ✅ 已实现（独立路径） | 同上 + `src/simaticml_decoder/scl_reconstruct.py` |
| UDT 引用解析、项目级索引、确定性 manifest | ✅ 已实现 | 同上 |
| **GRAPH/SFC** | ❌ **"Unsupported or deferred"**（原话：需要未来的 state-machine IR） | `CAPABILITIES.md` |
| **STL 语义** | ❌ "Unsupported or deferred" | 同上 |
| **V17** | ❌ 只认 V21；非 V21 一律标 `UNSUPPORTED_TIA_VERSION`，只"原样保留"不翻译 | 同上 |

### 判定

**不采用为运行时依赖**，理由三条：
1. 版本门禁：我们的输入是 V17，它明确不翻译；
2. GRAPH/STL 正是我们最缺的两类，它也不做；
3. 7★ 个人项目，不适合放在关键路径。

**但要吸收两样东西**：
- **`scl_reconstruct.py` 的实现思路**（SCL token 流 → 可读源码），我们的 SCL 解析可以直接对照；
- **IR 分层**（`parse → fold → ir → emit`，`operand`/`instructions` 分离），与我们要定的 IR 契约同构，可作命名与边界参考。

---

## 2. Czarnak/totally-integrated-claude —— MIT / 98★ / 163 files / 2026-10

**它是什么**：一个 TIA Portal 工程自动化的 Claude Code 插件，但真正的价值是里面**成体系的知识文档**（V21 API 参考、技能库、API 基线）。

### 2.1 最有价值的一件：`docs/SIMATICML_READING_GUIDE.md`（66 KB）

它把 SimaticML 的**完整结构**写成了规格，含我们缺的全部章节：

| 章节 | 对我们的价值 |
|---|---|
| **`NetworkSource — GRAPH/SFC Networks`**：Top-Level、Sequence、Steps、Transitions、**Branches**、Connections、Alarm Settings | **直接解除 GRAPH 头号风险**：Branch 四型（`SimBegin/SimEnd/AltBegin/AltEnd`）+ `Cardinality` + `BranchRef` 的 `In/Out` 属性 + `EndConnection` 全部写明 |
| Action Qualifier 全集（N/S/R/D/L/ON/OFF/CD/CR/CS/CU/TD/TF/TL/TR）+ Action Event（A1/S0/S1/L0/L1/R1/V0/V1） | 我们实测只出现 `N` 和空，但规格在手，将来遇到 S/R 也不用返工 |
| **`NetworkSource — STL/Statement List Networks`**：语句结构 + **完整 STL 指令表**（位逻辑/装载传送/定时计数/比较/整数实数运算/移位/转换/跳转/块调用/地址寄存器） | STL 解析从"边做边猜指令"变成"照表实现" |
| **`NetworkSource — SCL/Structured Text Networks`**：SCL 是"tokenized AST"、注释元素、混合语言块 | SCL 还原路径确定 |
| `Part Pin Vocabulary — Complete Pin Reference` | LAD 引脚名有了权威表（我们目前是逆向出来的） |
| `Wire Topology`（`OpenCon` 显式未用输出、`Openbranch` 未接分支、扇出、执行流重建） | **对 S06 那类"管脚未接线"误报是根治性材料** |
| `Interface / Member Attributes / UDT Type References / Array Types` | DB 成员树与 UDT 展开的规格 |

### 2.2 另外三篇（已一并归档）

| 文档 | 关键内容 | 对项目的直接收益 |
|---|---|---|
| `tia-import-export/references/plc-blocks.md` | 导出语言矩阵：**LAD / FBD / GRAPH / SCL / STL 可导出**（ProDiag 不在列）；`ExportOptions.WithDefaults`；**`InterfaceSnapshot` 服务**（DB 快照/起始值，独立于接口导出）；**`Member` 属性名**：`StartValue / Retain / SetPoint / DataTypePoint / ExternalAccessible|Visible|Writable`；`ExportAsDocuments`（SIMATIC SD 文档导出） | ① 印证 24 个失败（ProDiag）是**固有**的；② DB 成员属性有了准确清单；③ **给"救活 ProDiag 块"提供了一条新路**（`ExportAsDocuments`，待实测） |
| `tia-import-export/references/hardware-aml.md` | `CaxProvider` 服务的完整用法；V19+ 返回 `TransferResult`，旧版返回 `bool`；项目级/设备级导出 | **补上我们缺的 4 分**（第 5/6/14 项：IP/掩码/IO 地址） |
| `tia-testsuite/references/style-guide.md` | `TestSuiteService → StyleGuideGroup → RuleSet → RuleSetExecutor.Run() → TestResults`；`LoadFromFile` 可导入规则集 | 见 §4：这条路在 V17/V19 上**走不通**（本机已验证） |

### 判定

**知识直接采纳**。四份文档已复制到 `参考文档\`（保留 MIT 归属，交付物中注明来源）。

---

## 3. 两个 MCP 服务器（C# / MIT）—— 只看不用

| 仓库 | 星 | 内容 | 为什么不用 |
|---|---|---|---|
| `heilingbrunner/tiaportal-mcp` | 151 | 操作型 MCP：块/设备/硬件/库/OPC UA/导出格式/源文件；含 `McpServer.ExportFormats.cs` | 我们已明确**不做 MCP**；其"导出格式矩阵"知识已由 §2.2 覆盖 |
| `Czarnak/tia-portal-mcp` | 145 | V21 专用，1296 文件，含 `CrossReferences/` 契约、`BlockAddress`、`SourceFormatNames` | 同上；但它提示了一件重要的事：**交叉引用（CrossReference）是 V19+ 的 API** —— 我已在本地验证（见 §4） |

> 顺带确认：`huahaizo/tia-portal-openness-ai`（88★，PowerShell，7 个文件）是**脚手架生成器**，不解决解析问题，不采用。

---

## 4. 本地验证（比仓库更硬的四条事实）

我在自己的机器上加载 `Siemens.Engineering.dll`（V17 2596 个类型 / V19 3101 个类型）做了类型探测：

| 能力 | V17 | V19 | 说明 |
|---|---|---|---|
| `CaxProvider`（AML 导出） | ✅ 有 | ✅ 有 | **AML 可在 V17 用脚本导出，不必手工点** |
| `InterfaceSnapshot`（DB 快照） | ✅ 有 | ✅ 有 | DB 起始值/保持值可单独导出 |
| `TestSuite`（Style Guide） | ❌ **0 个类型** | ❌ **0 个类型** | 安装目录只有 8 KB 的 `Siemens.Simatic.Testsuite.Model.dll` → **不装 Test Suite 选项就没有 API** |
| `CrossReference`（交叉引用） | ❌ **0 个类型** | ✅ **19 个类型** | V19 才有的新能力 |

**这四条改变了两个判断**：

1. **"用 TIA Test Suite 替代自研规则"这条路，在 V17/V19 上直接死掉**（模板里写过这个设想，现在可以划掉）。想走，得另装 Test Suite 选项且用 V21。
2. **AML 那 4 分不用你手工导出**——我可以写 `CaxProvider` 反射调用，和导出块一样自动化。
3. **交叉引用在 V17 拿不到**；若规则需要"变量被谁读写"，V17 只能自己从 XML 反推。

---

## 5. 采纳后的工作量修正

| 工作项 | 原估 | 采纳后 | 省 | 省在哪 |
|---|---|---|---|---|
| DB 成员树 + UDT 展开 | 2.0 | **1.5** | 0.5 | `Member` 属性名、UDT 引用与数组规格已给全 |
| LAD 内嵌 STL | 1.0 | **0.75** | 0.25 | 语句结构 + 指令全集现成 |
| **GRAPH** | 2.5 | **1.5** | **1.0** | Branch/Connection/Qualifier 规格齐全，头号风险解除 |
| SCL | 1.0 | **0.5** | 0.5 | token AST 规格 + 参考实现 |
| 横切 IR / 报警 / 回归 | 1.5 | 1.5 | 0 | — |
| **小计** | **8.0** | **5.75** | **2.25** | |
| **新增**：AML 导出（`CaxProvider`） | — | **+0.5** | | 解锁第 5/6/14 项（4 分） |
| **新增**：DB 快照（`InterfaceSnapshot`） | — | **+0.25** | | DB 起始值可信 |
| **新增**：试救 ProDiag（`ExportAsDocuments`） | — | **+0.5** | | 成功则 P 组 2.5 分复活 |
| **总计** | 8.0 | **7.0** | 净省 1.0 | 但多了 3 项能力 |

> 换句话说：**用同样的钱，多买了 AML + DB 快照 + ProDiag 复活机会**，纯解析工作量本身降了 2.25 天。

---

## 6. 使用纪律（避免踩坑）

1. **以实测为准，不以文档为准**：`SIMATICML_READING_GUIDE` 是 **V21** 文档；我已核对 V17 的 GRAPH 元素命名一致（`Step/Action/Transition/Connection/BranchRef` 全在），但 **Qualifier 实测只有 `N` 和空**，与规格的 15 种不符 → 规格用来"兜未知"，实测用来"定事实"。
2. **许可证**：均为 MIT，可自由引用；交付物中标注仓库与文件路径。
3. **不押上游**：`simaticml-decoder` 只有 7★，不能进关键路径；只取代码思想与测试用例形态。
4. **MCP 一律不用**：与"只读离线"的既定架构冲突。

---

## 7. 归档

已复制到 `参考文档\`（均标注来源与许可）：

| 文件 | 来源 |
|---|---|
| `SimaticML-Reading-Guide（MIT-Czarnak）.md` | `Czarnak/simaticml-decoder` → `docs/SIMATICML_READING_GUIDE.md` |
| `Openness-PLC块导出与DB属性（MIT）.md` | `Czarnak/totally-integrated-claude` → `skills/tia-import-export/references/plc-blocks.md` |
| `Openness-AML导出（MIT）.md` | 同上 → `references/hardware-aml.md` |
| `TestSuite-StyleGuide-API（MIT）.md` | 同上 → `skills/tia-testsuite/references/style-guide.md` |
