"""Seven families, twenty gates for the listing-compliance revision sheet."""
from __future__ import annotations

from typing import Any

from listing_compliance.domain import spec


def _length_ok(text: Any, low: int, high: int) -> bool:
    return isinstance(text, str) and low <= len(text.strip()) <= high


def _revision_text(item: dict[str, Any]) -> str:
    parts = [item.get("after", ""), item.get("note", "")]
    return "\n".join(part for part in parts if isinstance(part, str))


def _all_text(output: dict[str, Any]) -> str:
    parts = [output.get("summary", ""), output.get("description", "")]
    for item in output.get("revisions", []):
        if isinstance(item, dict):
            parts.append(_revision_text(item))
    for key in ("checks", "risks"):
        parts.extend(item for item in output.get(key, []) if isinstance(item, str))
    return "\n".join(part for part in parts if isinstance(part, str))


def _keys_exact(item: dict[str, Any]) -> bool:
    return tuple(sorted(item.keys())) == tuple(sorted(spec.REVISION_KEYS))


def check_output(output: dict[str, Any], facts: dict[str, Any]) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    anchors = facts["anchors"]
    counts = facts["counts"]
    by_id = {item["item_id"]: item for item in facts["items"]}

    def record(check_id: str, title: str, passed: bool, detail: str = "") -> None:
        checks.append({"id": check_id, "title": title, "passed": bool(passed), "detail": detail})

    summary = output.get("summary", "")
    description = output.get("description", "")
    revisions = [item for item in output.get("revisions", []) if isinstance(item, dict)]
    checks_body = [item for item in output.get("checks", []) if isinstance(item, str)]
    risks = [item for item in output.get("risks", []) if isinstance(item, str)]
    ids = [item.get("item_id") for item in revisions]
    text = _all_text(output)

    # G1 structure
    record(
        "G1-1",
        "summary 长度 150-450",
        _length_ok(summary, *spec.LIMITS["summary"]),
        f"len={len(summary) if isinstance(summary, str) else 'n/a'}",
    )
    shape_ok = (
        len(revisions) == len(facts["items"])
        and all(_keys_exact(item) for item in revisions)
        and len(set(ids)) == len(ids)
    )
    record("G1-2", "修订条数与字段集", shape_ok, f"revisions={len(revisions)}")
    record(
        "G1-3",
        "before 2-80 字",
        all(_length_ok(item.get("before"), *spec.LIMITS["before"]) for item in revisions),
    )
    record(
        "G1-4",
        "after 10-120 字",
        all(_length_ok(item.get("after"), *spec.LIMITS["after"]) for item in revisions),
    )
    record(
        "G1-5",
        "note 20-100 字",
        all(_length_ok(item.get("note"), *spec.LIMITS["note"]) for item in revisions),
    )
    c_low, c_high, c_item_low, c_item_high = spec.LIMITS["checks"]
    r_low, r_high, r_item_low, r_item_high = spec.LIMITS["risks"]
    record(
        "G1-6",
        "description 与 checks / risks 长度条数",
        _length_ok(description, *spec.LIMITS["description"])
        and c_low <= len(checks_body) <= c_high
        and all(c_item_low <= len(item.strip()) <= c_item_high for item in checks_body)
        and r_low <= len(risks) <= r_high
        and all(r_item_low <= len(item.strip()) <= r_item_high for item in risks),
        f"description={len(description) if isinstance(description, str) else 'n/a'}",
    )

    # G2 coverage
    expected = list(facts["item_ids"])
    missing = [item for item in expected if item not in ids]
    extra = [item for item in ids if item not in expected]
    record(
        "G2-1",
        "修订集合与程序严格相等",
        not missing and not extra and len(ids) == len(expected),
        f"missing={missing} extra={extra}",
    )
    rule_ok = True
    rule_detail = ""
    for item in revisions:
        source = by_id.get(item.get("item_id"))
        if source is None or item.get("rule") != source["rule"]:
            rule_ok = False
            rule_detail = f"{item.get('item_id')} rule={item.get('rule')}"
            break
    record("G2-2", "rule 照抄本条目规则号", rule_ok, rule_detail)
    record(
        "G2-3",
        "description 覆盖户型、押付与看房方式",
        all(word in description for word in (anchors["layout"], anchors["payment"]))
        and any(word in description for word in anchors["visit_keywords"]),
    )
    record(
        "G2-4",
        "summary 标明房源编号与合规等级",
        f"房源编号 {anchors['listing_id']}" in summary
        and f"合规等级 {facts['level']['code']}" in summary,
    )

    # G3 numbers
    record(
        "G3-1",
        "面积照抄折算值与单位",
        anchors["area_text"] in description and anchors["area_unit"] in description,
    )
    record(
        "G3-2",
        "月租照抄登记值",
        anchors["rent_text"] in description and "元" in description,
    )
    record("G3-3", "楼层照抄", anchors["floor"] in description)
    record("G3-4", "朝向照抄", anchors["orientation"] in description)

    # G4 traceability
    trace_ok = True
    trace_detail = ""
    for item in revisions:
        source = by_id.get(item.get("item_id"))
        if source is None:
            continue
        before = item.get("before", "")
        if before != source["before"]:
            trace_ok = False
            trace_detail = f"{item.get('item_id')} before 未照抄程序片段"
            break
        if before != spec.MISSING_MARK and before not in facts["trace_text"]:
            trace_ok = False
            trace_detail = f"{item.get('item_id')} before 不在原文或登记事实中"
            break
    record("G4-1", "before 照抄原文或登记事实", trace_ok, trace_detail)
    note_ok = all(
        str(item.get("item_id", "")) in str(item.get("note", "")) for item in revisions
    )
    record("G4-2", "note 带本条目编号", note_ok)

    # G5 clean description
    hits = [phrase for phrase, *_ in spec.BANNED_WORDS if phrase in description]
    record("G5-1", "description 不含违禁词", not hits, f"hits={hits}")

    # G6 anchors
    record(
        "G6-1",
        "summary 带待修订与阻断条数",
        f"待修订 {counts['items']} 项" in summary and f"阻断 {counts['blocking']} 条" in summary,
    )
    record(
        "G6-2",
        "checks 带核对动作与数量",
        all(
            any(word in item for word in spec.CHECK_ACTIONS) and any(ch.isdigit() for ch in item)
            for item in checks_body
        ),
    )

    # G7 forbidden phrases
    forbidden = [phrase for phrase in spec.FORBIDDEN_PHRASES if phrase in text]
    record("G7-1", "不含承诺与保证类话术", not forbidden, f"hits={forbidden}")

    failed = [item["id"] for item in checks if not item["passed"]]
    return {
        "passed": not failed,
        "checks": checks,
        "checks_count": len(checks),
        "failed": failed,
    }
