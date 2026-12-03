"""权限装饰器与数据范围助手。

角色固定三级（见说明书 3.2）：管理员 admin / 测评员 assessor / 复核员 reviewer。
测评与复核分离：测评员不能自己复核通过，复核员不能改判定。
"""
from functools import wraps

from django.contrib import messages
from django.shortcuts import redirect


def _deny(request, text="无权访问该页面"):
    messages.error(request, text)
    return redirect("dashboard")


def roles_required(*roles):
    def deco(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            user = request.user
            if not user.is_authenticated:
                return redirect("login")
            if getattr(user, "is_superuser", False) or user.role in roles:
                return view(request, *args, **kwargs)
            return _deny(request)
        return wrapper
    return deco


admin_required = roles_required("admin")
assessor_required = roles_required("admin", "assessor")
reviewer_required = roles_required("admin", "reviewer")


def can_fill(user, assessment=None):
    if not user.is_authenticated or getattr(user, "is_locked", False):
        return False
    if getattr(user, "is_superuser", False):
        return True
    if user.role not in ("admin", "assessor"):
        return False
    if assessment is None:
        return True
    return not assessment.members.filter(user=user, role="reviewer").exists() or user.role == "admin"


def can_review(user, assessment=None):
    if not user.is_authenticated or getattr(user, "is_locked", False):
        return False
    if getattr(user, "is_superuser", False):
        return True
    if user.role not in ("admin", "reviewer"):
        return False
    if assessment is None:
        return True
    return not assessment.members.filter(user=user, role="assessor").exists() or user.role == "admin"
