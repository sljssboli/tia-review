"""Helpers for rules that consume confirmed project inventory mappings."""

from __future__ import annotations

from typing import Any

from .base import RuleContext


def declared_robot_blocks(ctx: RuleContext) -> list[tuple[str, Any | None]] | None:
    if ctx.project_info is None:
        return None
    blocks = {
        str(getattr(block, "name", "")).casefold(): block
        for block in getattr(ctx, "blocks", []) or []
    }
    return [
        (device["id"].upper(), blocks.get(device["block"].casefold()))
        for device in ctx.project_info["devices"]
        if device["type"] == "robot"
    ]
