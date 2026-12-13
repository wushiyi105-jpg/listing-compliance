# 房源合规

中介房源描述工具. This repository is an independent task tool for the "房产/建筑" domain, not a generic chat wrapper.

## Stage

Stage B: the runtime model takes part in the core task and the whole path is closed.

- Code first: square-metre conversion (square foot / ping / mu), required-field probes, banned-word scan, and description-vs-record comparison; a blocking count yields compliance level A/B/C.
- Model second: rewrite one publishable listing description inside the program-provided revision items and record facts, plus a `before → after` revision row per item.
- Twenty gates stand before persistence: structure, item set, copied numbers, source traceability, banned-word clear, anchors, forbidden phrasing.

## Core model task

> 生成符合事实与合规规则的房源描述并逐项校验

Formal artifact: 房源描述修订对照

Area, rent, unit conversion and compliance level are computed by code first and cannot be rewritten by the model. Missing model configuration, timeouts, invalid output, and gate failures keep an explicit failure state; they never fabricate success.

## Quick start

```bash
python -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
python -m listing_compliance intake --input examples/listing-compliance-case.json --out draft.json

export LISTING_COMPLIANCE_MODEL_BASE_URL=http://127.0.0.1:8000/v1
export LISTING_COMPLIANCE_MODEL_API_KEY=synthetic-key
export LISTING_COMPLIANCE_MODEL_NAME=synthetic-model
python -m listing_compliance run --input examples/listing-compliance-case.json

uvicorn listing_compliance.iface.web:app --reload
```

CLI: `intake` / `run` / `show` / `export` / `revise` / `confirm` / `history` / `doctor`.
Web: `GET /`, `POST /intake`, `POST /reports`, `GET /reports`, `GET /reports/{id}`,
`GET /reports/{id}/page`, `GET /reports/{id}/sheet`, `POST /reports/{id}/edits`,
`POST /reports/{id}/confirm`, `POST /sample`, `GET /healthz`.

## Author

Alistair Monroe · GitHub @wushiyi105-jpg · ValterRandy@outlook.com
