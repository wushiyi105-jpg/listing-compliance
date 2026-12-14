"""Markdown rendering for the listing-compliance revision sheet."""
from __future__ import annotations

from typing import Any


def _listing_table(facts: dict[str, Any]) -> list[str]:
    listing = facts["listing"]
    rows = [
        "| 字段 | 登记值 | 说明 |",
        "| --- | --- | --- |",
        f"| 房源编号 | {listing['listing_id']} | {listing['district']} {listing['community']} |",
        f"| 户型 | {listing['layout']} | {listing['decoration']} |",
        (
            f"| 面积 | {listing['area_value']:g} {listing['area_unit']} | "
            f"折算 {listing['area_sqm']} 平方米（1 {listing['area_unit']}="
            f"{listing['area_factor']} 平方米） |"
        ),
        f"| 月租 | {listing['rent_monthly']:g} 元 | {listing['payment']} |",
        f"| 楼层 | {listing['floor']} | 朝向 {listing['orientation']} |",
        f"| 可入住日 | {listing['available_from']} | {listing['agency_record']} |",
    ]
    return rows


def _item_table(facts: dict[str, Any]) -> list[str]:
    rows = [
        "| 条目 | 类型 | 严重度 | 规则 | 原文片段 | 说明 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in facts["items"]:
        rows.append(
            f"| {item['item_id']} | {item['kind_label']} | {item['severity']} "
            f"| {item['rule']} | {item['before']} | {item['detail']} |"
        )
    return rows


def _provenance(meta: dict[str, Any] | None) -> list[str]:
    if not meta:
        return []
    lines = ["## 0. 版本与来源", ""]
    lines.append(f"- 阶段：{meta.get('stage', 'unknown')}")
    lines.append(f"- 是否人工编辑：{'是' if meta.get('edited') else '否'}")
    for label, key in (
        ("原模型稿", "original_output_sha256"),
        ("模型稿", "model_output_sha256"),
        ("计划", "plan_sha256"),
        ("成稿", "final_sha256"),
    ):
        value = meta.get(key)
        if value:
            lines.append(f"- {label}摘要：`{value}`")
    lines.append("")
    log = meta.get("edit_log") or []
    if log:
        lines.extend(["### 人工编辑记录", ""])
        for index, item in enumerate(log, start=1):
            fields = "/".join(item.get("fields", []))
            lines.append(
                f"- 第 {index} 次（{item.get('at', '')}）：{fields}；"
                f"前稿 `{item.get('before_sha256', '')[:16]}` → "
                f"后稿 `{item.get('after_sha256', '')[:16]}`"
            )
        lines.append("")
    return lines


def render_markdown(
    case: dict[str, Any],
    facts: dict[str, Any],
    output: dict[str, Any],
    meta: dict[str, Any] | None = None,
) -> str:
    lines: list[str] = []
    listing = facts["listing"]
    counts = facts["counts"]
    level = facts["level"]
    lines.append(f"# {case['title']} · 房源描述修订对照")
    lines.append("")
    lines.append(f"- 单据编号：{case.get('report_id', '未分配')}")
    lines.append(f"- 核对基准日：{facts['as_of']}")
    lines.append(
        f"- 房源：{listing['listing_id']} / {listing['district']} {listing['community']} "
        f"/ {listing['layout']} / {listing['area_sqm']} 平方米"
    )
    lines.append(
        f"- 合规等级：{level['code']} {level['label']}，待修订 {counts['items']} 项"
        f"（阻断 {counts['blocking']} 条 / 提醒 {counts['reminders']} 条）"
    )
    lines.append("")
    lines.extend(_provenance(meta))
    lines.append("## 1. 房源登记事实与面积折算")
    lines.append("")
    lines.extend(_listing_table(facts))
    lines.append("")
    lines.append(
        "面积单位与数值由程序按上表折算，模型只能引用折算结果，不得自行换算或改数。"
    )
    lines.append("")
    lines.append("## 2. 规则核对结果（程序给定）")
    lines.append("")
    lines.extend(_item_table(facts))
    lines.append("")
    lines.append(
        f"违禁词 {counts['banned_hits']} 处、必填项缺失 {counts['missing_fields']} 项、"
        f"单位问题 {counts['unit_issues']} 项、事实不符 {counts['mismatches']} 项，"
        f"涉及规则 {counts['rules']} 条。"
    )
    lines.append("")
    lines.append("## 3. 合规等级与结论")
    lines.append("")
    lines.append(
        f"合规等级 {level['code']}（{level['label']}）：阻断条目 {counts['blocking']} 条，"
        f"按 0 条为 A、1-2 条为 B、3 条及以上为 C 的规则判定；处理建议：{facts['verdict']}。"
    )
    lines.append("")
    lines.append("## 4. 重写后的房源描述")
    lines.append("")
    lines.append(output["description"])
    lines.append("")
    lines.append("## 5. 修订对照")
    lines.append("")
    for index, item in enumerate(output["revisions"], start=1):
        source = next(
            (row for row in facts["items"] if row["item_id"] == item["item_id"]), None
        )
        rule_text = source["rule_text"] if source else ""
        lines.append(f"### 条目 {index} · {item['item_id']}")
        lines.append("")
        lines.append(f"- 原文：{item['before']}")
        lines.append(f"- 改写：{item['after']}")
        lines.append(f"- 规则：{item['rule']}（{rule_text}）")
        lines.append(f"- 说明：{item['note']}")
        lines.append("")
    lines.append("## 6. 发布前核对动作")
    lines.append("")
    for item in output["checks"]:
        lines.append(f"- {item}")
    lines.append("")
    lines.append("## 7. 风险与合规提示")
    lines.append("")
    for item in output["risks"]:
        lines.append(f"- {item}")
    lines.append("")
    lines.append("## 8. 来源与摘要")
    lines.append("")
    for source in case["sources"]:
        lines.append(f"- {source['name']}（版本 {source['version']}）")
    lines.append("")
    lines.append("程序摘要：")
    lines.append("")
    lines.append(
        f"房源编号 {listing['listing_id']}；合规等级 {level['code']}；"
        f"待修订 {counts['items']} 项；阻断 {counts['blocking']} 条；"
        f"折算面积 {listing['area_sqm']} 平方米；月租 {listing['rent_monthly']:g} 元。"
    )
    lines.append("")
    return "\n".join(lines)
