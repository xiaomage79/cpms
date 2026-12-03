"""版本信息页与会话级切换。"""
from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import resolve, Resolver404

from core.models import OperationLog
from core.permissions import admin_required

from . import (
    CONFIGURED_EDITION, LABELS, SESSION_KEY, VALID_EDITIONS, can_switch,
    current_edition,
)
from .capabilities import ALWAYS_ON, PRO_ONLY, matrix
from .menu import NAV, blocked


def _switch_allowed(request):
    return CONFIGURED_EDITION == "dev" and can_switch(request.user)


@admin_required
def edition_info(request):
    """系统管理 → 版本信息：展示当前版本、能力矩阵与部署说明。"""
    # 切到基础版后，专业版数据仍在库中但入口消失，这里给出条数提示（V3.4）
    pro_data = {}
    if current_edition() != "pro" and current_edition() != "dev":
        from core.models import PolicyDoc, ProcessDef, StaffRecord
        pro_data = {
            "制度": PolicyDoc.objects.count(),
            "流程": ProcessDef.objects.count(),
            "人员材料": StaffRecord.objects.count(),
        }
    return render(request, "edition/info.html", {
        "edition": current_edition(),
        "edition_label": LABELS[current_edition()],
        "configured_label": LABELS[CONFIGURED_EDITION],
        "switch_allowed": _switch_allowed(request),
        "editions": [(k, LABELS[k], k == current_edition(), k == CONFIGURED_EDITION)
                     for k in VALID_EDITIONS],
        "cap_matrix": matrix(),
        "always_on": ALWAYS_ON,
        "pro_only": PRO_ONLY,
        "pro_data": pro_data,
        "menu_total": len(NAV),
    })


@admin_required
def edition_switch(request, code):
    """会话级切换：写 session，下一跳即生效；来源页在新版本被门禁关闭时回工作台。"""
    if not _switch_allowed(request) or code not in VALID_EDITIONS:
        raise Http404("当前部署不允许切换版本")
    request.session[SESSION_KEY] = code
    target = request.POST.get("next") or request.GET.get("next") or "/"
    if not target.startswith("/") or target.startswith("//"):
        target = "/"
    if blocked(target, code):
        target = "/"
    OperationLog.objects.create(
        user=request.user,
        username=request.user.display_name() if hasattr(request.user, "display_name") else request.user.username,
        module="系统管理", action="版本切换", target=LABELS[code],
        detail=f"会话覆盖={code}；启动配置={CONFIGURED_EDITION}",
        ip=request.META.get("REMOTE_ADDR", ""), result="成功",
    )
    messages.success(request, f"已切换到{LABELS[code]}（仅当前浏览器生效）")
    return redirect(target)


@admin_required
def edition_follow_config(request):
    """清除会话覆盖，跟随启动配置。"""
    if not _switch_allowed(request):
        raise Http404("当前部署不允许切换版本")
    request.session.pop(SESSION_KEY, None)
    messages.success(request, f"已恢复为启动配置：{LABELS[CONFIGURED_EDITION]}")
    return redirect(request.POST.get("next") or request.GET.get("next") or "/")
