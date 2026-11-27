# C03 fixture

本规则的口径常量在 `standards/call_pins.json`，断言用合成 `Block/Network/Call` 对象，
不依赖真实导出（见 `tests/test_rule_C03.py`）。真实验收对象：`C:\tx\run1`（RF-PLC19）。

要加真实样本时，从导出里裁剪 1 个 `01.MainOB` 块 + 2 个 `00.*_Main` 块即可，单文件 < 50 KB。
