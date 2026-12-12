"""Read-only evidence tools for listing-compliance."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from typing import Any

from listing_compliance.domain import spec

TOOL_VERSION = "1.0"
TOOL_STEP_LIMIT = 5


class ToolError(ValueError):
    """Unknown tool, bad arguments or unavailable object."""


class ToolNotFoundError(ToolError):
    """The requested tool is not registered."""


class ToolArgumentError(ToolError):
    """Arguments do not match the tool contract."""


def _sha(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _require_str(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ToolArgumentError(f"argument {key} must be a non-empty string")
    return value.strip()


def _only(args: dict[str, Any], keys: tuple[str, ...]) -> None:
    extra = [key for key in args if key not in keys]
    if extra:
        raise ToolArgumentError(f"unexpected arguments: {sorted(extra)}")


class ToolRegistry:
    """Deterministic read-only view over listing facts."""

    def __init__(self, facts: dict[str, Any], source_refs: list[dict[str, Any]]) -> None:
        self.facts = facts
        self.source_refs = source_refs
        self._items = {row["item_id"]: row for row in facts["items"]}
        self._tools: dict[str, tuple[str, Callable[[dict[str, Any]], dict[str, Any]]]] = {
            "listing_overview": (
                "总览：房源编号、计数、合规等级、结论与条目编号",
                self._listing_overview,
            ),
            "listing_detail": (
                "读取房源登记事实（面积、户型、月租、押付、楼层、朝向）",
                self._listing_detail,
            ),
            "item_detail": ("按条目编号读取类型、级别、规则、原文与修订要求", self._item_detail),
            "rule_detail": ("按规则编号读取规则原文", self._rule_detail),
            "anchor_detail": (
                "读取必须照抄的锚点：面积、月租、付款、楼层与朝向",
                self._anchor_detail,
            ),
            "source_lookup": ("按 S 序号读取来源名称与版本", self._source_lookup),
            "description_detail": ("读取原始描述与可回溯文本", self._description_detail),
        }

    def describe(self) -> list[dict[str, Any]]:
        return [
            {"name": name, "description": desc} for name, (desc, _) in sorted(self._tools.items())
        ]

    def call(self, name: Any, args: Any) -> dict[str, Any]:
        if not isinstance(name, str) or name not in self._tools:
            raise ToolNotFoundError(f"unknown tool: {name!r}")
        if not isinstance(args, dict):
            raise ToolArgumentError("arguments must be an object")
        _, handler = self._tools[name]
        observation = handler(args)
        return {
            "tool": name,
            "args": args,
            "observation": observation,
            "observation_sha256": _sha(observation),
        }

    def _listing_overview(self, args: dict[str, Any]) -> dict[str, Any]:
        _only(args, ())
        facts = self.facts
        return {
            "as_of": facts["as_of"],
            "listing_id": facts["listing"]["listing_id"],
            "counts": facts["counts"],
            "level": facts["level"],
            "verdict": facts["verdict"],
            "item_ids": list(facts["item_ids"]),
        }

    def _listing_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        _only(args, ())
        return dict(self.facts["listing"])

    def _item_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        item_id = _require_str(args, "item_id")
        _only(args, ("item_id",))
        row = self._items.get(item_id)
        if row is None:
            raise ToolArgumentError(f"unknown item_id: {item_id}")
        return dict(row)

    def _rule_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        rule = _require_str(args, "rule")
        _only(args, ("rule",))
        if rule not in spec.RULES:
            raise ToolArgumentError(f"unknown rule: {rule}")
        return {"rule": rule, "text": spec.RULES[rule]}

    def _anchor_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        _only(args, ())
        anchors = dict(self.facts["anchors"])
        anchors.pop("rules", None)
        return anchors

    def _source_lookup(self, args: dict[str, Any]) -> dict[str, Any]:
        source_id = _require_str(args, "source_id")
        _only(args, ("source_id",))
        if not source_id.startswith("S") or not source_id[1:].isdigit():
            raise ToolArgumentError("source_id must look like S1")
        position = int(source_id[1:]) - 1
        if position < 0 or position >= len(self.source_refs):
            raise ToolArgumentError(f"unknown source: {source_id}")
        return {"source_id": source_id, **self.source_refs[position]}

    def _description_detail(self, args: dict[str, Any]) -> dict[str, Any]:
        _only(args, ())
        return {
            "raw_description": self.facts["raw_description"],
            "trace_text": self.facts["trace_text"],
        }
