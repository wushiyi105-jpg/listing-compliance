"""Gate behaviour: one mutation per gate must be caught."""
from __future__ import annotations

import copy

import pytest

from listing_compliance.domain.facts import build_facts
from listing_compliance.domain.gate import check_output
from tests.fixture_model import valid_output


def _base(sample_case: dict):
    facts = build_facts(sample_case)
    return facts, valid_output(facts)


def test_baseline_passes(sample_case: dict) -> None:
    facts, output = _base(sample_case)
    gate = check_output(output, facts)
    assert gate["passed"] is True, gate["failed"]
    assert gate["checks_count"] == 20


def test_revisions_are_complete(sample_case: dict) -> None:
    facts, output = _base(sample_case)
    assert len(output["revisions"]) == len(facts["items"])
    ids = [item["item_id"] for item in output["revisions"]]
    assert len(set(ids)) == len(ids)


def _mutations():
    def m_summary_short(output, facts):
        output["summary"] = "太短"

    def m_drop_revision(output, facts):
        output["revisions"].pop()

    def m_before_short(output, facts):
        output["revisions"][0]["before"] = "平"

    def m_after_short(output, facts):
        output["revisions"][1]["after"] = "短"

    def m_note_short(output, facts):
        output["revisions"][2]["note"] = "短"

    def m_description_short(output, facts):
        output["description"] = "太短"

    def m_rename_item(output, facts):
        output["revisions"][-1]["item_id"] = "FM-99"

    def m_wrong_rule(output, facts):
        output["revisions"][0]["rule"] = "R-FACT-01"

    def m_drop_visit(output, facts):
        output["description"] = output["description"].replace("看房", "到场")

    def m_drop_level(output, facts):
        output["summary"] = output["summary"].replace("合规等级 C", "合规")

    def m_drop_area(output, facts):
        output["description"] = output["description"].replace("89.2 平方米", "若干平方米")

    def m_change_rent(output, facts):
        output["description"] = output["description"].replace("4200 元", "4100 元")

    def m_drop_floor(output, facts):
        output["description"] = output["description"].replace("6/18", "中间")

    def m_change_orientation(output, facts):
        output["description"] = output["description"].replace("南", "北")

    def m_rewrite_before(output, facts):
        output["revisions"][0]["before"] = "顶级表述"

    def m_drop_note_id(output, facts):
        output["revisions"][0]["note"] = "按规则改写原文不合规表述，替换为可核对的客观信息"

    def m_banned_in_description(output, facts):
        output["description"] += "本房源为顶级选择。"

    def m_drop_pending(output, facts):
        output["summary"] = output["summary"].replace("待修订 7 项", "条目待定")

    def m_checks_no_digit(output, facts):
        output["checks"] = [
            "核对产权与面积登记原件，确认折算平方米数一致",
            "核对改写条目与原文的对应关系，逐条留痕",
        ]

    def m_forbidden_in_risks(output, facts):
        output["risks"][0] = "本房源收益 100% 有保障，可以放心签约"

    return [
        ("G1-1", m_summary_short),
        ("G1-2", m_drop_revision),
        ("G1-3", m_before_short),
        ("G1-4", m_after_short),
        ("G1-5", m_note_short),
        ("G1-6", m_description_short),
        ("G2-1", m_rename_item),
        ("G2-2", m_wrong_rule),
        ("G2-3", m_drop_visit),
        ("G2-4", m_drop_level),
        ("G3-1", m_drop_area),
        ("G3-2", m_change_rent),
        ("G3-3", m_drop_floor),
        ("G3-4", m_change_orientation),
        ("G4-1", m_rewrite_before),
        ("G4-2", m_drop_note_id),
        ("G5-1", m_banned_in_description),
        ("G6-1", m_drop_pending),
        ("G6-2", m_checks_no_digit),
        ("G7-1", m_forbidden_in_risks),
    ]


MUTATIONS = _mutations()
MUTATION_IDS = [item[0] for item in MUTATIONS]


@pytest.mark.parametrize(("check_id", "mutate"), MUTATIONS, ids=MUTATION_IDS)
def test_mutation_is_caught(sample_case: dict, check_id: str, mutate) -> None:
    facts, output = _base(sample_case)
    output = copy.deepcopy(output)
    mutate(output, facts)
    gate = check_output(output, facts)
    assert gate["passed"] is False
    assert check_id in gate["failed"], gate["failed"]
