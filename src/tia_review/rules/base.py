"""规则基类与上下文（AGENTS.md §12.3）。

约束：规则只消费 ir / 轻量视图，**不得 import parse/* 的内部实现细节**、
不得读 ElementTree 节点。R01/R02 需要 DB 视图，因此由 RuleContext 统一注入
（不违反 §1.5：视图是纯数据对象，不是 XML 节点）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from ..ir import Finding


@dataclass
class RuleContext:
    """规则运行上下文：只放纯数据与标准常量。"""

    standard: dict
    export_root: Optional[Path] = None
    dbs: list[Any] = field(default_factory=list)  # list[parse.dbview.DbInfo]，由 loader 注入
    blocks: list[Any] = field(default_factory=list)  # list[ir.Block]，由 loader 注入
    tags: list[Any] = field(default_factory=list)  # list[dict] 变量表，由 loader 注入
    profile: str = "default"  # 项目 profile 名（plc19_rf / plc13_ub / default）
    capabilities: set[str] = field(default_factory=set)
    framework: str = "sicar"
    project_info: dict[str, Any] | None = None

    def retention(self, key: str) -> dict:
        return self.standard.get(key, {})


class Rule:
    """所有规则必须继承。子类不得定义 __init__。"""

    id: str = ""
    framework: str = "sicar"
    title: str = ""
    level: str = "warn"          # error | warn | info
    category: str = ""           # 16 类之一，见 standards/categories.json
    checkpoints: list[int] = []
    basis: str = ""
    author: str = ""
    status: str = "draft"        # draft | review | enabled
    requires: tuple[str, ...] = ()

    def check(self, ctx: RuleContext) -> list[Finding]:  # pragma: no cover - 抽象
        raise NotImplementedError

    # ---- 便捷构造 ----
    def finding(self, block: str, message: str, *, evidence: str = "",
                level: str | None = None, network: int | None = None) -> Finding:
        return Finding(
            rule_id=self.id,
            level=level or self.level,
            block=block,
            network=network,
            message=message,
            evidence=evidence,
            checkpoints=list(self.checkpoints),
        )
