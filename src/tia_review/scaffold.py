# -*- coding: utf-8 -*-
"""newrule 脚手架用的文件模板（与逻辑分离，改文案不必动代码）。"""

RULE_TEMPLATE = '''"""__TITLE__

元数据与代码分离：ID / 标题 / 级别 / 评审项 / 依据 / 作者 / 状态都写在这里。
`tia-review rules --md` 直接扫描生成清单 —— **不要手写清单**。
"""

from __future__ import annotations

from ..base import Rule, RuleContext
from ...ir import Finding


class __CLASS__(Rule):
    id = "__ID__"
    framework = "__FRAMEWORK__"         # sicar | eddi
    title = "__TITLE__"
    level = "__LEVEL__"                 # error | warn | info
    category = "__CATEGORY__"           # 16 类之一，见 standards/categories.json
    checkpoints = __CHECKPOINTS__       # 对应评审表项号
    basis = "__BASIS__"
    author = "__AUTHOR__"
    status = "__STATUS__"               # draft | review | enabled
    requires = ()                       # 需要的 IR 能力：("graph",) / ("db",) / ("lad",)

    def check(self, ctx: RuleContext) -> list[Finding]:
        out: list[Finding] = []
        # TODO 实现检查逻辑。三条约定：
        #   1) 只消费 ctx 里的纯数据，不要读 XML / ElementTree；
        #   2) 判不了就 self.finding(blk, "数据不足：…", level="info")，
        #      **不许静默返回空列表**；
        #   3) 块号 / 块名 / 阈值一律放 standards/*.json，禁止硬编码。
        for db in ctx.dbs:
            _ = db  # 占位，实现后删掉
        return out
'''

TEST_TEMPLATE = '''# -*- coding: utf-8 -*-
# __ID__ 的断言：正例不报 + 反例必报（准入条件，缺一不可）。

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from tia_review.rules.base import RuleContext


def _rule():
    from tia_review.rules.impl.__MODULE__ import __CLASS__
    return __CLASS__()


def test_metadata_complete():
    r = _rule()
    assert r.id == "__ID__", f"ID 必须与文件名一致，实际 {r.id}"
    assert r.title and r.basis and r.author
    assert r.level in ("error", "warn", "info")
    assert isinstance(r.checkpoints, list) and r.checkpoints


def test_no_false_positive():
    # 正例：合规样本不应产生 error / warn
    r = _rule()
    ctx = RuleContext(standard={}, dbs=[])
    findings = [f for f in r.check(ctx) if f.level in ("error", "warn")]
    assert findings == [], f"合规样本被误报: {[f.message for f in findings]}"


def test_detects_violation():
    # 反例：违规样本必须报出来（fixtures/__ID__/ 放样本后补全）
    r = _rule()
    ctx = RuleContext(standard={}, dbs=[])
    _ = r.check(ctx)  # TODO 构造违规样本后断言 findings 非空
    # assert findings, "违规样本没有被报出来"
'''

FIXTURE_README = '''# __ID__ 样本目录

放两类最小样本（每个文件 **< 50 KB**，从真实导出裁剪，禁止提交整份导出）：

- `ok/`  —— 正例：规则**不应**报错
- `bad/` —— 反例：规则**必须**报错

配套断言在 `tests/test_rule___ID__.py`。
'''


def slugify(text: str) -> str:
    keep = [c if (c.isalnum() and c.isascii()) else "_" for c in text]
    s = "".join(keep).strip("_").lower()
    while "__" in s:
        s = s.replace("__", "_")
    return s or "rule"
