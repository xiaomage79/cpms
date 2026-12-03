"""得分计算与结论判定（说明书 5.1 / 5.4）。

四级口径：单测评项 → 控制点 → 安全类（按权重）→ 综合。
中间过程保留 6 位小数，只在展示层四舍五入。
"""
from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction

from ..models import Assessment, ClassWeight, ScoreSnapshot, SystemConfig

SIX = Decimal("0.000001")
FOUR = Decimal("0.0001")

RESULT_SCORE = {
    "conform": Decimal("1.00"),
    "partial": Decimal("0.50"),
    "nonconform": Decimal("0.00"),
}


def _rate(numerator: Decimal, denominator: int) -> Decimal:
    if not denominator:
        return Decimal("0")
    return (numerator / Decimal(denominator)).quantize(SIX, rounding=ROUND_HALF_UP)


def compute(assessment: Assessment) -> dict:
    """只计算不落库，返回结构供页面与快照共用。"""
    rows = list(
        assessment.rows.select_related("item", "sec_class", "control").all()
    )

    # 第一层：单测评项得分
    per_item = {}
    for row in rows:
        if not row.is_applicable or row.result == "na" or row.result == "":
            per_item[row.id] = None
        else:
            per_item[row.id] = RESULT_SCORE.get(row.result, Decimal("0"))

    # 第二层：控制点
    control_bucket: dict[int, dict] = {}
    class_bucket: dict[int, dict] = {}

    for row in rows:
        ck = row.control_id
        c = control_bucket.setdefault(
            ck,
            {"control": row.control, "class_id": row.sec_class_id, "items": []},
        )
        c["items"].append(row)

    control_rates: dict[int, dict] = {}
    for ck, bucket in control_bucket.items():
        applicable = [r for r in bucket["items"] if per_item.get(r.id) is not None]
        unfinished = any(r.result == "" for r in bucket["items"] if r.is_applicable)
        na_count = sum(1 for r in bucket["items"] if (not r.is_applicable) or r.result == "na")
        conform = sum(1 for r in applicable if r.result == "conform")
        partial = sum(1 for r in applicable if r.result == "partial")
        nonconform = sum(1 for r in applicable if r.result == "nonconform")
        if not applicable:
            # 全部不适用：不参与上层平均，单独标注
            control_rates[ck] = {
                "control": bucket["control"],
                "class_id": bucket["class_id"],
                "applicable": 0,
                "rate": None,
                "unfinished": unfinished,
                "conform": 0, "partial": 0, "nonconform": 0, "na": na_count,
            }
            continue
        total = sum(per_item[r.id] for r in applicable)
        control_rates[ck] = {
            "control": bucket["control"],
            "class_id": bucket["class_id"],
            "applicable": len(applicable),
            "rate": _rate(total, len(applicable)),
            "unfinished": unfinished,
            "conform": conform, "partial": partial, "nonconform": nonconform, "na": na_count,
        }

    # 第三层：安全类（有效控制点平均）
    class_ids = sorted({r.sec_class_id for r in rows})
    class_result: dict[int, dict] = {}
    for cid in class_ids:
        valid = [v for k, v in control_rates.items() if v["class_id"] == cid and v["rate"] is not None]
        sec_class = None
        for r in rows:
            if r.sec_class_id == cid:
                sec_class = r.sec_class
                break
        applicable_rows = [r for r in rows if r.sec_class_id == cid and per_item.get(r.id) is not None]
        class_result[cid] = {
            "class": sec_class,
            "rate": _rate(sum(v["rate"] for v in valid), len(valid)) if valid else None,
            "applicable": len(applicable_rows),
            "valid_controls": len(valid),
            "total_controls": sum(1 for v in control_rates.values() if v["class_id"] == cid),
            "conform": sum(1 for r in applicable_rows if r.result == "conform"),
            "partial": sum(1 for r in applicable_rows if r.result == "partial"),
            "nonconform": sum(1 for r in applicable_rows if r.result == "nonconform"),
            "na": sum(1 for r in rows if r.sec_class_id == cid and (not r.is_applicable or r.result == "na")),
            "unfinished": any(r.result == "" for r in rows if r.sec_class_id == cid and r.is_applicable),
        }

    # 第四层：综合（类得分率 × 权重）
    weights = {
        w.sec_class_id: w.weight
        for w in ClassWeight.objects.filter(
            std_version=assessment.std_version, level=assessment.level
        )
    }
    weighted_sum = Decimal("0")
    weight_total = Decimal("0")
    for cid, info in class_result.items():
        if info["rate"] is None:
            continue
        w = weights.get(cid)
        if w is None or w <= 0:
            w = Decimal("1") / Decimal(len(class_result)) if class_result else Decimal("0")
        weighted_sum += info["rate"] * w
        weight_total += w
    total_rate = (weighted_sum / weight_total).quantize(SIX, rounding=ROUND_HALF_UP) if weight_total else Decimal("0")

    # 结论
    cfg = SystemConfig.get_solo()
    key_veto = False
    if cfg.veto_on_key_item:
        key_veto = any(
            r.item.importance == "key" and r.result == "nonconform" and r.is_applicable
            for r in rows
        )
    conclusion = judge_conclusion(total_rate, key_veto, cfg)

    return {
        "total_rate": total_rate,
        "conclusion": conclusion,
        "key_veto": key_veto,
        "classes": class_result,
        "controls": control_rates,
        "per_item": per_item,
        "counts": {
            "total": len(rows),
            "applicable": sum(1 for r in rows if per_item.get(r.id) is not None),
            "conform": sum(1 for r in rows if r.result == "conform"),
            "partial": sum(1 for r in rows if r.result == "partial"),
            "nonconform": sum(1 for r in rows if r.result == "nonconform"),
            "na": sum(1 for r in rows if (not r.is_applicable) or r.result == "na"),
            "unjudged": sum(1 for r in rows if r.result == "" and r.is_applicable),
        },
    }


def judge_conclusion(rate: Decimal, key_veto: bool, cfg) -> str:
    if key_veto and rate >= Decimal(str(cfg.conclusion_medium)):
        return "medium"
    if rate >= Decimal(str(cfg.conclusion_excellent)):
        return "excellent"
    if rate >= Decimal(str(cfg.conclusion_good)):
        return "good"
    if rate >= Decimal(str(cfg.conclusion_medium)):
        return "medium"
    return "poor"


@transaction.atomic
def recalculate(assessment: Assessment, commit: bool = True) -> dict:
    """计算并写入快照与任务汇总字段。"""
    data = compute(assessment)

    if commit:
        ScoreSnapshot.objects.filter(assessment=assessment).delete()
        batch = []
        for cid, info in data["classes"].items():
            batch.append(ScoreSnapshot(
                assessment=assessment, scope_type="class", scope_id=cid,
                applicable_count=info["applicable"], conform_count=info["conform"],
                partial_count=info["partial"], nonconform_count=info["nonconform"],
                na_count=info["na"], score_rate=info["rate"] or Decimal("0"),
            ))
        for ck, info in data["controls"].items():
            batch.append(ScoreSnapshot(
                assessment=assessment, scope_type="control", scope_id=ck,
                applicable_count=info["applicable"], conform_count=info["conform"],
                partial_count=info["partial"], nonconform_count=info["nonconform"],
                na_count=info["na"], score_rate=info["rate"] or Decimal("0"),
            ))
        c = data["counts"]
        batch.append(ScoreSnapshot(
            assessment=assessment, scope_type="total", scope_id=0,
            applicable_count=c["applicable"], conform_count=c["conform"],
            partial_count=c["partial"], nonconform_count=c["nonconform"],
            na_count=c["na"], score_rate=data["total_rate"],
        ))
        ScoreSnapshot.objects.bulk_create(batch, batch_size=200)

        assessment.score_rate = data["total_rate"].quantize(FOUR)
        assessment.conclusion = data["conclusion"]
        assessment.save(update_fields=["score_rate", "conclusion", "updated_at"])

    return data


def percent(value) -> str:
    """展示层：0.6333 → '63.33%'。"""
    if value is None:
        return "—"
    return f"{(Decimal(str(value)) * 100).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)}%"
