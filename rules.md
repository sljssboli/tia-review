# 规则清单（自动生成，勿手改）

| ID | 规则 | 级别 | 评审项 | 状态 | 作者 | 依赖 |
|---|---|---|---|---|---|---|
| R01 | 工位 MainDB 的完成记忆保持信号（Station / Robot）必须勾选断电保持 | error | 65 | enabled | lead | db |
| R02 | Graph 背景 DB 除 7 项白名单外必须勾选断电保持 | error | 61/65 | enabled | lead | db |
| R03 | 工位程序下的阀岛与机器人实例必须绑定对应 ProDiag 块（一一对应） | error | 61 | enabled | lead | db |
| R04 | 安全设备必须调用标准系统块（ESTOP1 / MUT_P / SFDOOR） | error | 61 | enabled | lead | lad |
| R05 | 车型相关数据块必须设置断电保持 | error | 65 | enabled | lead | db |
| R06 | 机器人相关完工信号置位：上升沿唯一且在最后 | error | 65 | enabled | lead | lad |
| R07 | 完工信号必须由 MemoryDisplay FC 产生（每工位都要有调用） | error | 65 | enabled | lead | lad |
| R08 | 安全程序结构检查：分区三件套齐全 + 系统块只在安全程序内调用 | error | 61 | enabled | lead | lad |
| R09 | 阀岛安全24V输出：安全不满足必须立即切断 | error | 61 | enabled | lead | lad |
| R10 | 完工信号必须使用置位/复位指令，且不得与普通线圈混用 | error | 65 | enabled | lead | lad |
| R11 | 机器人工艺位 RobotTechnology 必须符合位定义 | warn | 65 | enabled | lead | lad |
| R12 | 机器人工具号 Tool_NO 必须符合位定义 | warn | 65 | enabled | lead | lad |
| R14 | 机器人干涉区必须一对一（同一区号不得接多台机器人） | error | 61 | enabled | lead | lad |
