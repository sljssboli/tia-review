"""异常类型（AGENTS.md §3.2）。"""

from __future__ import annotations


class TiaReviewError(Exception):
    """所有本项目异常的基类。"""


class ParseError(TiaReviewError):
    """单个文件不可解析（可继续处理其它文件）。"""

    def __init__(self, path: str, reason: str) -> None:
        super().__init__(f"{path}: {reason}")
        self.path = path
        self.reason = reason


class ProjectFatal(TiaReviewError):
    """目录不可用等不可恢复错误（CLI 退出码 3）。"""
