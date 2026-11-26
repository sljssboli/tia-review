# 断电保持检查结果

- 导出目录：`C:\tx\run1`
- 扫描 DB：**299** 个（全局 + 实例）
- 运行规则：13 条（跳过 0，异常 0）
- 结论：错误 **0** / 警告 **4** / 提示 **116**

| 规则 | 级别 | 块 | 问题 | 证据 |
|---|---|---|---|---|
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
