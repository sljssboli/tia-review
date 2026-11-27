# A01 样本目录

本规则的断言（`tests/test_rule_A01.py`）**在内存构造样本**，不读文件，原因：

- 规则输入是 `Block` / `DbInfo` / `Network.facts` 纯数据对象，不需要真实 XML；
- 避免把几十 MB 的真实导出提交进仓库（AGENTS.md §7.2 禁止）。

如需补真实样本（回归用），放这里：`ok/` 正例、`bad/` 反例，单个文件 < 50 KB。
