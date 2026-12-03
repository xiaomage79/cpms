"""错误页：CSRF 失效的友好处理。

背景：登录成功后 Django 会轮换 CSRF token（rotate_token）。
如果用户此时用浏览器"后退"回到登录页、或从另一个未关闭的旧标签页提交，
页面里带的是旧 token、cookie 已是新 token，就会得到
`CSRF token from POST incorrect` 的 403。

默认 403 页面会让用户以为系统坏了，实际只需刷新。
这里改为可自愈的提示页：可一键刷新/回登录，登录页 3 秒后自动跳转。
"""
from django.conf import settings
from django.shortcuts import render
from django.urls import reverse

from ..models import OperationLog


def csrf_failure(request, reason=""):
    # 登录页的 CSRF 失效最常见，直接给回去的路
    is_login = request.path.rstrip("/") == reverse("login").rstrip("/")
    try:
        OperationLog.objects.create(
            username=getattr(getattr(request, "user", None), "username", "") or "",
            module="系统",
            action="other",
            target=request.path[:200],
            detail=f"CSRF 校验失败：{reason}"[:500],
            ip=(request.META.get("REMOTE_ADDR") or "")[:50],
            result="失败(403)",
        )
    except Exception:
        pass

    return render(
        request,
        "csrf_failure.html",
        {
            "reason": reason if settings.DEBUG else "",
            "is_login": is_login,
            "back_url": settings.LOGIN_URL if is_login else request.path,
            "back_label": "返回登录页" if is_login else "刷新当前页",
            "auto_redirect": settings.LOGIN_URL if is_login else "",
        },
        status=403,
    )
