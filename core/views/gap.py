"""差距项：清单、整改维护、复核关闭、手工补录。"""
from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from ..models import Assessment, AssessItem, Evidence, Gap, OrgUnit
from ..permissions import assessor_required, reviewer_required
from ..services import gaps as gap_service
from ..services.numbering import next_gap_no
from .overview import current_assessment, visible_assessments

ALL_TASKS = "all"


def _scope(request, model_qs):
    """按右上角当前任务收敛查询集（V3.20）。

    返回 ``(qs, task, task_id)``：``?assessment=all`` 表示显式看全部任务；
    其余情况（含未传参）一律落到会话里的当前任务，传了不可见或不存在的 id 也回落到当前任务。
    """
    raw = request.GET.get("assessment")
    if raw == ALL_TASKS:
        return model_qs, None, ALL_TASKS
    task = None
    if raw and str(raw).isdigit():  # 非数字 id 一律视为无效，回落当前任务
        task = visible_assessments(request.user).filter(pk=raw).first()
    if task is None:
        task = current_assessment(request)
    qs = model_qs.filter(assessment=task) if task is not None else model_qs.none()
    # 统一成字符串，模板里与 ``a.pk|stringformat:"s"`` 比较才能命中选中态
    return qs, task, (str(task.pk) if task is not None else "")


@assessor_required
def gap_list(request):
    status = request.GET.get("status") or ""
    risk = request.GET.get("risk") or ""
    q = (request.GET.get("q") or "").strip()
    base, task, assessment_id = _scope(
        request, Gap.objects.select_related("assessment", "assess_item__item", "owner_unit")
    )
    open_count = base.exclude(status__in=["verified", "waived"]).count()
    qs = base
    if status == "open":
        qs = qs.exclude(status__in=["verified", "waived"])
    elif status:
        qs = qs.filter(status=status)
    if risk:
        qs = qs.filter(risk_level=risk)
    if q:
        qs = qs.filter(Q(gap_no__icontains=q) | Q(description__icontains=q)
                       | Q(assess_item__item__code__icontains=q))
    return render(request, "gap_list.html", {
        "rows": qs.order_by("risk_level", "gap_no")[:400],
        "assessments": visible_assessments(request.user).order_by("-created_at"),
        "assessment_id": assessment_id, "task": task, "show_all": assessment_id == ALL_TASKS,
        "status": status, "risk": risk, "q": q,
        "open_count": open_count,
        "total_count": base.count(),
    })


@assessor_required
def gap_detail(request, pk):
    obj = get_object_or_404(
        Gap.objects.select_related("assessment", "assess_item__item", "owner_unit"), pk=pk
    )
    if request.method == "POST":
        obj.description = (request.POST.get("description") or "").strip()
        obj.suggestion = (request.POST.get("suggestion") or "").strip()
        obj.owner_name = (request.POST.get("owner_name") or "").strip()
        obj.owner_unit_id = request.POST.get("owner_unit") or None
        obj.plan_date = request.POST.get("plan_date") or None
        new_status = request.POST.get("status") or obj.status
        if new_status in ("verified", "waived") and not request.user.is_reviewer:
            messages.error(request, "关闭差距须由复核员操作")
        else:
            if new_status == "waived" and not (request.POST.get("waive_reason") or "").strip():
                messages.error(request, "标记不整改必须填写理由")
            else:
                obj.status = new_status
                obj.waive_reason = (request.POST.get("waive_reason") or "").strip()[:300]
                close_id = request.POST.get("close_evidence") or None
                if close_id and not obj.assessment.evidences.filter(pk=close_id).exists():
                    messages.error(request, "整改佐证必须选择本测评任务下的证据")
                else:
                    obj.close_evidence_id = close_id
                    if new_status in ("verified", "waived"):
                        gap_service.close_gap(obj, request.user, status=new_status,
                                              note=obj.waive_reason)
                    obj.save()
                    messages.success(request, "差距已保存")
                    return redirect("gap_detail", pk=obj.pk)
    return render(request, "gap_detail.html", {
        "obj": obj,
        "units": OrgUnit.objects.filter(is_deleted=False).order_by("name"),
        "evidences": Evidence.objects.filter(assessment=obj.assessment, status="active"),
    })


@reviewer_required
def gap_close(request, pk):
    obj = get_object_or_404(Gap, pk=pk)
    if request.method == "POST":
        gap_service.close_gap(obj, request.user, status="verified",
                              note=(request.POST.get("note") or ""))
        messages.success(request, f"{obj.gap_no} 已复核关闭")
    return redirect("gap_detail", pk=obj.pk)


@assessor_required
def gap_add(request):
    assessment_id = request.GET.get("assessment") or ""
    row_id = request.GET.get("row") or ""
    if assessment_id == ALL_TASKS:  # 「全部任务」视图下补录：落到当前任务
        assessment_id = ""
    if assessment_id:
        assessment = visible_assessments(request.user).filter(pk=assessment_id).first()
        if assessment is None:
            assessment = current_assessment(request)
    else:
        assessment = current_assessment(request)
    if request.method == "POST":
        assessment = get_object_or_404(Assessment, pk=request.POST.get("assessment"))
        row = get_object_or_404(assessment.rows.select_related("item"), pk=request.POST.get("assess_item"))
        if Gap.objects.filter(assessment=assessment, assess_item=row, source="manual").exists():
            messages.warning(request, "该测评项已有手工差距，请直接编辑")
        else:
            Gap.objects.create(
                gap_no=next_gap_no(assessment),
                assessment=assessment, assess_item=row, source="manual",
                risk_level=request.POST.get("risk_level") or "medium",
                description=(request.POST.get("description") or "").strip(),
                suggestion=(request.POST.get("suggestion") or "").strip(),
                owner_name=(request.POST.get("owner_name") or "").strip(),
                plan_date=request.POST.get("plan_date") or None,
                owner_unit=assessment.system.unit,
            )
            messages.success(request, "手工差距已新增")
        return redirect("gap_list")
    rows = assessment.rows.select_related("item").order_by("item__code") if assessment else []
    return render(request, "gap_form.html", {
        "assessments": visible_assessments(request.user).order_by("-created_at"),
        "assessment": assessment, "rows": rows, "row_id": row_id,
    })
