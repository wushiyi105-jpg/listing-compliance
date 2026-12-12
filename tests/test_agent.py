"""Stage C tests: read-only tools, tool-or-final plan, replay and pages."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from listing_compliance.domain.agent import confirm_agent, run_agent_report
from listing_compliance.domain.engine import TamperError
from listing_compliance.domain.facts import build_facts
from listing_compliance.domain.plan import PlanError
from listing_compliance.domain.store import SheetStore
from listing_compliance.domain.tools import ToolArgumentError, ToolNotFoundError, ToolRegistry
from listing_compliance.iface.web import app
from tests.fixture_model import valid_output

client = TestClient(app)


@pytest.fixture
def sample_facts(sample_case: dict) -> dict:
    return build_facts(sample_case)


def test_seven_tools_and_argument_errors(sample_case: dict, sample_facts: dict) -> None:
    registry = ToolRegistry(sample_facts, sample_case["sources"])
    assert len(registry.describe()) == 7
    assert registry.call("listing_overview", {})["observation"]["listing_id"] == "LC-2041"
    first = sample_facts["items"][0]["item_id"]
    assert registry.call("item_detail", {"item_id": first})["observation"]["item_id"] == first
    assert registry.call("source_lookup", {"source_id": "S1"})["observation"]["version"]
    with pytest.raises(ToolNotFoundError):
        registry.call("missing", {})
    with pytest.raises(ToolArgumentError):
        registry.call("item_detail", {"item_id": "NOPE"})
    with pytest.raises(ToolArgumentError):
        registry.call("listing_overview", {"x": 1})


def test_plan_requires_two_distinct_tools(sample_case: dict, tmp_path) -> None:
    facts = build_facts(sample_case)
    store = SheetStore(tmp_path / "plans.sqlite3")
    steps = iter(
        [
            {"action": "tool", "tool": "listing_overview", "args": {}, "reason": "总览"},
            {"action": "final", "output": valid_output(facts), "reason": "结论"},
        ]
    )
    with pytest.raises(PlanError):
        run_agent_report(sample_case, decide=lambda state, trace: next(steps), store=store)


def test_agent_run_and_confirm_replay(sample_case: dict, tmp_path) -> None:
    facts = build_facts(sample_case)
    store = SheetStore(tmp_path / "plans.sqlite3")
    first = facts["items"][0]["item_id"]
    steps = iter(
        [
            {"action": "tool", "tool": "listing_overview", "args": {}, "reason": "总览"},
            {"action": "tool", "tool": "item_detail", "args": {"item_id": first}, "reason": "条目"},
            {"action": "final", "output": valid_output(facts), "reason": "结论"},
        ]
    )
    record = run_agent_report(sample_case, decide=lambda state, trace: next(steps), store=store)
    assert record["status"] == "model_validated"
    assert record["agent_plan"]["summary"]["tools"] == ["listing_overview", "item_detail"]
    assert len(record["plan_sha256"]) == 64
    assert len(record["final_sha256"]) == 64
    assert confirm_agent(record["report_id"], store)["status"] == "confirmed"


def test_confirm_rejects_tampered_observation(sample_case: dict, tmp_path) -> None:
    facts = build_facts(sample_case)
    store = SheetStore(tmp_path / "plans.sqlite3")
    first = facts["items"][0]["item_id"]
    steps = iter(
        [
            {"action": "tool", "tool": "listing_overview", "args": {}, "reason": "总览"},
            {"action": "tool", "tool": "item_detail", "args": {"item_id": first}, "reason": "条目"},
            {"action": "final", "output": valid_output(facts), "reason": "结论"},
        ]
    )
    record = run_agent_report(sample_case, decide=lambda state, trace: next(steps), store=store)
    plan = record["marks"]["agent_plan"]
    plan["trace"][0]["observation"]["listing_id"] = "LC-9999"
    store.save({**record, "marks": {**record["marks"], "agent_plan": plan}})
    with pytest.raises(TamperError):
        confirm_agent(record["report_id"], store)


def test_agent_http_and_pages(model_env, model_state, sample_case: dict, tmp_path) -> None:
    facts = build_facts(sample_case)
    first = facts["items"][0]["item_id"]
    model_state.queue = [
        json.dumps(
            {"action": "tool", "tool": "listing_overview", "args": {}, "reason": "总览"},
            ensure_ascii=False,
        ),
        json.dumps(
            {
                "action": "tool",
                "tool": "item_detail",
                "args": {"item_id": first},
                "reason": "条目",
            },
            ensure_ascii=False,
        ),
        json.dumps(
            {"action": "final", "output": valid_output(facts), "reason": "结论"},
            ensure_ascii=False,
        ),
    ]
    response = client.post("/agent/reports", json=sample_case)
    assert response.status_code == 200
    body = response.json()
    assert body["steps"] == 3
    assert body["tools"] == ["listing_overview", "item_detail"]
    for path in ("/", "/workbench", "/intake", "/reports-page", "/agent", "/settings", "/about"):
        assert client.get(path).status_code == 200
    assert client.get(body["page"]).status_code == 200
    assert client.get("/static/app.css").status_code == 200


def test_agent_endpoint_maps_plan_error(model_env, model_state, sample_case: dict) -> None:
    model_state.queue = [
        json.dumps(
            {"action": "final", "output": valid_output(build_facts(sample_case)), "reason": "跳步"},
            ensure_ascii=False,
        )
    ]
    response = client.post("/agent/reports", json=sample_case)
    assert response.status_code == 422
    assert "final before any successful tool call" in response.json()["detail"]
