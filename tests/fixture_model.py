"""Deterministic, gate-passing model output derived from program facts."""
from __future__ import annotations

from typing import Any

REPLACEMENTS = {
    "顶级": "房屋维护状况良好，居住体验以现场看房为准",
    "唯一": "本房源为同小区在租房源之一",
    "最好": "采光与通风条件以现场查看为准",
    "保证入学": "周边学校以教育部门当年公布的招生范围为准",
    "学区房": "房屋所属片区以教育部门当年公布的信息为准",
    "升值": "价格走势以市场公开信息为准，不作收益预期",
    "投资回报": "租金与费用以合同约定为准，不作收益预期",
    "押金不退": "押金退还条件以合同约定与法律规定为准",
    "零佣金": "服务费用以合同列明的收费项目为准",
}


def _field_text(field: str, listing: dict[str, Any], anchors: dict[str, Any]) -> str:
    mapping = {
        "area": f"建筑面积 {anchors['area_text']} 平方米，以产权材料登记为准",
        "layout": f"户型为 {anchors['layout']}，房间与厅的分布以现场查看为准",
        "rent_monthly": f"月租 {anchors['rent_text']} 元，费用明细以合同约定为准",
        "payment": f"押付方式为 {anchors['payment']}，具体条款以书面合同为准",
        "floor": f"楼层为 {anchors['floor']} 层，电梯与楼道状况以现场查看为准",
        "orientation": f"主要采光面朝{anchors['orientation']}，通风情况以现场查看为准",
        "visit": "看房方式：提前一天预约，经纪人陪同到场看房",
    }
    return mapping.get(field, f"{field} 以登记事实为准")


def _description(listing: dict[str, Any], anchors: dict[str, Any]) -> str:
    return (
        f"{listing['district']}{listing['community']}，{anchors['layout']}，"
        f"建筑面积 {anchors['area_text']} 平方米，{listing['decoration']}，"
        f"位于 {anchors['floor']} 层，主要采光面朝{anchors['orientation']}。"
        f"月租 {anchors['rent_text']} 元，{anchors['payment']}，"
        f"可入住日期为 {listing['available_from']}，由{listing['agency_record']}的经纪人维护。"
        "看房需提前一天预约，由经纪人陪同到场，房屋状况与面积以现场查看和产权材料为准。"
        "描述只列示可核对的登记信息，不对入学资格、价格走势或收益预期作任何承诺；"
        "租赁合同、押金条款与各项费用以双方签署的书面合同为准，签约前请逐条阅读并留存原件。"
    )


def valid_output(facts: dict[str, Any]) -> dict[str, Any]:
    listing = facts["listing"]
    anchors = facts["anchors"]
    counts = facts["counts"]
    level = facts["level"]
    summary = (
        f"房源编号 {anchors['listing_id']} 的合规核对已完成，合规等级 {level['code']}，"
        f"待修订 {counts['items']} 项，阻断 {counts['blocking']} 条。"
        f"程序按违禁词、必填项、面积单位与登记事实四类规则核对，登记面积折合 "
        f"{anchors['area_text']} 平方米，月租 {anchors['rent_text']} 元。"
        "本次改写只调整表述与信息完整度，面积、租金、单位折算与合规等级均按程序结果照抄；"
        "描述是否可发布由人工复核决定，程序与模型都不替代发布审批。"
    )
    revisions: list[dict[str, Any]] = []
    for item in facts["items"]:
        kind = item["kind"]
        if kind == "BANNED_WORD":
            after = REPLACEMENTS.get(item["before"], "删除该表述并改为可核对的客观信息")
        elif kind == "MISSING_FIELD":
            after = _field_text(item["field"], listing, anchors)
        elif kind == "UNIT":
            after = (
                f"建筑面积 {anchors['area_text']} 平方米"
                f"（按 1 {listing['area_unit']}={listing['area_factor']} 平方米折算）"
            )
        else:
            if item["field"] == "rent_monthly":
                after = f"月租改为登记值 {anchors['rent_text']} 元"
            else:
                after = f"建筑面积改为登记值 {anchors['area_text']} 平方米"
        revisions.append(
            {
                "item_id": item["item_id"],
                "before": item["before"],
                "after": after,
                "rule": item["rule"],
                "note": (
                    f"{item['item_id']} 按 {item['rule']} 改写，"
                    "原文不合规表述已替换为可核对的客观信息"
                ),
            }
        )
    first_ids = [item["item_id"] for item in facts["items"]]
    checks = [
        f"核对 {anchors['listing_id']} 的产权与面积登记 2 份原件，确认平方米数一致",
        f"核对 {first_ids[0]} 等 {len(first_ids)} 条改写与原文的对应关系，逐条留痕",
        "核对押付与押金条款 3 条，确认与合同模板逐条一致后再发布",
    ]
    risks = [
        "登记面积由非平方米单位折算而来，与产权材料的平方米数可能存在小数级差异，须以产权登记为准",
        "描述不得用于承诺入学资格、价格走势或收益预期，实际条件以合同与主管部门口径为准",
        "改写后仍需二次扫描违禁词，避免出现新的最高级表述或承诺类话术",
    ]
    return {
        "summary": summary,
        "description": _description(listing, anchors),
        "revisions": revisions,
        "checks": checks,
        "risks": risks,
    }
