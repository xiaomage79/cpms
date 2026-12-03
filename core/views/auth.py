"""登录与登出。"""
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_not_required
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache

from ..models import OperationLog, User


@login_not_required
@never_cache  # 登录成功会轮换 CSRF token；不缓存页面，避免后退提交旧 token 报 403
def login_view(request):
    if request.user.is_authenticated:
        return redirect("dashboard")

    error = ""
    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        user = authenticate(request, username=username, password=password)
        if user is None:
            error = "用户名或密码错误"
            OperationLog.objects.create(
                username=username, module="系统", action="login",
                target="登录", result="失败",
                ip=(request.META.get("REMOTE_ADDR") or "")[:50],
            )
        elif getattr(user, "is_locked", False):
            error = "账号已锁定，请联系管理员"
        else:
            login(request, user)
            OperationLog.objects.create(
                user=user, username=user.display_name(), module="系统",
                action="login", target="登录", result="成功",
                ip=(request.META.get("REMOTE_ADDR") or "")[:50],
            )
            return redirect(request.GET.get("next") or "dashboard")

    return render(request, "login.html", {"error": error})


def logout_view(request):
    logout(request)
    return redirect("login")


def password_change(request):
    """修改本人密码。"""
    from django.contrib import messages
    from django.contrib.auth import update_session_auth_hash

    if request.method == "POST":
        old = request.POST.get("old_password") or ""
        new1 = request.POST.get("new_password1") or ""
        new2 = request.POST.get("new_password2") or ""
        user = request.user
        if not user.check_password(old):
            messages.error(request, "原密码不正确")
        elif len(new1) < 8:
            messages.error(request, "新密码至少 8 位")
        elif new1 != new2:
            messages.error(request, "两次输入的新密码不一致")
        else:
            user.set_password(new1)
            user.save()
            update_session_auth_hash(request, user)
            messages.success(request, "密码已修改")
            return redirect("dashboard")
    return render(request, "password_change.html")
