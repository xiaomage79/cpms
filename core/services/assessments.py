"""测评任务：生成、清单生成、判定保存。"""
from django.db import transaction
from django.utils import timezone

from ..models import (
    Assessment, AssessItem, Class, Item, ItemLog, StdVersion,
)
from . import gaps as gap_service
from .numbering import next_assessment_code

# 关键留痕字段
TRACKED_FIELDS = ("result", "measure_text", "is_applicable", "review_state")


@transaction.atomic
def create_assessment(*, system, level, assess_type, created_by,
                      agency="", start_date=None, end_date=None,
                      std_version=None, extension_types=None,
                      override_reason="", generate=True):
    """建任务并按「等级 + 扩展类型」生成测评项清单。"""
    std_version = std_version or StdVersion.objects.filter(is_current=True).first()
    if std_version is None:
        raise ValueError("缺少当前标准版本，请先执行 initdata")
    if extension_types is None:
        extension_types = system.extension_types or ""

    assessment = Assessment.objects.create(
        code=next_assessment_code(),
        system=system,
        std_version=std_version,
        level=level,
        level_override_reason=override_reason,
        extension_types=extension_types,
        assess_type=assess_type,
        agency=agency,
        start_date=start_date,
        end_date=end_date,
        created_by=created_by,
        status="draft",
    )
    if generate:
        count = generate_items(assessment)
        assessment.total_items = count
        assessment.save(update_fields=["total_items"])
    return assessment


@transaction.atomic
def generate_items(assessment: Assessment) -> int:
    """幂等生成清单：已存在的测评项跳过，重复执行不产生重复行。"""
    exts = [x for x in (assessment.extension_types or "").split(",") if x]
    qs = Item.objects.filter(std_version=assessment.std_version, is_active=True)
    level_key = str(assessment.level)
    rows = []
    existing_item_ids = set(
        assessment.rows.values_list("item_id", flat=True)
    )
    for item in qs.select_related("sec_class"):
        levels = [x.strip() for x in (item.levels or "").split(",") if x.strip()]
        if level_key not in levels:
            continue
        if item.ext_type != "general" and item.ext_type not in exts:
            continue
        if item.id in existing_item_ids:
            continue
        rows.append(AssessItem(
            assessment=assessment,
            item=item,
            sec_class=item.sec_class,
            control_id=item.control_id,
            review_state="draft",
        ))
    AssessItem.objects.bulk_create(rows, batch_size=200)
    return assessment.rows.count()


def save_row(row: AssessItem, *, data: dict, user) -> tuple[AssessItem, list]:
    """保存填报，写留痕，同步差距。返回 (row, 变更字段列表)。"""
    changes = []
    old = {f: getattr(row, f) for f in TRACKED_FIELDS}

    row.measure_text = (data.get("measure_text") or "").strip()
    row.evidence_desc = (data.get("evidence_desc") or "").strip()
    row.gap_desc = (data.get("gap_desc") or "").strip()
    row.rectify_suggestion = (data.get("rectify_suggestion") or "").strip()
    row.is_applicable = bool(data.get("is_applicable", True))
    row.na_reason = (data.get("na_reason") or "").strip()
    row.result = (data.get("result") or "").strip()

    if not row.is_applicable:
        row.result = "na"
        row.score = None
    elif row.result == "na":
        row.is_applicable = False
    elif row.result in ("conform", "partial", "nonconform"):
        row.score = {"conform": 1, "partial": 0.5, "nonconform": 0}[row.result]
    else:
        row.score = None

    if row.result and row.review_state in ("draft", "returned"):
        row.review_state = "draft"
    row.filled_by = user
    row.filled_at = timezone.now()

    row.save()

    for f in TRACKED_FIELDS:
        new_val = getattr(row, f)
        if str(old[f]) != str(new_val):
            changes.append(f)
            ItemLog.objects.create(
                assess_item=row,
                field=f,
                old_value=str(old[f])[:2000],
                new_value=str(new_val)[:2000],
                operator=user,
            )

    gap_service.sync_gap(row, user)
    return row, changes


def progress(assessment: Assessment) -> dict:
    total = assessment.rows.count()
    judged = assessment.rows.exclude(result="").count()
    return {
        "total": total,
        "judged": judged,
        "percent": round(judged / total * 100, 1) if total else 0,
    }
