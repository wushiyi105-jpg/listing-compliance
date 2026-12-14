# 房源合规

中介房源描述工具。本仓从「房产/建筑」场景的独立任务出发，不做通用聊天壳。

## 当前阶段

阶段 B 完成：运行时模型参与核心任务，串成可独立接任务、执行、返回结果的闭环。

- 程序先算：面积单位折算（平方英尺/坪/亩 → 平方米）、必填项探针、违禁词扫描、原文数字与登记事实比对，并按阻断条数定出合规等级。
- 模型后写：在程序给定的待修订条目与登记事实范围内，重写一份可发布的房源描述，并逐条目给出 `before → after` 修订与理由。
- 20 项门禁守在落库前：结构、条目集合、数字照抄、原文回溯、违禁词清零、锚点、禁用语。

## 核心模型任务

> 生成符合事实与合规规则的房源描述并逐项校验

正式产物：房源描述修订对照

模型负责语义改写；面积、租金、单位折算与合规等级由程序先算，模型不得改写。无模型、超时、非法输出、门禁不过时保留失败状态，不伪造成功。

## 硬事实与来源

违禁词/必填项/面积单位 规则核对。样例为合成数据，仅用于契约测试，不代表真实房源库；正式使用须标注地区、生效日期、版本和来源。

## 快速开始

```bash
python -m venv .venv
. .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# 只做输入校验，写出 model_pending 草稿
python -m listing_compliance intake --input examples/listing-compliance-case.json --out draft.json

# 跑完整闭环：调运行时模型 → 20 项门禁 → 落库
export LLM_BASE_URL=http://127.0.0.1:8000/v1
export LLM_API_KEY=synthetic-key
export LLM_MODEL=synthetic-model
# 兼容旧变量：LISTING_COMPLIANCE_MODEL_BASE_URL / _API_KEY / _NAME
python -m listing_compliance run --input examples/listing-compliance-case.json

uvicorn listing_compliance.iface.web:app --reload
```

- CLI 8 命令：`intake` / `run` / `show` / `export` / `revise` / `confirm` / `history` / `doctor`；输入无效退出码 2、模型问题 3、门禁或改稿被拒 4、找不到对象 5。
- Web 11 端点：`GET /`、`POST /intake`、`POST /reports`、`GET /reports`、`GET /reports/{id}`、`GET /reports/{id}/page`、`GET /reports/{id}/sheet`、`POST /reports/{id}/edits`、`POST /reports/{id}/confirm`、`POST /sample`、`GET /healthz`。
- 每次生成有 `report_id`（`LC-` 前缀）；改稿升版本，确认后再改直接拒绝。
- 落库保存原始 case、草稿、模型原稿、模型稿、门禁、计划、逐字段编辑日志与摘要；确认时从可信对象重建并逐工具重放，Web/CLI 共用同一验真。
- BYOK 每次逐字段解析 `LLM_*` / 旧变量并回显来源；空 Key 不发 `Authorization`，清除只清应用 Key。

## 输入样例

`examples/listing-compliance-case.json` 为合成契约样例，结构包含 `case_id`、`title`、`context`、`facts`、`sources`。样例故意埋了 7 条待修订：3 处违禁词、2 项必填缺失、1 处单位问题、1 处面积与登记不符，得出阻断 4 条、合规等级 C。请勿把它当作真实业务记录。

## 目录

```text
listing_compliance/
  domain/       spec 常量 / facts 规则核对 / model 运行时客户端 / gate 20 项门禁
                render 成稿 / store SQLite / engine 编排与确认
  iface/        Typer CLI / FastAPI Web
  templates/    首页与单据页
examples/       合成输入
scripts/        合成 HTTP 证据脚本
docs/           商用标准、AI 能力边界、构建状态
tests/          契约 + 规则 + 模型 + 门禁 + 流程
```

## 开发边界

- Python 3.10+；依赖用途与运行/开发区分见 `pyproject.toml`。
- 不在仓库内提交真实 Key；`.env.example` 仅列变量名。
- CI 用合成 OpenAI 兼容 HTTP 端点跑通真实模型路径，真实模型效果另行记录。
- 商用标准全文见 `docs/PRODUCT_STANDARD.md`，能力边界见 `docs/AI_CAPABILITIES.md`。

## 作者

Alistair Monroe · GitHub @wushiyi105-jpg · ValterRandy@outlook.com
