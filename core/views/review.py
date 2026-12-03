"""复核：逐项通过 / 退回，任务结项。"""
from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from ..models import Assessment, ItemLog
from ..permissions import reviewer_required
from ..services import scoring


@reviewer_required
def review_list(request, pk):
    a = get_object_or_404(
        Assessment.objects.select_related("system", "system__unit"), pk=pk
    )
    state = request.GET.get("state") or "submitted"
    rows = a.rows.select_related("item", "control", "sec_class", "filled_by")
    if state != "all":
        rows = rows.filter(review_state=state)
    rows = rows.order_by("item__code")
    counts = {
        "submitted": a.rows.filter(review_state="submitted").count(),
        "passed": a.rows.filter(review_state="passed").count(),
        "returned": a.rows.filter(review_state="returned").count(),
        "draft": a.rows.filter(review_state="draft").count(),
    }
    return render(request, "review_list.html", {
        "a": a, "rows": rows, "state": state, "counts": counts,
        "data": scoring.recalculate(a, commit=False),
    })


@reviewer_required
def review_row(request, pk, row_id):
    a = get_object_or_404(Assessment, pk=pk)
    row = get_object_or_404(a.rows.select_related("item"), pk=row_id)
    if request.method != "POST":
        return redirect("assessment_review", pk=a.pk)

    action = request.POST.get("action")
    note = (request.POST.get("note") or "").strip()
    if action in ("pass", "return") and row.review_state != "submitted":
        messages.error(request, f"{row.item.code} 当前状态为「{row.review_state_label}」，只有待复核项才能审")
        return redirect("assessment_review", pk=a.pk)
    if action == "pass":
        if row.filled_by_id and row.filled_by_id == request.user.pk:
            messages.error(request, "不能复核自己填报的测评项（测评与复核须分离）")
            return redirect("assessment_review", pk=a.pk)
        old = row.review_state
        row.review_state = "passed"
        row.reviewed_by = request.user
        row.reviewed_at = timezone.now()
        row.review_note = note[:500]
        row.save(update_fields=["review_state", "reviewed_by", "reviewed_at", "review_note", "updated_at"])
        ItemLog.objects.create(assess_item=row, field="review_state", old_value=old,
                               new_value="passed", operator=request.user)
        messages.success(request, f"{row.item.code} 已通过复核")
    elif action == "return":
        if not note:
            messages.error(request, "退回必须填写复核意见")
            return redirect("assessment_review", pk=a.pk)
        old = row.review_state
        row.review_state = "returned"
        row.reviewed_by = request.user
        row.reviewed_at = timezone.now()
        row.review_note = note[:500]
        row.save(update_fields=["review_state", "reviewed_by", "reviewed_at", "review_note", "updated_at"])
        ItemLog.objects.create(assess_item=row, field="review_state", old_value=old,
                               new_value="returned", operator=request.user)
        messages.success(request, f"{row.item.code} 已退回填报人")
    elif action == "finish":
        a.status = "done"
        a.save(update_fields=["status", "updated_at"])
        messages.success(request, "任务已标记为已完成")
    return redirect("assessment_review", pk=a.pk)


@reviewer_required
def finish(request, pk):
    a = get_object_or_404(Assessment, pk=pk)
    if request.method == "POST":
        data = scoring.recalculate(a)
        a.status = "done"
        a.save(update_fields=["status", "score_rate", "conclusion", "updated_at"])
        messages.success(request, f"任务已完成，综合得分率 {data['total_rate']}")
    return redirect("assessment_detail", pk=a.pk)
