"""版本上下文与路径门禁中间件。"""
import threading

from django.contrib import messages
from django.http import Http404
from django.shortcuts import redirect

from . import (
    CONFIGURED_EDITION, SESSION_KEY, can_switch, clear_scoped_edition,
    current_edition, set_scoped_edition,
)
from .menu import blocked

# 下载类请求直接 404，避免拿到半成品文件；页面类重定向并提示（V3.4 口径）
DOWNLOAD_SUFFIXES = (".zip", ".pdf", ".docx", ".xlsx")


class EditionContextMiddleware:
    """请求进入时把会话覆盖写入线程局部，退出时清空（Waitress 多线程安全）。"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        override = None
        if CONFIGURED_EDITION == "dev" and can_switch(getattr(request, "user", None)):
            override = request.session.get(SESSION_KEY)
        set_scoped_edition(override)
        request.edition = current_edition()
        try:
            return self.get_response(request)
        finally:
            clear_scoped_edition()


class EditionGateMiddleware:
    """未开放能力的 URL 拦截（菜单与 URL 两层裁剪的第二层）。"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if blocked(request.path_info, current_edition()):
            if request.path_info.lower().endswith(DOWNLOAD_SUFFIXES):
                raise Http404("该功能在当前版本不可用")
            messages.info(
                request,
                "该功能属于专业版能力，当前为基础版；升级后可继续使用。",
            )
            return redirect("dashboard")
        return self.get_response(request)
