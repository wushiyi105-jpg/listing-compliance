"""Deterministic rule checks for the listing-compliance facts layer."""
from __future__ import annotations

import copy

import pytest

from listing_compliance.domain.facts import FactsError, build_facts


def _case(sample_case: dict) -> dict:
    return copy.deepcopy(sample_case)


def test_sample_counts(sample_case: dict) -> None:
    facts = build_facts(sample_case)
    counts = facts["counts"]
    assert counts["items"] == 7
    assert counts["blocking"] == 4
    assert counts["reminders"] == 3
    assert counts["banned_hits"] == 3
    assert counts["missing_fields"] == 2
    assert counts["unit_issues"] == 1
    assert counts["mismatches"] == 1
    assert counts["rules"] == 5


def test_sample_area_is_converted(sample_case: dict) -> None:
    listing = build_facts(sample_case)["listing"]
    assert listing["area_unit"] == "平方英尺"
    assert listing["area_sqm"] == 89.2
    assert listing["area_standard"] is False


def test_item_ids_follow_kind_order(sample_case: dict) -> None:
    facts = build_facts(sample_case)
    assert facts["item_ids"] == [
        "BW-01",
        "BW-02",
        "BW-03",
        "MR-01",
        "MR-02",
        "UN-01",
        "FM-01",
    ]
    severities = [item["severity"] for item in facts["items"]]
    assert severities.count("阻断") == 4


def test_standard_unit_drops_unit_item(sample_case: dict) -> None:
    case = _case(sample_case)
    case["facts"]["listing"]["area"] = {"value": 89, "unit": "平方米"}
    case["facts"]["raw_description"] = case["facts"]["raw_description"].replace("120 平", "89 平")
    facts = build_facts(case)
    assert facts["counts"]["unit_issues"] == 0
    assert facts["listing"]["area_sqm"] == 89.0
    assert "UN-01" not in facts["item_ids"]


def test_banned_word_hit_is_reported(sample_case: dict) -> None:
    case = _case(sample_case)
    case["facts"]["raw_description"] += "本房源为学区房。"
    facts = build_facts(case)
    hits = [item for item in facts["items"] if item["kind"] == "BANNED_WORD"]
    assert any(item["before"] == "学区房" for item in hits)
    assert any(item["severity"] == "阻断" for item in hits if item["before"] == "学区房")


def test_missing_fields_use_placeholder(sample_case: dict) -> None:
    facts = build_facts(sample_case)
    missing = [item for item in facts["items"] if item["kind"] == "MISSING_FIELD"]
    assert [item["field"] for item in missing] == ["floor", "visit"]
    assert all(item["before"] == "（原文未写）" for item in missing)


def test_rent_mismatch_is_reported(sample_case: dict) -> None:
    case = _case(sample_case)
    raw = case["facts"]["raw_description"]
    case["facts"]["raw_description"] = raw.replace("4200 元", "3500 元")
    facts = build_facts(case)
    mismatches = [item for item in facts["items"] if item["kind"] == "FACT_MISMATCH"]
    assert any(item["field"] == "rent_monthly" for item in mismatches)
    assert facts["counts"]["mismatches"] == 2


def test_area_tolerance_accepts_rounding(sample_case: dict) -> None:
    case = _case(sample_case)
    case["facts"]["raw_description"] = case["facts"]["raw_description"].replace("120 平", "89 平")
    facts = build_facts(case)
    assert facts["counts"]["mismatches"] == 0


def test_clean_listing_is_level_a(sample_case: dict) -> None:
    case = _case(sample_case)
    case["facts"]["listing"]["area"] = {"value": 89, "unit": "平方米"}
    case["facts"]["raw_description"] = (
        "东湖花园 89 平方米两室一厅，6/18 层朝南，月租 4200 元，押一付三，看房提前预约。"
    )
    facts = build_facts(case)
    assert facts["items"] == []
    assert facts["level"]["code"] == "A"
    assert facts["counts"]["blocking"] == 0


def test_two_blocking_is_level_b(sample_case: dict) -> None:
    case = _case(sample_case)
    case["facts"]["listing"]["area"] = {"value": 89, "unit": "平方米"}
    case["facts"]["raw_description"] = (
        "东湖花园 89 平方米两室一厅，6/18 层朝南，月租 4200 元，押一付三，看房提前预约，"
        "保证入学隔壁小学，未来升值空间大。"
    )
    facts = build_facts(case)
    assert facts["counts"]["blocking"] == 2
    assert facts["level"]["code"] == "B"


def test_counts_add_up(sample_case: dict) -> None:
    facts = build_facts(sample_case)
    counts = facts["counts"]
    assert counts["items"] == counts["blocking"] + counts["reminders"]
    assert counts["items"] == (
        counts["banned_hits"]
        + counts["missing_fields"]
        + counts["unit_issues"]
        + counts["mismatches"]
    )


def test_anchors_carry_expected_values(sample_case: dict) -> None:
    anchors = build_facts(sample_case)["anchors"]
    assert anchors["listing_id"] == "LC-2041"
    assert anchors["area_text"] == "89.2"
    assert anchors["rent_text"] == "4200"
    assert anchors["floor"] == "6/18"
    assert anchors["payment"] == "押一付三"


BAD_FACTS = [
    ("not_object", lambda facts: facts.update(listing=[])),
    ("bad_as_of", lambda facts: facts.update(as_of="2026/12/11")),
    ("unknown_unit", lambda facts: facts["listing"].update(area={"value": 89, "unit": "尺"})),
    ("negative_area", lambda facts: facts["listing"].update(area={"value": -1, "unit": "平方米"})),
    ("rent_too_low", lambda facts: facts["listing"].update(rent_monthly=1)),
    ("empty_description", lambda facts: facts.update(raw_description="   ")),
    (
        "bad_available_date",
        lambda facts: facts["listing"].update(available_from="2026-13-40"),
    ),
]


@pytest.mark.parametrize(("label", "mutate"), BAD_FACTS, ids=[item[0] for item in BAD_FACTS])
def test_invalid_facts_raise(sample_case: dict, label: str, mutate) -> None:
    case = _case(sample_case)
    mutate(case["facts"])
    try:
        build_facts(case)
    except FactsError:
        return
    raise AssertionError(f"{label} must raise FactsError")
