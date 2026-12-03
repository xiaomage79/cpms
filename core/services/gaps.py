"""差距自动生成与状态流转（说明书 5.3）。"""
from django.utils import timezone

from ..models import Gap
from .numbering import next_gap_no

# 判定 → 风险等级（按重要程度）
RISK_RULES = {
    "nonconform": {"key": "high", "important": "high", "normal": "medium"},
    "partial": {"key": "medium", "important": "medium", "normal": "low"},
}


def sync_gap(assess_item, operator=None) -> Gap | None:
    """保存判定后同步差距。符合 / 不适用不新建；已有差距转待复核，不删除。"""
    result = assess_item.result
    existing = Gap.objects.filter(
        assessment=assess_item.assessment, assess_item=assess_item, source="auto"
    ).first()

    if result not in RISK_RULES:
        # 判定改回符合/不适用：不删除差距，转「待复核」，必须由复核员确认关闭
        if existing and existing.status in ("pending", "doing", "done"):
            existing.status = "to_review"
            existing.save(update_fields=["status", "updated_at"])
        return existing

    risk = RISK_RULES[result][assess_item.item.importance]
    default_desc = assess_item.gap_desc or auto_description(assess_item)
    suggestion = assess_item.rectify_suggestion or ""

    if existing:
        changed = []
        if existing.risk_level != risk:
            existing.risk_level = risk
            changed.append("risk_level")
        # 人为改过描述就不覆盖文字
        if not existing.description:
            existing.description = default_desc
            changed.append("description")
        if not existing.suggestion and suggestion:
            existing.suggestion = suggestion
            changed.append("suggestion")
        if existing.status in ("done", "to_review"):
            existing.status = "pending"
            changed.append("status")
        if changed:
            existing.save(update_fields=changed + ["updated_at"])
        return existing

    return Gap.objects.create(
        gap_no=next_gap_no(assess_item.assessment),
        assessment=assess_item.assessment,
        assess_item=assess_item,
        source="auto",
        risk_level=risk,
        description=default_desc,
        suggestion=suggestion,
        owner_unit=assess_item.assessment.system.unit,
        status="pending",
    )


def auto_description(assess_item) -> str:
    label = "不符合" if assess_item.result == "nonconform" else "部分符合"
    return (
        f"【{assess_item.item.code}】{assess_item.item.title}：判定为{label}。"
        f"{assess_item.gap_desc or '现有措施未满足该条款要求。'}"
    )


def close_gap(gap: Gap, user, status="verified", note="") -> Gap:
    """复核关闭，必须由复核员操作（视图层已校验角色）。"""
    gap.status = status
    gap.verified_by = user
    gap.verified_at = timezone.now()
    gap.closed_at = timezone.now()
    if note:
        gap.waive_reason = note[:300]
    gap.save(update_fields=["status", "verified_by", "verified_at", "closed_at", "waive_reason", "updated_at"])
    return gap
