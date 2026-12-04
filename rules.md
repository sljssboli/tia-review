# 规则清单（自动生成，勿手改）

| 标准 | ID | 分类 | 规则 | 级别 | 评审项 | 状态 | 作者 | 依赖 |
|---|---|---|---|---|---|---|---|---|
| sicar | A01 | 安全程序 | 安全区编号必须从 01 开始连续，数量不超过模板上限 | warn | 27 | enabled | lead | lad |
| sicar | A02 | 安全程序 | 安全区框架块编号必须与区号对应（10000 + 区号×1000 + 偏移） | warn | 27 | enabled | lead | lad |
| sicar | A03 | 安全程序 | 安全框架块与接口数据块必须齐全 | error | 21/29 | enabled | lead | lad |
| sicar | A04 | 安全程序 | 安全区调用链必须完整（_Call 调本区 In/Out，SafetyMain_Rtg1 调全部 _Call） | error | 27 | enabled | lead | lad |
| sicar | A05 | 安全程序 | 安全设备系统块（ESTOP1/SFDOOR/MUT_P）必填管脚必须完整 | error | 22/23/24 | enabled | lead | lad |
| sicar | A06 | 安全程序 | 安全设备系统块关键常量管脚取值与安全门区维度必须符合标准 | warn | 22/23/24/38 | enabled | lead | lad |
| sicar | A07 | 安全程序 | 安全接口转换块（FC9900/FC9901）必须被调用 | warn | 29 | enabled | lead | lad |
| sicar | A08 | 安全程序 | 安全区输出块必须包含安全 24V 输出（*_Safety_Power） | error | 28 | enabled | lead | lad |
| sicar | A09 | 安全程序 | 模板预留安全设备开关：未启用不检查，启用后必须实现 | info | 28 | enabled | lead | lad |
| sicar | A10 | 安全程序 | 安全汇总逻辑必须覆盖本区全部设备，且安全电输出必须使用 powerOn01 | error | 27/28 | enabled | lead | lad |
| sicar | A11 | 安全程序 | 安全系统块实例名、DB 成员名、诊断成员名必须对应 | warn | 22 | enabled | lead | lad |
| sicar | A12 | 安全程序 | 安全程序内不得引用通用调试/屏蔽位 | warn | 61 | enabled | lead | lad |
| sicar | A13 | 安全程序 | 机器人急停/安全门安全输出必须成对且已赋值 | error | 26 | enabled | lead | lad |
| sicar | A14 | 安全程序 | 区域安全必须按安全区区分机器人/驱动器/阀岛的安全输出 | error | 28 | enabled | lead | lad |
| sicar | C01 | 程序块调用 | 用户程序站结构：Main 调用本组全部块、无孤儿块、编号对应 | error | 18 | enabled | lead | lad |
| sicar | C02 | 机器人程序 | 机器人块必须调用机器人服务程序 | warn | 54 | enabled | lead | lad |
| sicar | C03 | 程序块调用 | OB / 站 Main 调用完整；被调块必填管脚已连接 | info | 21/43 | enabled | lead | lad |
| sicar | C04 | 输送/驱动器 | 61B/07B 驱动器调用唯一，名称与关键管脚必须完善 | warn | 66/70 | enabled | lead | lad |
| sicar | C05 | 输送/驱动器 | 输送 FB 的邻站状态与变量编号必须完善 | warn | 75 | enabled | lead | lad |
| sicar | C06 | 阀岛/气缸/传感器 | 传感器必须配置 checkON 与 checkOFF 条件 | error | 50/51 | enabled | lead | lad |
| sicar | C07 | 阀岛/气缸/传感器 | 气缸打开/夹紧互锁不得直接连接 TRUE | error | 51/52 | enabled | lead | lad |
| sicar | D01 | 调试与屏蔽 | 已人工确认无需检查项（豁免清单） | warn | 61 | enabled | lead | lad |
| sicar | D02 | 报警与ProDiag | ProDiag 按 OPMODE 细分、IDB 命名与报警类别 | warn | 17 | enabled | lead | db |
| sicar | G01 | Graph程序 | Graph 块必须被调用且关键管脚已连接 | error | 61 | enabled | lead | graph,lad |
| sicar | G02 | Graph程序 | Graph 步数、空步、步号连续性与分支结构 | warn | 63 | enabled | lead | graph |
| sicar | N01 | 模式区配置 | 模式区配置：模式数量/面板/安全/报警完整性与 DryRun 一致性 | error | 30/31/32 | enabled | lead | lad |
| sicar | N02 | 命名与结构 | 用户程序块名必须含本站/设备标识 | error | 18/45 | enabled | lead | lad |
| sicar | R01 | 断电保持 | 工位 MainDB 的完成记忆保持信号（Station / Robot）必须勾选断电保持 | error | 65 | enabled | lead | db |
| sicar | R02 | 断电保持 | Graph 背景 DB 除 7 项白名单外必须勾选断电保持 | error | 61/65 | enabled | lead | db |
| sicar | R03 | 报警与ProDiag | 工位程序下的阀岛与机器人实例必须绑定对应 ProDiag 块（一一对应） | error | 61 | enabled | lead | db |
| sicar | R04 | 安全程序 | 安全设备必须调用标准系统块（ESTOP1 / MUT_P / SFDOOR） | error | 61 | enabled | lead | lad |
| sicar | R05 | 断电保持 | 车型相关数据块必须设置断电保持 | error | 65 | enabled | lead | db |
| sicar | R06 | 机器人程序 | 机器人相关完工信号置位：上升沿唯一且在最后 | error | 65 | enabled | lead | lad |
| sicar | R07 | 完成信号 | 完工信号必须由 MemoryDisplay FC 产生（每工位都要有调用） | error | 65 | enabled | lead | lad |
| sicar | R08 | 安全程序 | 安全程序结构检查：分区三件套齐全 + 系统块只在安全程序内调用 | error | 61 | enabled | lead | lad |
| sicar | R09 | 安全程序 | 阀岛安全24V输出：安全不满足必须立即切断 | error | 61 | enabled | lead | lad |
| sicar | R10 | 完成信号 | 完工信号必须使用置位/复位指令，且不得与普通线圈混用 | error | 44/65 | enabled | lead | lad |
| sicar | R11 | 机器人程序 | 机器人工艺位 RobotTechnology 必须符合位定义 | warn | 65 | enabled | lead | lad |
| sicar | R12 | 机器人程序 | 机器人工具号 Tool_NO 必须符合位定义 | warn | 65 | enabled | lead | lad |
| sicar | R14 | 机器人程序 | 机器人干涉区必须一对一（同一区号不得接多台机器人） | error | 61 | enabled | lead | lad |
| sicar | R15 | 硬件组态/网络 | PN/PN 耦合器安全交换块：网络位置、LADDR、DP_DP_ID 必须成对正确 | error | 21 | enabled | lead | lad |
| sicar | R16 | 机器人程序 | 机器人调用块的名称/车型/模式/故障管脚必须完善 | warn | 56 | enabled | lead | lad |
| sicar | R17 | 机器人程序 | 机器人程序号发送/应答/完成链路必须完整 | warn | 60 | enabled | lead | lad |
| sicar | T01 | PLC变量 | PLC 变量分类、数据类型完整性与地址重复 | warn | 19/20 | enabled | lead | tags |
| sicar | T02 | 阀岛/气缸/传感器 | 车型最大数量/工位名与阀岛 IO 映射 | warn | 41/50 | enabled | lead | tags,db |
