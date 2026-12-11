"""Deterministic validation, orchestration and persistence for listing_compliance."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from listing_compliance.domain import spec
from listing_compliance.domain.facts import FactsError, build_facts
from listing_compliance.domain.gate import check_output
from listing_compliance.domain.model import ModelConfig, generate
from listing_compliance.domain.render import render_markdown
from listing_compliance.domain.store import SheetStore

REQUIRED_FIELDS = ("case_id", "title", "context", "facts", "sources")
ARTIFACT_KIND = spec.ARTIFACT_KIND
MODEL_TASK = spec.MODEL_TASK

EDITABLE_KEYS = spec.OUTPUT_KEYS


class CaseValidationError(ValueError):
    """Raised when an input case misses required facts or sources."""


class ReportNotFound(KeyError):
    """Raised when a report id is unknown."""


class ConfirmedVersionError(RuntimeError):
    """Raised when editing a confirmed version."""


class EditsRejected(ValueError):
    """Raised when an edit patch carries unknown keys or breaks the gates."""


class GateFailure(RuntimeError):
    """Raised when the model output fails one or more gates."""

    def __init__(self, gate: dict[str, Any], record: dict[str, Any]) -> None:
        super().__init__(f"gate failed: {gate['failed']}")
        self.gate = gate
        self.record = record


class TamperError(RuntimeError):
    """Raised when a stored sheet no longer matches its proof digest."""


def load_case(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise CaseValidationError("case root must be a JSON object")
    return data


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise CaseValidationError(f"{field} must be a non-empty string")
    return value.strip()


def validate_case(case: dict[str, Any]) -> None:
    for field in REQUIRED_FIELDS:
        if field not in case:
            raise CaseValidationError(f"missing field: {field}")
    for field in ("case_id", "title", "context"):
        _text(case[field], field)
    facts = case["facts"]
    if not isinstance(facts, (dict, list)) or not facts:
        raise CaseValidationError("facts must be a non-empty object or array")
    sources = case["sources"]
    if not isinstance(sources, list) or not sources:
        raise CaseValidationError("sources must be a non-empty array")
    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            raise CaseValidationError(f"sources[{index}] must be an object")
        _text(source.get("name"), f"sources[{index}].name")
        _text(source.get("version"), f"sources[{index}].version")


def canonical_digest(case: dict[str, Any]) -> str:
    payload = json.dumps(case, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _digest(payload: Any) -> str:
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _report_id(input_sha256: str, version: int, output: dict[str, Any]) -> str:
    digest = _digest({"input": input_sha256, "version": version, "output": output})
    return "LC-" + digest[:12].upper()


def build_draft(case: dict[str, Any]) -> dict[str, Any]:
    validate_case(case)
    facts = case["facts"]
    source_refs = [
        {"name": item["name"].strip(), "version": item["version"].strip()}
        for item in case["sources"]
    ]
    return {
        "schema_version": "0.1",
        "case_id": case["case_id"].strip(),
        "status": "model_pending",
        "stage": "bootstrap",
        "artifact_kind": ARTIFACT_KIND,
        "model_task": MODEL_TASK,
        "input_sha256": canonical_digest(case),
        "hard_fact_summary": {
            "fact_groups": len(facts),
            "source_count": len(source_refs),
            "source_versions": sorted({item["version"] for item in source_refs}),
        },
        "source_refs": source_refs,
        "notice": (
            "草稿壳只做输入校验；正式结果必须由运行时模型基于程序给定条目与登记事实生成，"
            "并经 20 项门禁校验后由用户确认保存。"
        ),
    }


def assemble(
    case: dict[str, Any],
    facts: dict[str, Any],
    output: dict[str, Any],
    gate: dict[str, Any],
    version: int = 1,
    status: str = "model_validated",
) -> dict[str, Any]:
    input_sha = canonical_digest(case)
    report_id = _report_id(input_sha, version, output)
    markdown = render_markdown({**case, "report_id": report_id}, facts, output)
    return {
        "report_id": report_id,
        "case_id": case["case_id"],
        "title": case["title"],
        "sources": case["sources"],
        "input_sha256": input_sha,
        "version": version,
        "status": status,
        "item_count": facts["counts"]["items"],
        "blocking": facts["counts"]["blocking"],
        "payload": output,
        "marks": gate,
        "markdown": markdown,
        "edits": [],
        "facts": facts,
        "proof": hashlib.sha256(markdown.encode("utf-8")).hexdigest(),
    }


def _write_evidence(record: dict[str, Any], gate: dict[str, Any], requests: int) -> Path | None:
    target = os.environ.get("LISTING_COMPLIANCE_SYNTHETIC_EVIDENCE", "").strip()
    if not target or not gate["passed"]:
        return None
    facts = record["facts"]
    listing = facts["listing"]
    payload = {
        "synthetic": True,
        "model_run_status": record["status"],
        "http_requests": requests,
        "gate_passed": gate["passed"],
        "gate_checks": gate["checks_count"],
        "gate_failed": gate["failed"],
        "counts": facts["counts"],
        "level": facts["level"],
        "verdict": facts["verdict"],
        "listing_id": listing["listing_id"],
        "area_value": listing["area_value"],
        "area_unit": listing["area_unit"],
        "area_sqm": listing["area_sqm"],
        "rent_monthly": listing["rent_monthly"],
        "item_ids": list(facts["item_ids"]),
        "items": [
            {"item_id": item["item_id"], "kind": item["kind"], "severity": item["severity"]}
            for item in facts["items"]
        ],
        "report_id": record["report_id"],
        "digests": {
            "input_sha256": record["input_sha256"],
            "final_sha256": record["proof"],
            "report_id": record["report_id"],
        },
        "summary_length": len(record["payload"]["summary"]),
        "description_length": len(record["payload"]["description"]),
        "revisions": len(record["payload"]["revisions"]),
        "sheet_bytes": len(record["markdown"].encode("utf-8")),
    }
    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def run_report(
    case: dict[str, Any],
    config: ModelConfig | None = None,
    store: SheetStore | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    validate_case(case)
    store = store or SheetStore()
    facts = build_facts(case)
    config = config or ModelConfig.from_env()
    output, requests = generate(config, facts)
    gate = check_output(output, facts)
    status = "model_validated" if gate["passed"] else "gate_failed"
    record = assemble(case, facts, output, gate, status=status)
    record["requests"] = requests
    store.save(record)
    if not gate["passed"]:
        raise GateFailure(gate, record)
    _write_evidence(record, gate, requests)
    return record, gate


def apply_edits(
    report_id: str, patch: dict[str, Any], store: SheetStore | None = None
) -> dict[str, Any]:
    store = store or SheetStore()
    row = store.get(report_id)
    if row is None:
        raise ReportNotFound(report_id)
    if row["status"] == "confirmed":
        raise ConfirmedVersionError(f"{report_id} is confirmed and cannot be edited")
    if not isinstance(patch, dict) or not patch:
        raise EditsRejected("patch must be a non-empty object")
    unknown = [key for key in patch if key not in EDITABLE_KEYS]
    if unknown:
        raise EditsRejected(f"unknown keys: {unknown}")
    merged = {**row["payload"], **patch}
    gate = check_output(merged, row["facts"])
    if not gate["passed"]:
        raise EditsRejected(f"edited sheet fails gates: {gate['failed']}")
    version = row["version"] + 1
    case = {
        "case_id": row["case_id"],
        "title": row["title"],
        "context": "",
        "facts": {},
        "sources": row["sources"],
    }
    input_sha = row["input_sha256"]
    new_id = _report_id(input_sha, version, merged)
    markdown = render_markdown({**case, "report_id": new_id}, row["facts"], merged)
    edits = [
        *row["edits"],
        {
            "at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "keys": sorted(patch),
        },
    ]
    record = {
        "report_id": new_id,
        "case_id": row["case_id"],
        "title": row["title"],
        "sources": row["sources"],
        "input_sha256": input_sha,
        "version": version,
        "status": "edited",
        "item_count": row["facts"]["counts"]["items"],
        "blocking": row["facts"]["counts"]["blocking"],
        "payload": merged,
        "marks": gate,
        "markdown": markdown,
        "edits": edits,
        "facts": row["facts"],
        "proof": hashlib.sha256(markdown.encode("utf-8")).hexdigest(),
    }
    store.save(record)
    return record


def confirm_report(report_id: str, store: SheetStore | None = None) -> dict[str, Any]:
    store = store or SheetStore()
    row = store.get(report_id)
    if row is None:
        raise ReportNotFound(report_id)
    actual = hashlib.sha256(row["markdown"].encode("utf-8")).hexdigest()
    if actual != row["proof"]:
        raise TamperError(f"{report_id} markdown changed after generation")
    check = check_output(row["payload"], row["facts"])
    if not check["passed"]:
        raise TamperError(f"{report_id} payload no longer passes gates: {check['failed']}")
    if row["status"] == "confirmed":
        return row
    record = {**row, "status": "confirmed", "marks": check, "proof": actual}
    store.save(record)
    return store.get(report_id) or record


__all__ = [
    "ARTIFACT_KIND",
    "MODEL_TASK",
    "CaseValidationError",
    "ConfirmedVersionError",
    "EditsRejected",
    "FactsError",
    "GateFailure",
    "ReportNotFound",
    "TamperError",
    "apply_edits",
    "assemble",
    "build_draft",
    "canonical_digest",
    "confirm_report",
    "load_case",
    "run_report",
    "validate_case",
]
