"""工作台首页。"""
from django.db.models import Count, Q
from django.shortcuts import render
from django.utils import timezone

from ..models import (
    Assessment, AssessItem, Evidence, Gap, GradedSystem, OrgUnit, StdVersion,
)
from ..services.scoring import percent


def dashboard(request):
    now = timezone.now()
    assessments = Assessment.objects.select_related("system", "system__unit").all()

    open_gaps = Gap.objects.exclude(status__in=["verified", "waived"])
    stats = {
        "units": OrgUnit.objects.filter(is_deleted=False).count(),
        "systems": GradedSystem.objects.filter(is_deleted=False).count(),
        "assessments": assessments.count(),
        "running": assessments.filter(status__in=["draft", "filling", "reviewing"]).count(),
        "evidences": Evidence.objects.filter(assessment__in=assessments).count(),
        "gaps_open": open_gaps.count(),
        "gaps_high": open_gaps.filter(risk_level="high").count(),
        "items_total": AssessItem.objects.count(),
        "items_judged": AssessItem.objects.exclude(result="").count(),
    }

    recent = assessments.order_by("-created_at")[:8]
    recent_rows = []
    for a in recent:
        total = a.total_items or a.rows.count()
        judged = a.rows.exclude(result="").count()
        recent_rows.append({
            "obj": a,
            "total": total,
            "judged": judged,
            "percent": round(judged / total * 100, 1) if total else 0,
            "score": percent(a.score_rate),
        })

    by_class = (
        AssessItem.objects.values("sec_class__code", "sec_class__name")
        .annotate(total=Count("id"), judged=Count("id", filter=~Q(result="")))
        .order_by("sec_class__code")
    )

    gap_risk = open_gaps.values("risk_level").annotate(n=Count("id"))
    risk_map = {g["risk_level"]: g["n"] for g in gap_risk}

    context = {
        "stats": stats,
        "recent_rows": recent_rows,
        "by_class": list(by_class),
        "risk_map": risk_map,
        "std": StdVersion.objects.filter(is_current=True).first(),
        "today": now.date(),
        "judge_percent": round(stats["items_judged"] / stats["items_total"] * 100, 1)
        if stats["items_total"] else 0,
    }
    return render(request, "dashboard.html", context)
