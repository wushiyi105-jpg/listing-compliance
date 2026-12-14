"""Runtime model client for the listing-compliance revision sheet."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

from listing_compliance.domain import spec

SYSTEM_PROMPT = """你是中介房源描述的合规改写助手：把程序核对出的待修订条目改写成可发布的描述。

硬规则：
1. revisions 的 item_id 必须与输入 item_ids 完全一致，不得增删、改名或合并。
2. before 必须照抄程序给出的 before 片段，不得改写、缩写或补写原文没有的内容。
3. rule 必须照抄该条目给出的 rule，不得自行换规则或编号。
4. summary 必须原样包含：房源编号、合规等级 X、待修订 N 项、阻断 B 条，数字照抄输入。
5. description 必须写成 200-800 字的完整房源描述，并写清面积、户型、月租、押付方式、
   楼层、朝向与看房方式；面积写 X 平方米、月租写 Y 元，数字照抄程序给的折算值。
6. after 是改写后的合规表述，不得出现任何违禁词与承诺类话术，也不得出现新的数字。
7. note 必须写清为什么这样改，并带上该条目的 item_id。
8. checks 是发布前要人工核对的动作，每条都要写清核对什么、核对几份记录；
   risks 是误判与合规风险，不得给出对房源或业主的夸大评价。
9. 你只改写描述与对照条目，不改面积、租金、单位折算和合规等级，不做发布决定。"""


class ModelConfigError(RuntimeError):
    """Raised when runtime model configuration is missing."""


class ModelTimeout(RuntimeError):
    """Raised when the model call times out."""


class ModelHTTPError(RuntimeError):
    """Raised when the model endpoint returns a non-2xx response."""


class ModelOutputError(RuntimeError):
    """Raised when the model output cannot be parsed as the expected envelope."""


@dataclass(frozen=True)
class ModelConfig:
    base_url: str
    api_key: str
    model: str
    timeout: float = 60.0

    @classmethod
    def from_env(cls) -> ModelConfig:
        """Compatibility helper for stage-A tests; business paths use resolve_config()."""
        base_url = os.environ.get("LISTING_COMPLIANCE_MODEL_BASE_URL", "").strip()
        api_key = os.environ.get("LISTING_COMPLIANCE_MODEL_API_KEY", "").strip()
        model = os.environ.get("LISTING_COMPLIANCE_MODEL_NAME", "").strip()
        if not base_url or not api_key or not model:
            raise ModelConfigError(
                "LISTING_COMPLIANCE_MODEL_BASE_URL / LISTING_COMPLIANCE_MODEL_API_KEY / "
                "LISTING_COMPLIANCE_MODEL_NAME must be set"
            )
        timeout = float(os.environ.get("LISTING_COMPLIANCE_MODEL_TIMEOUT", "60") or 60)
        return cls(base_url=base_url, api_key=api_key, model=model, timeout=timeout)


def resolve_config() -> ModelConfig:
    """Resolve the effective per-field configuration on every call."""
    from listing_compliance.domain.ai_settings import effective_config

    return effective_config()


class HttpTransport:
    """Single-shot JSON POST to an OpenAI-compatible chat endpoint."""

    def __init__(self, config: ModelConfig) -> None:
        self.config = config
        self.requests_made = 0

    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        api_key = self.config.api_key.strip()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        return headers

    def post(self, messages: list[dict[str, str]]) -> dict[str, Any]:
        payload = json.dumps(
            {"model": self.config.model, "messages": messages, "temperature": 0.2},
            ensure_ascii=False,
        ).encode("utf-8")
        request = urllib.request.Request(
            self.config.base_url.rstrip("/") + "/chat/completions",
            data=payload,
            headers=self._headers(),
            method="POST",
        )
        self.requests_made += 1
        try:
            with urllib.request.urlopen(request, timeout=self.config.timeout) as response:
                body = response.read().decode("utf-8")
        except TimeoutError as exc:
            raise ModelTimeout("model call timed out") from exc
        except urllib.error.HTTPError as exc:
            raise ModelHTTPError(f"model endpoint returned HTTP {exc.code}") from exc
        except urllib.error.URLError as exc:
            raise ModelHTTPError(f"model endpoint unreachable: {exc.reason}") from exc
        try:
            return json.loads(body)
        except json.JSONDecodeError as exc:
            raise ModelOutputError("model response is not JSON") from exc


def build_messages(facts: dict[str, Any]) -> list[dict[str, str]]:
    payload = {
        "as_of": facts["as_of"],
        "listing": facts["listing"],
        "raw_description": facts["raw_description"],
        "items": facts["items"],
        "item_ids": facts["item_ids"],
        "level": facts["level"],
        "verdict": facts["verdict"],
        "anchors": facts["anchors"],
        "counts": facts["counts"],
        "output_schema": {
            "summary": "string",
            "description": "string",
            "revisions": [
                {
                    "item_id": "string",
                    "before": "string",
                    "after": "string",
                    "rule": "string",
                    "note": "string",
                }
            ],
            "checks": ["string"],
            "risks": ["string"],
        },
    }
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": (
                "下面是程序核对出的待修订条目与登记事实，请只输出 JSON 对象，不要输出其他文字：\n"
                + json.dumps(payload, ensure_ascii=False, indent=2)
            ),
        },
    ]


def parse_envelope(payload: dict[str, Any]) -> str:
    try:
        choices = payload["choices"]
        content = choices[0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ModelOutputError("response misses choices[0].message.content") from exc
    if not isinstance(content, str) or not content.strip():
        raise ModelOutputError("model content is empty")
    return content.strip()


def parse_output(content: str) -> dict[str, Any]:
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 3 and lines[-1].strip().startswith("```"):
            text = "\n".join(lines[1:-1])
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ModelOutputError("model content is not a JSON object") from exc
    if not isinstance(data, dict):
        raise ModelOutputError("model output must be a JSON object")
    missing = [key for key in spec.OUTPUT_KEYS if key not in data]
    if missing:
        raise ModelOutputError(f"model output misses keys: {missing}")
    for key in ("revisions", "checks", "risks"):
        if not isinstance(data[key], list):
            raise ModelOutputError(f"{key} must be an array")
    if not isinstance(data["summary"], str) or not isinstance(data["description"], str):
        raise ModelOutputError("summary and description must be strings")
    return data


def generate(config: ModelConfig, facts: dict[str, Any]) -> tuple[dict[str, Any], int]:
    transport = HttpTransport(config)
    raw = transport.post(build_messages(facts))
    output = parse_output(parse_envelope(raw))
    return output, transport.requests_made


def probe_model(config: ModelConfig | None = None) -> dict[str, Any]:
    """Send one minimal request to verify the runtime model configuration."""
    config = config or resolve_config()
    transport = HttpTransport(config)
    envelope = transport.post(
        [{"role": "user", "content": '只回复 {"status":"ok"}，不要输出其他文字。'}]
    )
    content = parse_envelope(envelope)
    return {"status": "ok", "detail": content[:80], "requests": transport.requests_made}
