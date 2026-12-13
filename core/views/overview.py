"""测评概况与登记填报（V3.12 / V3.13）。

测评概况以「会话级当前任务」为上下文：右上角切换任务即写 session，
之后进入测评概况都展示该任务的详情页。运维中心的页面在 ``views/ops.py``。
"""
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from ..models import Assessment
from ..permissions import assessor_required
from .assess import assessment_detail

SESSION_KEY = "current_assessment_id"


def visible_assessments(user):
    """当前用户可见的测评任务：管理员全部，其余按任务成员授权。"""
    qs = Assessment.objects.select_related("system", "system__unit")
    if getattr(user, "is_superuser", False) or getattr(user, "role", "") == "admin":
        return qs
    return qs.filter(members__user=user).distinct()


def current_assessment(request):
    """取会话中的当前任务；未设置或已不可见时回落到最近创建的一个。"""
    qs = visible_assessments(request.user).order_by("-created_at")
    pk = request.session.get(SESSION_KEY)
    obj = qs.filter(pk=pk).first() if pk else None
    if obj is None:
        obj = qs.first()
        if obj is not None:
            request.session[SESSION_KEY] = obj.pk
    return obj


@assessor_required
def assessment_overview(request):
    obj = current_assessment(request)
    if obj is None:
        return render(request, "assessment_overview_empty.html")
    return assessment_detail(request, obj.pk)


@assessor_required
@require_POST
def assessment_switch(request):
    pk = request.POST.get("assessment") or ""
    nxt = request.POST.get("next") or ""
    safe_next = nxt if nxt.startswith("/") and not nxt.startswith("//") else ""
    if not pk:  # 选中占位项「— 选择测评任务 —」：保持当前任务不变，原页返回
        return redirect(safe_next or "assessment_overview")
    obj = visible_assessments(request.user).filter(pk=pk).first()
    if obj is None:
        return redirect("assessment_overview")
    request.session[SESSION_KEY] = obj.pk
    return redirect(safe_next or "assessment_overview")


@assessor_required
def assessment_register(request):
    """登记填报（V3.13）：只显示右上角选中的测评任务，点「填报」进入逐项填报。"""
    from .assess import task_row

    obj = current_assessment(request)
    return render(request, "assessment_register.html", {
        "a": obj,
        "row": task_row(obj) if obj is not None else None,
    })
