"""End-to-end flows for listing_compliance: engine, CLI, web."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from listing_compliance.domain.engine import (
    ConfirmedVersionError,
    EditsRejected,
    GateFailure,
    TamperError,
    apply_edits,
    confirm_report,
    run_report,
)
from listing_compliance.domain.facts import build_facts
from listing_compliance.domain.model import ModelConfigError
from listing_compliance.domain.store import SheetStore
from listing_compliance.iface.cli import app as cli_app
from listing_compliance.iface.web import app as web_app
from tests.conftest import ModelState
from tests.fixture_model import valid_output

runner = CliRunner()
client = TestClient(web_app)
SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "listing-compliance-case.json"


def _prime(model_state: ModelState, sample_case: dict, mutate=None) -> None:
    output = valid_output(build_facts(sample_case))
    if mutate is not None:
        mutate(output)
    model_state.content = json.dumps(output, ensure_ascii=False)


def _run(model_env, model_state: ModelState, sample_case: dict) -> dict:
    _prime(model_state, sample_case)
    record, gate = run_report(sample_case)
    assert gate["passed"] is True
    return record


def test_run_persists_report(model_env, model_state: ModelState, sample_case: dict) -> None:
    record = _run(model_env, model_state, sample_case)
    assert record["report_id"].startswith("LC-")
    assert record["version"] == 1
    assert record["status"] == "model_validated"
    row = SheetStore().get(record["report_id"])
    assert row is not None
    assert row["item_count"] == 7
    assert row["blocking"] == 4
    assert row["marks"]["checks_count"] == 20
    assert "房源描述修订对照" in row["markdown"]


def test_gate_failure_is_stored(model_env, model_state: ModelState, sample_case: dict) -> None:
    _prime(model_state, sample_case, mutate=lambda out: out.update(summary="太短"))
    with pytest.raises(GateFailure) as exc:
        run_report(sample_case)
    assert "G1-1" in exc.value.gate["failed"]
    row = SheetStore().get(exc.value.record["report_id"])
    assert row is not None
    assert row["status"] == "gate_failed"


def test_model_unconfigured(model_env, monkeypatch, sample_case: dict) -> None:
    for key in (
        "LISTING_COMPLIANCE_MODEL_BASE_URL",
        "LISTING_COMPLIANCE_MODEL_API_KEY",
        "LISTING_COMPLIANCE_MODEL_NAME",
    ):
        monkeypatch.delenv(key, raising=False)
    with pytest.raises(ModelConfigError):
        run_report(sample_case)


def test_evidence_written(
    model_env, model_state: ModelState, sample_case: dict, tmp_path: Path, monkeypatch
) -> None:
    target = tmp_path / "evidence" / "synthetic.json"
    monkeypatch.setenv("LISTING_COMPLIANCE_SYNTHETIC_EVIDENCE", str(target))
    record = _run(model_env, model_state, sample_case)
    payload = json.loads(target.read_text(encoding="utf-8"))
    assert payload["gate_checks"] == 20
    assert payload["report_id"] == record["report_id"]
    assert payload["counts"]["items"] == 7
    assert payload["level"]["code"] == "C"
    assert payload["area_sqm"] == 89.2
    assert payload["sheet_bytes"] > 2000


def test_apply_edits_bumps_version(model_env, model_state: ModelState, sample_case: dict) -> None:
    record = _run(model_env, model_state, sample_case)
    longer = record["payload"]["description"] + " "
    edited = apply_edits(record["report_id"], {"description": longer})
    assert edited["version"] == 2
    assert edited["status"] == "edited"
    assert edited["report_id"] != record["report_id"]
    assert edited["edits"][0]["keys"] == ["description"]


def test_apply_edits_rejects_unknown_key(
    model_env, model_state: ModelState, sample_case: dict
) -> None:
    record = _run(model_env, model_state, sample_case)
    with pytest.raises(EditsRejected):
        apply_edits(record["report_id"], {"magic": 1})


def test_apply_edits_rejects_broken_gate(
    model_env, model_state: ModelState, sample_case: dict
) -> None:
    record = _run(model_env, model_state, sample_case)
    with pytest.raises(EditsRejected):
        apply_edits(record["report_id"], {"description": "短"})


def test_confirmed_version_is_locked(
    model_env, model_state: ModelState, sample_case: dict
) -> None:
    record = _run(model_env, model_state, sample_case)
    confirmed = confirm_report(record["report_id"])
    assert confirmed["status"] == "confirmed"
    assert confirm_report(record["report_id"])["status"] == "confirmed"
    with pytest.raises(ConfirmedVersionError):
        apply_edits(record["report_id"], {"description": record["payload"]["description"] + " "})


def test_tamper_is_detected(model_env, model_state: ModelState, sample_case: dict) -> None:
    record = _run(model_env, model_state, sample_case)
    conn = sqlite3.connect(SheetStore().path)
    conn.execute(
        "UPDATE sheets SET markdown = markdown || '篡改' WHERE report_id = ?",
        (record["report_id"],),
    )
    conn.commit()
    conn.close()
    with pytest.raises(TamperError):
        confirm_report(record["report_id"])


def test_cli_intake_and_doctor() -> None:
    result = runner.invoke(cli_app, ["doctor"])
    assert result.exit_code == 0, result.output
    assert "gates=20" in result.output


def test_cli_run_show_export_confirm_history(
    model_env, model_state: ModelState, sample_case: dict, tmp_path: Path
) -> None:
    _prime(model_state, sample_case)
    result = runner.invoke(cli_app, ["run", "--input", str(SAMPLE)], env=model_env)
    assert result.exit_code == 0, result.output
    assert "门禁 20 项全部通过" in result.output
    report_id = result.output.split("修订对照完成：")[1].split()[0]
    assert runner.invoke(cli_app, ["show", "-r", report_id], env=model_env).exit_code == 0
    out = tmp_path / "sheet.md"
    ex = runner.invoke(cli_app, ["export", "-r", report_id, "-o", str(out)], env=model_env)
    assert ex.exit_code == 0
    assert out.read_text(encoding="utf-8").startswith("# 房源合规")
    assert runner.invoke(cli_app, ["confirm", "-r", report_id], env=model_env).exit_code == 0
    assert runner.invoke(cli_app, ["history"], env=model_env).exit_code == 0
    assert runner.invoke(cli_app, ["show", "-r", "LC-NOPE"], env=model_env).exit_code == 5


def test_cli_bad_input_exit_code(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text('{"case_id": "x"}', encoding="utf-8")
    result = runner.invoke(cli_app, ["intake", "-i", str(bad), "-o", str(tmp_path / "d.json")])
    assert result.exit_code == 2


def test_web_surface(model_env, model_state: ModelState, sample_case: dict) -> None:
    _prime(model_state, sample_case)
    assert client.get("/").status_code == 200
    assert client.get("/healthz").json()["gates"] == "20"
    created = client.post("/reports", json=sample_case)
    assert created.status_code == 200, created.text
    report_id = created.json()["report_id"]
    assert client.get(f"/reports/{report_id}").status_code == 200
    page = client.get(f"/reports/{report_id}/page")
    assert page.status_code == 200
    assert "20 项门禁明细" in page.text
    sheet = client.get(f"/reports/{report_id}/sheet")
    assert sheet.status_code == 200
    assert "房源描述修订对照" in sheet.text
    assert client.get("/reports/LC-NOPE").status_code == 404
    assert client.post(f"/reports/{report_id}/confirm").status_code == 200
    locked = client.post(f"/reports/{report_id}/edits", json={"description": "改"})
    assert locked.status_code == 409


def test_web_model_unconfigured(model_env, monkeypatch, sample_case: dict) -> None:
    for key in (
        "LISTING_COMPLIANCE_MODEL_BASE_URL",
        "LISTING_COMPLIANCE_MODEL_API_KEY",
        "LISTING_COMPLIANCE_MODEL_NAME",
    ):
        monkeypatch.delenv(key, raising=False)
    assert client.post("/reports", json=sample_case).status_code == 503
    assert client.post("/sample").status_code == 503


def test_web_sample_and_validation(model_env, model_state: ModelState, sample_case: dict) -> None:
    _prime(model_state, sample_case)
    sample = client.post("/sample")
    assert sample.status_code == 200, sample.text
    assert sample.json()["items"] == 7
    bad = dict(sample_case)
    bad["sources"] = []
    assert client.post("/intake", json=bad).status_code == 422
