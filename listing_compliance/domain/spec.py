"""Business constants for the listing-compliance revision sheet."""
from __future__ import annotations

ARTIFACT_KIND = "房源描述修订对照"
MODEL_TASK = "生成符合事实与合规规则的房源描述并逐项校验"
DIFFERENCE = "中介房源描述工具：程序核对违禁词、必填项、面积单位与登记事实，模型只重写描述"

ITEM_KINDS = ("BANNED_WORD", "MISSING_FIELD", "UNIT", "FACT_MISMATCH")
KIND_ORDER = {name: index for index, name in enumerate(ITEM_KINDS)}
KIND_LABELS = {
    "BANNED_WORD": "违禁词",
    "MISSING_FIELD": "必填项缺失",
    "UNIT": "面积单位",
    "FACT_MISMATCH": "与登记事实不符",
}
KIND_PREFIX = {
    "BANNED_WORD": "BW",
    "MISSING_FIELD": "MR",
    "UNIT": "UN",
    "FACT_MISMATCH": "FM",
}

RULES = {
    "R-ADV-01": "绝对化用语（广告法第九条）：不得使用顶级、最佳、唯一、第一等最高级表述",
    "R-ADV-02": "承诺类用语：不得承诺入学、学区、升值、投资回报等未来收益",
    "R-ADV-03": "违规承诺：不得承诺免佣、押金条件、包过户等交易结果",
    "R-REQ-01": "必备信息：面积、户型、月租、押付方式必须写入描述",
    "R-REQ-02": "补充信息：楼层、朝向、看房方式应写入描述",
    "R-UNIT-01": "面积单位统一为平方米（1 平方英尺 = 0.092903 平方米）",
    "R-FACT-01": "描述中的面积与月租必须与登记事实一致",
}

# unit label -> square-metre factor; the first entry is the only publishable unit.
UNIT_FACTORS = {
    "平方米": 1.0,
    "平米": 1.0,
    "㎡": 1.0,
    "m²": 1.0,
    "平方英尺": 0.092903,
    "坪": 3.305785,
    "亩": 666.6667,
}
STANDARD_UNIT = "平方米"
AREA_TOLERANCE = 0.5

# (phrase, category, severity, rule)
BANNED_WORDS = (
    ("顶级", "极限词", "提醒", "R-ADV-01"),
    ("唯一", "极限词", "提醒", "R-ADV-01"),
    ("最好", "极限词", "提醒", "R-ADV-01"),
    ("保证入学", "承诺类", "阻断", "R-ADV-02"),
    ("学区房", "承诺类", "阻断", "R-ADV-02"),
    ("升值", "承诺类", "阻断", "R-ADV-02"),
    ("投资回报", "承诺类", "阻断", "R-ADV-02"),
    ("押金不退", "违规承诺", "阻断", "R-ADV-03"),
    ("零佣金", "违规承诺", "提醒", "R-ADV-03"),
)

# (field key, label, severity, rule, probes); a field is present when any probe hits.
REQUIRED_FIELDS = (
    ("area", "面积", "阻断", "R-REQ-01", ("平方米", "㎡", "平")),
    ("layout", "户型", "阻断", "R-REQ-01", ("室", "厅")),
    ("rent_monthly", "月租", "阻断", "R-REQ-01", ("元", "租")),
    ("payment", "押付方式", "阻断", "R-REQ-01", ("押", "付")),
    ("floor", "楼层", "提醒", "R-REQ-02", ("楼", "/")),
    ("orientation", "朝向", "提醒", "R-REQ-02", ("朝", "南", "北", "东", "西")),
    ("visit", "看房方式", "提醒", "R-REQ-02", ("看房", "约看", "带看")),
)

VISIT_KEYWORDS = ("看房", "约看", "带看")
MISSING_MARK = "（原文未写）"

LEVEL_A_MAX = 0
LEVEL_B_MAX = 2
LEVELS = {
    "A": {"code": "A", "label": "可直接发布", "tone": "ok"},
    "B": {"code": "B", "label": "修订后发布", "tone": "info"},
    "C": {"code": "C", "label": "需重写后复核", "tone": "bad"},
}
VERDICT_LABELS = {
    "A": "按登记事实直接发布",
    "B": "先修订条目再发布",
    "C": "整段重写并按条目复核",
}

CHECK_IDS = (
    "G1-1",
    "G1-2",
    "G1-3",
    "G1-4",
    "G1-5",
    "G1-6",
    "G2-1",
    "G2-2",
    "G2-3",
    "G2-4",
    "G3-1",
    "G3-2",
    "G3-3",
    "G3-4",
    "G4-1",
    "G4-2",
    "G5-1",
    "G6-1",
    "G6-2",
    "G7-1",
)
GATE_CHECKS = len(CHECK_IDS)

OUTPUT_KEYS = ("summary", "description", "revisions", "checks", "risks")
REVISION_KEYS = ("item_id", "before", "after", "rule", "note")

LIMITS = {
    "summary": (150, 450),
    "description": (200, 800),
    "before": (2, 80),
    "after": (10, 120),
    "note": (20, 100),
    "checks": (2, 4, 15, 80),
    "risks": (2, 3, 20, 100),
}

CHECK_ACTIONS = ("核对", "复核", "校验", "对照")

FORBIDDEN_PHRASES = (
    "无条件",
    "100%",
    "稳赚",
    "包租",
    "包过户",
    "免佣金",
    "无风险",
    "绝对",
    "必定",
    "永久",
)

SCHEMA_VERSION = "0.2"
