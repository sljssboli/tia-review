"""命名归一化辅助：组路径/工位别名。

不同 SICAR 模板分支会在组名里加中文说明或工位括号：
  * PLC19: `02.SafeOB\\SafetyZone01`
  * PLC13: `02.SafeOB【安全程序】\\SafetyZone01[+UB040]`

规则不能把括号内容当成区号/工位名，所以统一在这里剥离。子工位别名
（UB055 → UB050、UB065 → UB060）由 project profile 配置，不写死在规则里。
"""

from __future__ import annotations

import re


def normalize_group(text: str) -> str:
    """去掉组名中的 `【...】` 与 `[...]` 装饰，保留层级与安全区名。"""
    s = str(text or "")
    s = re.sub(r"【[^】]*】", "", s)
    s = re.sub(r"\[[^\]]*\]", "", s)
    return s.rstrip("\\ ")


def station_matches(name: str, token: str, aliases: dict | None = None) -> bool:
    """块名是否包含本站标识；支持 profile 配的子工位别名。"""
    name = str(name or "")
    token = str(token or "")
    if not token:
        return True
    if token in name:
        return True
    for child, parent in (aliases or {}).items():
        if str(parent) == token and str(child) in name:
            return True
    return False
