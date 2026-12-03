"""视图级能力拦截（V3.4）。

菜单只负责裁剪入口，这里做真实判定：同一 URL 下靠 query / 格式分支的
功能（如简版与完整版报告共用 report 视图）只能在这一层拦。
口径（用户确认）：页面类重定向并提示，下载类直接 404。
"""
from functools import wraps

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect

from .capabilities import has


def requires(cap, redirect_to="dashboard", download=False, message=None):
    """能力未开放时：download=True 抛 404，否则重定向并提示。"""

    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if has(cap):
                return view(request, *args, **kwargs)
            if download:
                raise Http404("该功能在当前版本不可用")
            messages.info(
                request,
                message or "该功能属于专业版能力，当前为基础版；升级后可继续使用。",
            )
            return redirect(redirect_to)

        return wrapper

    return decorator
