"""Deterministic rule checks for the listing-compliance revision sheet."""
from __future__ import annotations

import re
from datetime import date
from typing import Any

from listing_compliance.domain import spec


class FactsError(ValueError):
    """Raised when the case does not carry a checkable listing."""


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise FactsError(f"{field} must be a non-empty string")
    return value.strip()


def _iso_date(value: Any, field: str) -> date:
    text = _text(value, field)
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise FactsError(f"{field} must be an ISO date") from exc


def _number(value: Any, field: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise FactsError(f"{field} must be a number")
    if not low <= float(value) <= high:
        raise FactsError(f"{field} must be between {low} and {high}")
    return float(value)


def _listing(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise FactsError("facts.listing must be an object")
    area = raw.get("area")
    if not isinstance(area, dict):
        raise FactsError("facts.listing.area must be an object")
    area_value = _number(area.get("value"), "facts.listing.area.value", 1, 10000)
    unit = _text(area.get("unit"), "facts.listing.area.unit")
    if unit not in spec.UNIT_FACTORS:
        raise FactsError(f"facts.listing.area.unit must be one of {tuple(spec.UNIT_FACTORS)}")
    factor = spec.UNIT_FACTORS[unit]
    row = {
        "listing_id": _text(raw.get("listing_id"), "facts.listing.listing_id"),
        "community": _text(raw.get("community"), "facts.listing.community"),
        "district": _text(raw.get("district"), "facts.listing.district"),
        "layout": _text(raw.get("layout"), "facts.listing.layout"),
        "area_value": area_value,
        "area_unit": unit,
        "area_factor": factor,
        "area_sqm": round(area_value * factor, 1),
        "area_standard": factor == 1.0,
        "rent_monthly": _number(raw.get("rent_monthly"), "facts.listing.rent_monthly", 100, 999999),
        "payment": _text(raw.get("payment"), "facts.listing.payment"),
        "floor": _text(raw.get("floor"), "facts.listing.floor"),
        "orientation": _text(raw.get("orientation"), "facts.listing.orientation"),
        "decoration": _text(raw.get("decoration"), "facts.listing.decoration"),
        "available_from": _iso_date(
            raw.get("available_from"), "facts.listing.available_from"
        ).isoformat(),
        "agency_record": _text(raw.get("agency_record"), "facts.listing.agency_record"),
    }
    return row


def _banned(text: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for phrase, category, severity, rule in spec.BANNED_WORDS:
        if phrase in text:
            rows.append(
                {
                    "kind": "BANNED_WORD",
                    "severity": severity,
                    "rule": rule,
                    "field": "raw_description",
                    "before": phrase,
                    "category": category,
                    "detail": f"描述出现{category}「{phrase}」，按{rule}须删除或改写",
                }
            )
    return rows


def _missing(text: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for key, label, severity, rule, probes in spec.REQUIRED_FIELDS:
        if any(probe in text for probe in probes):
            continue
        rows.append(
            {
                "kind": "MISSING_FIELD",
                "severity": severity,
                "rule": rule,
                "field": key,
                "before": spec.MISSING_MARK,
                "category": label,
                "detail": f"描述未写{label}，须按登记事实补写并保持可核对",
            }
        )
    return rows


def _unit(listing: dict[str, Any]) -> list[dict[str, Any]]:
    if listing["area_standard"]:
        return []
    return [
        {
            "kind": "UNIT",
            "severity": "阻断",
            "rule": "R-UNIT-01",
            "field": "area",
            "before": f"{listing['area_value']:g} {listing['area_unit']}",
            "category": listing["area_unit"],
            "detail": (
                f"登记面积用{listing['area_unit']}，按 1 {listing['area_unit']}="
                f"{listing['area_factor']} 平方米折算 {listing['area_sqm']} 平方米，"
                "描述须统一写平方米"
            ),
        }
    ]


_AREA_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(平方米|平米|㎡|平)")
_RENT_RE = re.compile(r"(?:月租|租金)\s*(\d{3,6})|(\d{3,6})\s*元")


def _mismatch(text: str, listing: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    expected_area = listing["area_sqm"]
    for match in _AREA_RE.finditer(text):
        value = float(match.group(1))
        if abs(value - expected_area) <= spec.AREA_TOLERANCE:
            continue
        rows.append(
            {
                "kind": "FACT_MISMATCH",
                "severity": "阻断",
                "rule": "R-FACT-01",
                "field": "area",
                "before": match.group(0).strip(),
                "category": "面积",
                "detail": (
                    f"描述面积 {value:g} 与登记折算 {expected_area} 平方米不符，须改回登记值"
                ),
            }
        )
    expected_rent = listing["rent_monthly"]
    for match in _RENT_RE.finditer(text):
        value = float(match.group(1) or match.group(2))
        if value == expected_rent:
            continue
        rows.append(
            {
                "kind": "FACT_MISMATCH",
                "severity": "阻断",
                "rule": "R-FACT-01",
                "field": "rent_monthly",
                "before": match.group(0).strip(),
                "category": "月租",
                "detail": f"描述月租 {value:g} 元与登记 {expected_rent:g} 元不符，须改回登记值",
            }
        )
    return rows


def _items(raw_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    ordered = sorted(raw_items, key=lambda item: spec.KIND_ORDER[item["kind"]])
    counters: dict[str, int] = {}
    rows: list[dict[str, Any]] = []
    for item in ordered:
        kind = item["kind"]
        counters[kind] = counters.get(kind, 0) + 1
        item_id = f"{spec.KIND_PREFIX[kind]}-{counters[kind]:02d}"
        rows.append(
            {
                "item_id": item_id,
                "kind": kind,
                "kind_label": spec.KIND_LABELS[kind],
                "severity": item["severity"],
                "rule": item["rule"],
                "rule_text": spec.RULES[item["rule"]],
                "field": item["field"],
                "before": item["before"],
                "category": item["category"],
                "detail": item["detail"],
            }
        )
    return rows


def _level(blocking: int) -> dict[str, str]:
    if blocking <= spec.LEVEL_A_MAX:
        return dict(spec.LEVELS["A"])
    if blocking <= spec.LEVEL_B_MAX:
        return dict(spec.LEVELS["B"])
    return dict(spec.LEVELS["C"])


def _trace_text(text: str, listing: dict[str, Any]) -> str:
    values = [
        f"{listing['area_value']:g} {listing['area_unit']}",
        f"{listing['area_value']:g}{listing['area_unit']}",
        f"{listing['area_sqm']:g} 平方米",
        f"{listing['rent_monthly']:g} 元",
        listing["layout"],
        listing["payment"],
        listing["floor"],
        listing["orientation"],
    ]
    return text + "\n" + "\n".join(values)


def build_facts(case: dict[str, Any]) -> dict[str, Any]:
    facts = case.get("facts")
    if not isinstance(facts, dict):
        raise FactsError("facts must be an object")
    as_of = _iso_date(facts.get("as_of"), "facts.as_of")
    listing = _listing(facts.get("listing"))
    text = _text(facts.get("raw_description"), "facts.raw_description")
    rows = [*_banned(text), *_missing(text), *_unit(listing), *_mismatch(text, listing)]
    items = _items(rows)
    blocking = sum(1 for item in items if item["severity"] == "阻断")
    reminders = len(items) - blocking
    level = _level(blocking)
    return {
        "as_of": as_of.isoformat(),
        "listing": listing,
        "raw_description": text,
        "trace_text": _trace_text(text, listing),
        "items": items,
        "item_ids": [item["item_id"] for item in items],
        "level": level,
        "verdict": spec.VERDICT_LABELS[level["code"]],
        "anchors": {
            "listing_id": listing["listing_id"],
            "area_text": f"{listing['area_sqm']:g}",
            "area_unit": spec.STANDARD_UNIT,
            "layout": listing["layout"],
            "rent_text": f"{listing['rent_monthly']:g}",
            "payment": listing["payment"],
            "floor": listing["floor"],
            "orientation": listing["orientation"],
            "visit_keywords": list(spec.VISIT_KEYWORDS),
        },
        "counts": {
            "items": len(items),
            "blocking": blocking,
            "reminders": reminders,
            "banned_hits": sum(1 for item in items if item["kind"] == "BANNED_WORD"),
            "missing_fields": sum(1 for item in items if item["kind"] == "MISSING_FIELD"),
            "unit_issues": sum(1 for item in items if item["kind"] == "UNIT"),
            "mismatches": sum(1 for item in items if item["kind"] == "FACT_MISMATCH"),
            "rules": len({item["rule"] for item in items}),
        },
    }
