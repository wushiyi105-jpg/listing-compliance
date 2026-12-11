"""Runtime model client behaviour for listing_compliance."""
from __future__ import annotations

import json

import pytest

from listing_compliance.domain import spec
from listing_compliance.domain.facts import build_facts
from listing_compliance.domain.model import (
    ModelConfig,
    ModelConfigError,
    ModelHTTPError,
    ModelOutputError,
    ModelTimeout,
    build_messages,
    generate,
    parse_output,
)
from tests.conftest import ModelState
from tests.fixture_model import valid_output


def _config(url: str, timeout: float = 5.0) -> ModelConfig:
    return ModelConfig(base_url=url, api_key="k", model="m", timeout=timeout)


def test_config_requires_all_vars(monkeypatch) -> None:
    for key in (
        "LISTING_COMPLIANCE_MODEL_BASE_URL",
        "LISTING_COMPLIANCE_MODEL_API_KEY",
        "LISTING_COMPLIANCE_MODEL_NAME",
    ):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(ModelConfigError):
        ModelConfig.from_env()


def test_config_reads_env(monkeypatch) -> None:
    monkeypatch.setenv("LISTING_COMPLIANCE_MODEL_BASE_URL", "http://127.0.0.1:9/v1")
    monkeypatch.setenv("LISTING_COMPLIANCE_MODEL_API_KEY", "k")
    monkeypatch.setenv("LISTING_COMPLIANCE_MODEL_NAME", "m")
    config = ModelConfig.from_env()
    assert config.model == "m"
    assert config.timeout == 60.0


def test_build_messages_carries_items_and_anchors(sample_case: dict) -> None:
    facts = build_facts(sample_case)
    messages = build_messages(facts)
    assert messages[0]["role"] == "system"
    assert "item_ids" in messages[1]["content"]
    user = json.loads(messages[1]["content"].split("\n", 1)[1])
    assert user["item_ids"] == facts["item_ids"]
    assert user["anchors"]["listing_id"] == "LC-2041"
    assert user["output_schema"]["revisions"][0]["rule"] == "string"


def test_parse_output_accepts_fenced_json(sample_case: dict) -> None:
    facts = build_facts(sample_case)
    body = json.dumps(valid_output(facts), ensure_ascii=False)
    parsed = parse_output(f"```json\n{body}\n```")
    assert set(spec.OUTPUT_KEYS) <= set(parsed)


def test_parse_output_requires_keys() -> None:
    with pytest.raises(ModelOutputError):
        parse_output('{"summary": "x", "description": "y", "revisions": [], "checks": []}')


def test_parse_output_requires_arrays() -> None:
    payload = {"summary": "x", "description": "y", "revisions": {}, "checks": [], "risks": []}
    with pytest.raises(ModelOutputError):
        parse_output(json.dumps(payload))


def test_parse_output_requires_text_fields() -> None:
    payload = {"summary": 1, "description": "y", "revisions": [], "checks": [], "risks": []}
    with pytest.raises(ModelOutputError):
        parse_output(json.dumps(payload))


def test_generate_returns_output_and_requests(
    model_env, model_state: ModelState, sample_case: dict
) -> None:
    facts = build_facts(sample_case)
    model_state.content = json.dumps(valid_output(facts), ensure_ascii=False)
    output, requests = generate(ModelConfig.from_env(), facts)
    assert requests == 1
    assert len(output["revisions"]) == 7
    assert model_state.requests == 1


def test_generate_timeout(model_env, model_state: ModelState, sample_case: dict) -> None:
    facts = build_facts(sample_case)
    model_state.content = json.dumps(valid_output(facts), ensure_ascii=False)
    model_state.delay = 0.6
    config = ModelConfig(
        base_url=model_env["LISTING_COMPLIANCE_MODEL_BASE_URL"],
        api_key="k",
        model="m",
        timeout=0.2,
    )
    with pytest.raises(ModelTimeout):
        generate(config, facts)


def test_generate_http_error(model_env, model_state: ModelState, sample_case: dict) -> None:
    model_state.status = 500
    model_state.content = "{}"
    with pytest.raises(ModelHTTPError):
        generate(ModelConfig.from_env(), build_facts(sample_case))


def test_generate_bad_json_body(model_env, model_state: ModelState, sample_case: dict) -> None:
    model_state.raw = "<<not json>>"
    with pytest.raises(ModelOutputError):
        generate(ModelConfig.from_env(), build_facts(sample_case))


def test_generate_empty_content(model_env, model_state: ModelState, sample_case: dict) -> None:
    model_state.content = "   "
    with pytest.raises(ModelOutputError):
        generate(ModelConfig.from_env(), build_facts(sample_case))


def test_generate_missing_choices(model_env, model_state: ModelState, sample_case: dict) -> None:
    model_state.raw = json.dumps({"choices": []})
    with pytest.raises(ModelOutputError):
        generate(ModelConfig.from_env(), build_facts(sample_case))
