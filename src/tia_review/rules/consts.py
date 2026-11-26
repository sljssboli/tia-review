"""S7 常量解析（规则层公用）。

SimaticML 里的常量写法：`2#010001`（二进制）、`16#FF`、`8#17`、`10#99`、纯数字。
`int(v, 0)` 不认 `2#` 前缀，故统一走这里。
"""

from __future__ import annotations

BASE = {"2": 2, "8": 8, "10": 10, "16": 16}


def to_int(value) -> int:
    s = str(value).strip().replace(" ", "")
    if "#" in s:
        head, _, num = s.partition("#")
        base = BASE.get(head)
        if base is None:
            raise ValueError("未知进制前缀: " + s)
        return int(num, base)
    return int(s, 0)
