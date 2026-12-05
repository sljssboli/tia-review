# 历史静态检查结果（归档快照）

> 本文件是历史结果，不代表当前规则集的运行结果。它由提交 `a9f3dff` 于 2026-11-28 生成（该日期为 Git 提交日期，具体时分不可考）；当时报告记录运行 34 条规则。当前代码中的 enabled SICAR 规则数为 45 条。请重新运行 `tia-review check` 获取当前结果；新报告会带生成时间和规则集标识。

- 生成日期（Git 记录）：2026-11-28
- 生成代码提交：`a9f3dff`
- 快照规则数：34 条（仅代表生成时的规则集）

- 导出目录：`C:\tx\run1`
- 扫描 DB：**299** 个（全局 + 实例）
- 运行规则：34 条（跳过 0，异常 0）
- 结论：错误 **7** / 警告 **10** / 提示 **213**

| 规则 | 级别 | 块 | 问题 | 证据 |
|---|---|---|---|---|
| A01 | info | 全工程 | 识别安全区 6 个：01, 02, 03, 04, 05, 06 | 安全区块 18 个；上限 20/24 |
| A02 | info | 全工程 | 核对安全区块编号 18 个，符合 18 个 | 01/Call=11000/In=11001/Out=11002；02/Call=12000/In=12001/Out=12002；03/Call=13000/In=13001/Out=13002；04/Call=14000/In=14001/Out=14002；05/Call=15000/In=15001/Out=15002；06/Call=16000/In=16001/Out=16002 |
| A03 | info | 全工程 | 安全框架检查对象 9 项，齐全 9 项 | 安全程序组内块 22 个 |
| A04 | info | 全工程 | FOB 不在检查范围（项目口径 fob_check=false），未导出属正常 | standards/safety_chain.json: fob_check=false |
| A04 | info | 全工程 | 安全区 _Call 链路 6/6，SafetyMain_Rtg1 调用安全区 6/6 | FOB 识别 0 个 |
| A05 | info | 全工程 | 检查安全系统块 34 个实例，管脚齐全 34 个 | ESTOP1 19、MUT_P 6、SFDOOR 9；必填管脚类型 3 种 |
| A06 | info | 全工程 | 核对安全系统块常量管脚 61 个，符合 61 个，不符合 0 个，无法判定 0 个 | 按 safety_pins.json 的 value_rules 逐项核对 |
| A07 | info | 全工程 | `CallInterfaceSafeToStnd` 被调用 1 处 | 调用者：Main_OB |
| A07 | info | 全工程 | `CallInterfaceStndToSafe` 被调用 1 处 | 调用者：Main_OB |
| A07 | info | 全工程 | 安全接口块调用检查 2/2 通过 | FC9900 安全→普通 / FC9901 普通→安全 |
| A08 | info | SafetyZone01_Out | 安全 24V 输出 4 个 |  |
| A08 | info | SafetyZone02_Out | 安全 24V 输出 2 个 |  |
| A08 | info | SafetyZone03_Out | 安全 24V 输出 2 个 |  |
| A08 | info | SafetyZone04_Out | 安全 24V 输出 1 个 |  |
| A08 | info | SafetyZone05_Out | 安全 24V 输出 2 个 |  |
| A08 | info | SafetyZone06_Out | 安全 24V 输出 2 个 |  |
| A08 | info | 全工程 | 安全区 6 个，安全 24V 输出合计 13 个 | 按语句目标名匹配 safe?ty_power |
| A09 | info | 全工程 | 模板预留设备 2 项：启用 0，跳过 2 |  |
| A09 | info | 全工程 | 模板预留设备开关关闭（不检查）：滑门安全信号（generalSafety.allSlideDoorOk）、机器人急停/安全门输出（Estop_To_Robot / Astop_To_Robot 网络） | 现场使用后把 standards/reserved_devices.json 的 enabled 改为 true |
| A10 | info | SafetyZone01_In | 本区设备覆盖：ESTOP1 2、SFDOOR 1、MUT_P 1；汇总/链式检查 6 项 |  |
| A10 | info | SafetyZone02_In | 本区设备覆盖：ESTOP1 3、SFDOOR 3、MUT_P 1；汇总/链式检查 9 项 |  |
| A10 | error | SafetyZone02_Out | 安全 24V 输出 `RF010_OP_Saftey_Power` 未使用 powerOn01（当前："SafetyZone02.generalSafety.allPermOk"） | 安全电条件必须同时包含 allEStopsOk，不能只用 allPermOk |
| A10 | error | SafetyZone02_Out | 安全 24V 输出 `RF020_MKGM1_Safety_Power` 未使用 powerOn01（当前："SafetyUserGlobal.RF020_MKGInSafetyArea2" AND "SafetyZone02.generalSafety.allPermOk" OR "SafetyUserGlobal.RF020_MKGInSafetyArea3" AND "SafetyZone03.generalSafety.allPermOk"） | 安全电条件必须同时包含 allEStopsOk，不能只用 allPermOk |
| A10 | info | SafetyZone03_In | 本区设备覆盖：ESTOP1 6、SFDOOR 1、MUT_P 1；汇总/链式检查 10 项 |  |
| A10 | info | SafetyZone04_In | 本区设备覆盖：ESTOP1 2、SFDOOR 2、MUT_P 1；汇总/链式检查 7 项 |  |
| A10 | info | SafetyZone05_In | 本区设备覆盖：ESTOP1 5、SFDOOR 1、MUT_P 1；汇总/链式检查 9 项 |  |
| A10 | info | SafetyZone06_In | 本区设备覆盖：ESTOP1 1、SFDOOR 1、MUT_P 1；汇总/链式检查 5 项 |  |
| A10 | info | 全工程 | 安全汇总检查：6/6 个区的设备覆盖通过（安全电输出条件另计） |  |
| A11 | warn | SafetyZone01_In | 实例名 `Astop_RF010_FL_GB01` 与 DB 成员 `Astop_RF010_GB01` 不一致 | Q="SafetyZone01.Astop_RF010_GB01.Q" |
| A11 | warn | SafetyZone01_In | 实例名 `Estop_RF010_FL_GB01` 与 DB 成员 `Estop_RF010_GB01` 不一致 | Q="SafetyZone01.Estop_RF010_GB01.Q" |
| A11 | info | SafetyZone01_In | 本区安全系统块 4 个：命名/对应检查完成 |  |
| A11 | warn | SafetyZone02_In | DIAG 成员 `Astop_RF010_LC01_Diag` 与 Q 成员 `Astop_RF020_LC01` 不对应 | DIAG="InterfaceSafeToStnd.SafetyZone02Diag.Astop_RF010_LC01_Diag" |
| A11 | info | SafetyZone02_In | 本区安全系统块 7 个：命名/对应检查完成 |  |
| A11 | info | SafetyZone03_In | 本区安全系统块 8 个：命名/对应检查完成 |  |
| A11 | info | SafetyZone04_In | 本区安全系统块 5 个：命名/对应检查完成 |  |
| A11 | warn | SafetyZone05_In | DIAG 成员 `Estop_RF060_R1_R01_Diag` 与 Q 成员 `Estop_RF060_R01` 不对应 | DIAG="InterfaceSafeToStnd.SafetyZone05Diag.Estop_RF060_R1_R01_Diag" |
| A11 | info | SafetyZone05_In | 本区安全系统块 7 个：命名/对应检查完成 |  |
| A11 | info | SafetyZone06_In | 本区安全系统块 3 个：命名/对应检查完成 |  |
| A11 | info | 全工程 | 命名对应检查：34 个实例，异常 4 处 |  |
| A12 | warn | SafetyMain_Rtg1 | 安全块引用通用调试位 11 处（网络 [2]） | IF "UserDebugSafetyDB.user[9]" THEN "SafetyMainGlobal.safetyFromNext.AllEStopsOk" := TRUE; END_IF; | IF "UserDebugSafetyDB.user[9]" THEN "SafetyMainGlobal.safetyFromNext.AllGatesOk" := TRUE; END_IF; | IF "UserDebugSafetyDB.user[9]" THEN "SafetyMainGlobal.safetyFromNext.AllLCOk" := TRUE; END_IF; | … |
| A12 | info | 全工程 | 安全调试位检查：1 个安全块、11 条语句命中 |  |
| A13 | info | 50.+RF020_R01 | 机器人 RF020_R01 安全输出成对：_ESTOP_OutPut / _SafetyDoor_OutPut | 机器人块：50.+RF020_R01 |
| A13 | info | 50.+RF030_R1_R01 | 机器人 RF030_R01 安全输出成对：_ESTOP_OutPut / _SafetyDoor_OutPut | 机器人块：50.+RF030_R1_R01 |
| A13 | info | 50.+RF050_R1_R01 | 机器人 RF050_R01 安全输出成对：_ESTOP_OutPut / _SafetyDoor_OutPut | 机器人块：50.+RF050_R1_R01 |
| A13 | info | 50.+RF060_R1_R01 | 机器人 RF060_R01 安全输出成对：_ESTOP_OutPut / _SafetyDoor_OutPut | 机器人块：50.+RF060_R1_R01 |
| A13 | info | 50.+RF070_R01 | 机器人 RF070_R01 安全输出成对：_ESTOP_OutPut / _SafetyDoor_OutPut | 机器人块：50.+RF070_R01 |
| A13 | info | 51.+RF020_R02 | 机器人 RF020_R02 安全输出成对：_ESTOP_OutPut / _SafetyDoor_OutPut | 机器人块：51.+RF020_R02 |
| A13 | info | 51.+RF070_R02 | 机器人 RF070_R02 安全输出成对：_ESTOP_OutPut / _SafetyDoor_OutPut | 机器人块：51.+RF070_R02 |
| A13 | info | 52.+RF070_R03 | 机器人 RF070_R03 安全输出成对：_ESTOP_OutPut / _SafetyDoor_OutPut | 机器人块：52.+RF070_R03 |
| A13 | info | 全工程 | 机器人安全输出检查：8 台机器人、16 个输出目标 | 成对要求 _ESTOP_OutPut + _SafetyDoor_OutPut |
| C01 | info | OPMode01+RF010_FL库区 | 站结构检查：10 个块，Main=00.+RF010_FL_Main |  |
| C01 | info | OPMode02+RF010上件口 | 站结构检查：6 个块，Main=00.+RF010_Main |  |
| C01 | info | OPMode03+RF020转台 | 站结构检查：14 个块，Main=00.+RF020_Main |  |
| C01 | info | OPMode04+RF030_R1 | 站结构检查：6 个块，Main=00.+RF030_R1_Main |  |
| C01 | info | OPMode05+RF040置台 | 站结构检查：6 个块，Main=00.+RF040_Main |  |
| C01 | info | OPMode06+RF050_R1 | 站结构检查：6 个块，Main=00.+RF050_R1_Main |  |
| C01 | info | OPMode07+RF060上件口 | 站结构检查：6 个块，Main=00.+RF060_Main |  |
| C01 | info | OPMode08+RF060_R1 | 站结构检查：6 个块，Main=00.+RF060_R1_Main |  |
| C01 | info | OPMode09+RF070合拼台 | 站结构检查：10 个块，Main=00.+RF070_Main |  |
| C01 | info | OPMode10+RF070_FL库区 | 站结构检查：10 个块，Main=00.+RF070_FL_Main |  |
| C01 | info | 全工程 | 用户程序站结构检查：10 个站、80 个块 |  |
| C02 | info | 50.+RF020_R01 | 机器人 RF020_R01 服务调用：LQrcar_RobotServe_YASKAWA | 按块内 calls 匹配 RobotServe |
| C02 | info | 50.+RF030_R1_R01 | 机器人 RF030_R01 服务调用：LQrcar_RobotServe_YASKAWA | 按块内 calls 匹配 RobotServe |
| C02 | info | 50.+RF050_R1_R01 | 机器人 RF050_R01 服务调用：LQrcar_RobotServe_YASKAWA | 按块内 calls 匹配 RobotServe |
| C02 | info | 50.+RF060_R1_R01 | 机器人 RF060_R01 服务调用：LQrcar_RobotServe_YASKAWA | 按块内 calls 匹配 RobotServe |
| C02 | info | 50.+RF070_R01 | 机器人 RF070_R01 服务调用：LQrcar_RobotServe_YASKAWA | 按块内 calls 匹配 RobotServe |
| C02 | info | 51.+RF020_R02 | 机器人 RF020_R02 服务调用：LQrcar_RobotServe_YASKAWA | 按块内 calls 匹配 RobotServe |
| C02 | info | 51.+RF070_R02 | 机器人 RF070_R02 服务调用：LQrcar_RobotServe_YASKAWA | 按块内 calls 匹配 RobotServe |
| C02 | info | 52.+RF070_R03 | 机器人 RF070_R03 服务调用：LQrcar_RobotServe_YASKAWA | 按块内 calls 匹配 RobotServe |
| C02 | info | 全工程 | 机器人服务调用检查：8 台机器人 | 服务识别正则 (?i)robotserve |
| C03 | info | Main_OB | OB 调用完整：10 个站 Main 全部被调用 |  |
| C03 | info | 全工程 | 必填脚白名单为空（standards/call_pins.json）：必填脚检查未启用，不判违规；待《口径确认单-P0-1》确认后填入 |  |
| C03 | info | 全工程 | 调用检查覆盖：用户程序调用点（不含 Graph）525 个，命中白名单 0 个；跳过 Graph 调用（G01） 10 个、不在用户程序范围 133 个、安全区调用（A03/A04/A05） 25 个、机器人块调用（R16） 114 个 |  |
| D01 | warn | 全工程 | 仍有未确认的未支持元件：(unresolved_condition) 5 处、Add 6 处、Sd 1 处、Sf 1 处、Sub 2 处 | 请人工确认后补入 standards/confirmed_ignore.json，或修正解析器 |
| D01 | info | 全工程 | 已人工确认无需检查：BLKMOV 位映射/数组复制（BLKMOV）共 36 处 / 9 块 | 确认人/时间：2026-11-28 用户；原因：已在 TIA 中人工检查 Auto CTRL 位映射与 PN 交换数组，确认无需静态检查 |
| D01 | info | 全工程 | 已人工确认无需检查：Graph 语句标记（(graph-parser-not-implemented)）共 10 处 / 10 块 | 确认人/时间：设计内；原因：Graph 语句已解析到 Block.graph（步/转换/分支/边），不是解析缺口 |
| D01 | info | 全工程 | 已人工确认无需检查：故障报警/诊断文本拼接（CONCAT/S_Move）（CONCAT、S_Move）共 387 处 / 25 块 | 确认人/时间：2026-11-28 用户；原因：用于 #plantIdentifier / 报警文本拼接，不影响联锁、安全、启停逻辑 |
| D01 | info | 全工程 | 豁免清单检查：95 个块、3 项确认、已覆盖 4 类元件 |  |
| G01 | info | 80.+RF010_FL_Graph01 | Graph 调用检查：1 处调用，必填管脚 12 个 | 调用块：00.+RF010_FL_Main |
| G01 | info | 80.+RF030_R1_Graph01 | Graph 调用检查：1 处调用，必填管脚 12 个 | 调用块：00.+RF030_R1_Main |
| G01 | info | 80.+RF040_Graph01 | Graph 调用检查：1 处调用，必填管脚 12 个 | 调用块：00.+RF040_Main |
| G01 | info | 80.+RF050_R1_Graph01 | Graph 调用检查：1 处调用，必填管脚 12 个 | 调用块：00.+RF050_R1_Main |
| G01 | info | 80.+RF060_Graph01 | Graph 调用检查：1 处调用，必填管脚 12 个 | 调用块：00.+RF060_Main |
| G01 | info | 80.+RF060_R1_Graph01 | Graph 调用检查：1 处调用，必填管脚 12 个 | 调用块：00.+RF060_R1_Main |
| G01 | info | 80.+RF070_FL_Graph01 | Graph 调用检查：1 处调用，必填管脚 12 个 | 调用块：00.+RF070_FL_Main |
| G01 | info | 80.+RF070_Graph01 | Graph 调用检查：1 处调用，必填管脚 12 个 | 调用块：00.+RF070_Main |
| G01 | info | 81.+RF020_Graph02_A面 | Graph 调用检查：1 处调用，必填管脚 12 个 | 调用块：00.+RF020_Main |
| G01 | info | 82.+RF020_Graph03_B面 | Graph 调用检查：1 处调用，必填管脚 12 个 | 调用块：00.+RF020_Main |
| G01 | info | 全工程 | Graph 调用检查：10 个 Graph 块 |  |
| N01 | info | 00.+CallOpmodePanel | DryRun 覆盖检查按项目口径关闭（standards/opmode_config.json） |  |
| N01 | info | 00.+CallOpmodePanel | 报警文本项 10 个、警告文本项 10 个 |  |
| N01 | error | 00.+CallOpmodePanel | 模式 02 的启动面板集合与模式面板集合不一致：startButtonOpmode=[1, 2, 3]，模式面板=[1, 2, 3, 14]；缺少 [14]，多出 无 | 两个集合必须一致：模式面板的启动按钮都应计入该模式 |
| N01 | error | 00.+CallOpmodePanel | 模式 03 的启动面板集合与模式面板集合不一致：startButtonOpmode=[1, 2, 3, 11, 12, 13, 14]，模式面板=[1, 2, 3, 11, 14]；缺少 无，多出 [12, 13] | 两个集合必须一致：模式面板的启动按钮都应计入该模式 |
| N01 | error | 00.+CallOpmodePanel | 模式 04 的启动面板集合与模式面板集合不一致：startButtonOpmode=[1, 2, 3, 12, 13, 14]，模式面板=[1, 2, 3, 11, 14]；缺少 [11]，多出 [12, 13] | 两个集合必须一致：模式面板的启动按钮都应计入该模式 |
| N01 | error | 00.+CallOpmodePanel | 模式 05 的启动面板集合与模式面板集合不一致：startButtonOpmode=[1, 2, 3, 12, 13, 14]，模式面板=[1, 2, 3, 11, 14]；缺少 [11]，多出 [12, 13] | 两个集合必须一致：模式面板的启动按钮都应计入该模式 |
| N01 | error | 00.+CallOpmodePanel | 模式 06 的启动面板集合与模式面板集合不一致：startButtonOpmode=[1, 2, 3, 13, 14]，模式面板=[1, 2, 3, 11, 14]；缺少 [11]，多出 [13] | 两个集合必须一致：模式面板的启动按钮都应计入该模式 |
| N01 | info | 00.+CallOpmodePanel | 识别模式 10 个：01, 02, 03, 04, 05, 06, 07, 08, 09, 10 |  |
| N01 | info | 00.+CallOpmodePanel | 识别面板 8 个（唯一编号 8 个） |  |
| N02 | info | 00.+RF010_FL_Main | 站名检查：10 个块，阀岛块 1 个，站标识 `RF010_FL` | 组：OPMode01+RF010_FL库区 |
| N02 | info | 00.+RF010_Main | 站名检查：6 个块，阀岛块 1 个，站标识 `RF010` | 组：OPMode02+RF010上件口 |
| N02 | info | 00.+RF020_Main | 站名检查：14 个块，阀岛块 1 个，站标识 `RF020` | 组：OPMode03+RF020转台 |
| N02 | info | 00.+RF030_R1_Main | 站名检查：6 个块，阀岛块 0 个，站标识 `RF030_R1` | 组：OPMode04+RF030_R1 |
| N02 | info | 00.+RF040_Main | 站名检查：6 个块，阀岛块 0 个，站标识 `RF040` | 组：OPMode05+RF040置台 |
| N02 | info | 00.+RF050_R1_Main | 站名检查：6 个块，阀岛块 0 个，站标识 `RF050_R1` | 组：OPMode06+RF050_R1 |
| N02 | info | 00.+RF060_Main | 站名检查：6 个块，阀岛块 0 个，站标识 `RF060` | 组：OPMode07+RF060上件口 |
| N02 | info | 00.+RF060_R1_Main | 站名检查：6 个块，阀岛块 0 个，站标识 `RF060_R1` | 组：OPMode08+RF060_R1 |
| N02 | info | 00.+RF070_FL_Main | 站名检查：10 个块，阀岛块 1 个，站标识 `RF070_FL` | 组：OPMode10+RF070_FL库区 |
| N02 | info | 00.+RF070_Main | 站名检查：10 个块，阀岛块 0 个，站标识 `RF070` | 组：OPMode09+RF070合拼台 |
| N02 | info | 全工程 | 用户程序块名检查：10 个站、4 个阀岛块 |  |
| R01 | info | 00.+RF020MainDB | 成员 `Station` 不存在，无法判定（不算违规） | 00.+RF020MainDB（DB1300）顶层成员 64 个 |
| R02 | info | 全工程 | 匹配到 Graph 背景 DB 10 个，其中 10 个通过 | 识别条件：tag=SW.Blocks.InstanceDB，名字含 _Graph |
| R03 | warn | Inst11.+RF010_VU01 | 疑似块名遗留：绑定到 'Opmode02_RF020PD1' | 所属组 OPMode02，绑定目标 Opmode02 |
| R03 | warn | Inst30.+RF010_M3_SlidingTable | 疑似块名遗留：绑定到 'Opmode02_RF020PD1' | 所属组 OPMode02，绑定目标 Opmode02 |
| R03 | info | 全工程 | 阀岛/机器人实例 25 个，已绑定 25 个 |  |
| R04 | info | 全工程 | 光栅：`MUT_P` 调用 12 处 | 标准 4.2.1 |
| R04 | info | 全工程 | 急停按钮：`ESTOP1` 调用 19 处 | 标准 4.1.1 |
| R04 | info | 全工程 | 扫描 206 个代码块，共识别系统块调用 40 处 |  |
| R04 | info | 全工程 | 扫描仪 / 安全门：`SFDOOR` 调用 9 处 | 标准 4.3.1 / 4.4.1 |
| R05 | info | Inst41.LineCartypeTrans | 已设置断电保持：42/42 个成员 | DB1040 |
| R05 | warn | Inst44.Style_Local_Plan_QUEUE_DB | 保持比例偏低：5/51（10%），建议人工核对是否漏勾 | 仅提示，不判错：HMI 面板结构 / FB 实例 / 按钮定时器本就不该保持 |
| R05 | info | LineStyleConveyConfig | 已设置断电保持：5/11 个成员 | DB1000 |
| R05 | info | LineStyleConveyFault | 已设置断电保持：1/1 个成员 | DB1007 |
| R05 | info | LineStyleConveyHMIInterface | 已设置断电保持：3/3 个成员 | DB1006 |
| R05 | info | LineStyleConveyInput | 已设置断电保持：1/1 个成员 | DB1001 |
| R05 | info | LineStyleConveyOutput | 已设置断电保持：2/2 个成员 | DB1002 |
| R05 | info | LineStyleConveyRFIDOutput | 已设置断电保持：2/2 个成员 | DB1004 |
| R05 | info | 全工程 | 车型相关 DB 识别到 8 个 | 识别条件：名称匹配 (?i)(style|cartype|car_type|车型) |
| R06 | info | 全工程 | 机器人完工信号 0 条（受本规则约束）；其他完工类置位 19 条（按标准不判） | 机器人识别条件：(?i)(allrob|robot|机器人) |
| R07 | info | 全工程 | MemoryDisplay 调用 56 处，覆盖 8 个块、16 个工位；MainDB 工位 20 个，缺 MD 的 1 个 | 识别条件 (?i)memorydisplay |
| R07 | warn | 工位 RF010MainDB | 该工位未发现 MemoryDisplay 调用（按标准即缺完工信号） | 完工信号必须由 MemoryDisplay FC 写出 |
| R08 | info | 全工程 | 识别安全区 6 个，安全块 24 个 | 分区正则 SafetyZone(\d+)_(In|Out|Call) |
| R08 | info | 安全区 01 | 三件套齐全；系统块：ESTOP1 2、MUT_P 1、SFDOOR 1 |  |
| R08 | info | 安全区 02 | 三件套齐全；系统块：ESTOP1 3、MUT_P 1、SFDOOR 3 |  |
| R08 | info | 安全区 03 | 三件套齐全；系统块：ESTOP1 6、MUT_P 1、SFDOOR 1 |  |
| R08 | info | 安全区 04 | 三件套齐全；系统块：ESTOP1 2、MUT_P 1、SFDOOR 2 |  |
| R08 | info | 安全区 05 | 三件套齐全；系统块：ESTOP1 5、MUT_P 1、SFDOOR 1 |  |
| R08 | info | 安全区 06 | 三件套齐全；系统块：ESTOP1 1、MUT_P 1、SFDOOR 1 |  |
| R09 | info | SafetyZone01_Out | 安全电输出 "RF010_FLAM1_Safety_Power"：条件含安全信号、无延时 |  |
| R09 | info | SafetyZone01_Out | 安全电输出 "RF010_FLBM1_Safety_Power"：条件含安全信号、无延时 |  |
| R09 | info | SafetyZone01_Out | 安全电输出 "RF010_FL_Safety_Power"：条件含安全信号、无延时 |  |
| R09 | info | SafetyZone01_Out | 安全电输出 "RF010_MKGM1_Safety_Power"：条件含安全信号、无延时 |  |
| R09 | info | SafetyZone02_Out | 安全电输出 "RF020_MKGM1_Safety_Power"：条件含安全信号、无延时 |  |
| R09 | info | SafetyZone03_Out | 安全电输出 "RF020-50_Safety_Power"：条件含安全信号、无延时 |  |
| R09 | info | SafetyZone03_Out | 安全电输出 "RF020M1_Safety_Power"：条件含安全信号、无延时 |  |
| R09 | info | SafetyZone04_Out | 安全电输出 "RF060_OP_Safety_Power"：条件含安全信号、无延时 |  |
| R09 | info | SafetyZone05_Out | 安全电输出 "RF070_MKGM1_Safety_Power"：条件含安全信号、无延时 |  |
| R09 | info | SafetyZone05_Out | 安全电输出 "RF070_Safety_Power"：条件含安全信号、无延时 |  |
| R09 | info | SafetyZone06_Out | 安全电输出 "RF070FLAM1_Safety_Power"：条件含安全信号、无延时 |  |
| R09 | info | SafetyZone06_Out | 安全电输出 "RF070FLBM1_Safety_Power"：条件含安全信号、无延时 |  |
| R09 | info | 全工程 | 识别安全电输出 12 个；含安全信号 12，无安全信号 0，带延时 0 | 识别条件 _Safety_Power |
| R10 | info | #OP1_Work_Finish_LT | 完工信号仅使用普通线圈（Coil×1），标准 6.1.2 要求使用置复位指令 | LQrcar_AutoBox#7 |
| R10 | info | #OP2_Work_Finish_LT | 完工信号仅使用普通线圈（Coil×1），标准 6.1.2 要求使用置复位指令 | LQrcar_AutoBox#7 |
| R10 | info | #OP3_Work_Finish_LT | 完工信号仅使用普通线圈（Coil×1），标准 6.1.2 要求使用置复位指令 | LQrcar_AutoBox#7 |
| R10 | info | #OP4_Work_Finish_LT | 完工信号仅使用普通线圈（Coil×1），标准 6.1.2 要求使用置复位指令 | LQrcar_AutoBox#7 |
| R10 | info | #OPWait_Work_Finish.RF060OP01_Wait_Work_Finish | 完工信号仅使用普通线圈（Coil×1），标准 6.1.2 要求使用置复位指令 | 30.LineOperationPanelOP#11 |
| R10 | info | #PBWait_Work_Finish.RF010PB01_Wait_Work_Finish | 完工信号仅使用普通线圈（Coil×1），标准 6.1.2 要求使用置复位指令 | 30.LineOperationPanelOP#4 |
| R10 | info | #PBWait_Work_Finish.RF010PB02_Wait_Work_Finish | 完工信号仅使用普通线圈（Coil×1），标准 6.1.2 要求使用置复位指令 | 30.LineOperationPanelOP#7 |
| R10 | info | #STAT_Cycle_Finished | 完工信号使用置复位指令（RCoil×1、SCoil×1） | LQrcar_RobotCtl_YASKAWA#100；LQrcar_RobotCtl_YASKAWA#101 |
| R10 | info | #STAT_Work_Finished | 完工信号使用置复位指令（RCoil×1、SCoil×1） | LQrcar_RobotCtl_YASKAWA#106；LQrcar_RobotCtl_YASKAWA#107 |
| R10 | info | 全工程 | 完工类信号 9 个；其中混用 0 个 | 识别条件 (?i)(job_?finish|work_?finish|cycle_?finish) |
| R11 | info | 50.+RF020_R01 | `RobotTechnology` = 17（点焊、一体式水气排） |  |
| R11 | info | 50.+RF020_R01 | `RobotTechnology` = 17（点焊、一体式水气排） |  |
| R11 | info | 50.+RF030_R1_R01 | `RobotTechnology` = 33（点焊、气压检测） |  |
| R11 | info | 50.+RF030_R1_R01 | `RobotTechnology` = 49（点焊、一体式水气排、气压检测） |  |
| R11 | info | 50.+RF050_R1_R01 | `RobotTechnology` = 33（点焊、气压检测） |  |
| R11 | info | 50.+RF050_R1_R01 | `RobotTechnology` = 49（点焊、一体式水气排、气压检测） |  |
| R11 | info | 50.+RF060_R1_R01 | `RobotTechnology` = 2（视觉检测） |  |
| R11 | info | 50.+RF060_R1_R01 | `RobotTechnology` = 2（视觉检测） |  |
| R11 | info | 50.+RF070_R01 | `RobotTechnology` = 17（点焊、一体式水气排） |  |
| R11 | info | 50.+RF070_R01 | `RobotTechnology` = 17（点焊、一体式水气排） |  |
| R11 | info | 51.+RF020_R02 | `RobotTechnology` = 17（点焊、一体式水气排） |  |
| R11 | info | 51.+RF020_R02 | `RobotTechnology` = 17（点焊、一体式水气排） |  |
| R11 | info | 51.+RF070_R02 | `RobotTechnology` = 17（点焊、一体式水气排） |  |
| R11 | info | 51.+RF070_R02 | `RobotTechnology` = 17（点焊、一体式水气排） |  |
| R11 | info | 52.+RF070_R03 | `RobotTechnology` = 17（点焊、一体式水气排） |  |
| R11 | info | 52.+RF070_R03 | `RobotTechnology` = 17（点焊、一体式水气排） |  |
| R11 | info | 全工程 | `RobotTechnology` 共 16 处，其中越界 0 处 |  |
| R12 | info | 50.+RF020_R01 | `Tool_NO` = 2（枪1） |  |
| R12 | info | 50.+RF030_R1_R01 | `Tool_NO` = 35（切换盘、枪1、抓手1） |  |
| R12 | info | 50.+RF050_R1_R01 | `Tool_NO` = 35（切换盘、枪1、抓手1） |  |
| R12 | info | 50.+RF060_R1_R01 | `Tool_NO` = 33（切换盘、抓手1） |  |
| R12 | info | 50.+RF070_R01 | `Tool_NO` = 2（枪1） |  |
| R12 | info | 51.+RF020_R02 | `Tool_NO` = 2（枪1） |  |
| R12 | info | 51.+RF070_R02 | `Tool_NO` = 2（枪1） |  |
| R12 | info | 52.+RF070_R03 | `Tool_NO` = 2（枪1） |  |
| R12 | info | 全工程 | `Tool_NO` 共 8 处，其中越界 0 处 |  |
| R14 | info | 50.+RF020_R01 | 干涉区 1 → RF020_R02 |  |
| R14 | info | 50.+RF020_R01 | 干涉区 2 → RF030_R01 |  |
| R14 | info | 50.+RF020_R01 | 干涉区 4 → RF020_R02 |  |
| R14 | info | 50.+RF030_R1_R01 | 干涉区 10 → RF050_R01 |  |
| R14 | info | 50.+RF030_R1_R01 | 干涉区 16 → RF050_R01 |  |
| R14 | info | 50.+RF030_R1_R01 | 干涉区 2 → RF020_R01 |  |
| R14 | info | 50.+RF030_R1_R01 | 干涉区 3 → RF020_R02 |  |
| R14 | info | 50.+RF030_R1_R01 | 干涉区 4 → RF050_R01 |  |
| R14 | info | 50.+RF050_R1_R01 | 干涉区 10 → RF030_R01 |  |
| R14 | info | 50.+RF050_R1_R01 | 干涉区 14 → RF070_R01 |  |
| R14 | info | 50.+RF050_R1_R01 | 干涉区 15 → RF080R1 |  |
| R14 | info | 50.+RF050_R1_R01 | 干涉区 16 → RF030_R01 |  |
| R14 | info | 50.+RF050_R1_R01 | 干涉区 4 → RF030_R01 |  |
| R14 | info | 50.+RF050_R1_R01 | 干涉区 5 → RF060_R01 |  |
| R14 | info | 50.+RF050_R1_R01 | 干涉区 6 → RF070_R02 |  |
| R14 | info | 50.+RF050_R1_R01 | 干涉区 7 → RF070_R01 |  |
| R14 | info | 50.+RF050_R1_R01 | 干涉区 8 → RF070_R03 |  |
| R14 | info | 50.+RF060_R1_R01 | 干涉区 10 → RF070_R02 |  |
| R14 | info | 50.+RF060_R1_R01 | 干涉区 11 → RF070_R03 |  |
| R14 | info | 50.+RF060_R1_R01 | 干涉区 14 → RF080R1 |  |
| R14 | info | 50.+RF060_R1_R01 | 干涉区 5 → RF050_R01 |  |
| R14 | info | 50.+RF060_R1_R01 | 干涉区 9 → RF070_R01 |  |
| R14 | info | 50.+RF070_R01 | 干涉区 1 → RF070_R02 |  |
| R14 | info | 50.+RF070_R01 | 干涉区 12 → RF070_R02 |  |
| R14 | info | 50.+RF070_R01 | 干涉区 13 → RF070_R03 |  |
| R14 | info | 50.+RF070_R01 | 干涉区 14 → RF050_R01 |  |
| R14 | info | 50.+RF070_R01 | 干涉区 16 → RF080R1 |  |
| R14 | info | 50.+RF070_R01 | 干涉区 7 → RF050_R01 |  |
| R14 | info | 50.+RF070_R01 | 干涉区 9 → RF060_R01 |  |
| R14 | info | 51.+RF020_R02 | 干涉区 1 → RF020_R01 |  |
| R14 | info | 51.+RF020_R02 | 干涉区 3 → RF030_R01 |  |
| R14 | info | 51.+RF020_R02 | 干涉区 4 → RF020_R01 |  |
| R14 | info | 51.+RF070_R02 | 干涉区 1 → RF070_R01 |  |
| R14 | info | 51.+RF070_R02 | 干涉区 10 → RF060_R01 |  |
| R14 | info | 51.+RF070_R02 | 干涉区 12 → RF070_R01 |  |
| R14 | info | 51.+RF070_R02 | 干涉区 18 → RF080R1 |  |
| R14 | info | 51.+RF070_R02 | 干涉区 6 → RF050_R01 |  |
| R14 | info | 52.+RF070_R03 | 干涉区 11 → RF060_R01 |  |
| R14 | info | 52.+RF070_R03 | 干涉区 13 → RF070_R01 |  |
| R14 | info | 52.+RF070_R03 | 干涉区 17 → RF080R1 |  |
| R14 | info | 52.+RF070_R03 | 干涉区 2 → RF080R1 |  |
| R14 | info | 52.+RF070_R03 | 干涉区 8 → RF050_R01 |  |
| R14 | info | 全工程 | 识别 CollisionToCollision 调用 8 处，涉及机器人 8 台；未接区号 150 个 | 若为 0，说明功能块名或管脚名与本工程不符（规则空转） |
| R15 | info | SafetyMain_Rtg1 | PN/PN 安全交换对 #1：本机 19 <-> 对方 20；收 12/6 字节、发 6/12 字节 | DP_DP_ID 2019/1920；LADDR PLC20~PROFIsafe_IN_OUT_12_Byte___6_Byte_1 / PLC20~PROFIsafe_IN_OUT_6_Byte___12_Byte_1 |
