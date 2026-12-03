"""中间件：操作日志自动留痕、试用期到期锁定。"""
from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import redirect

from .models import OperationLog
from .services import trial as trial_service

# 路径首段 → 模块名
MODULE_MAP = {
    "units": "单位管理",
    "systems": "定级对象",
    "catalog": "条款库",
    "assessments": "测评任务",
    "fill": "填报",
    "evidences": "证据",
    "gaps": "差距",
    "reports": "报告",
    "users": "用户管理",
    "logs": "操作日志",
    "config": "系统配置",
}

ACTION_MAP = {"POST": "create", "PUT": "update", "DELETE": "delete"}

# 锁站放行：登录、锁定说明页、授权导入、静态与媒体、健康检查
LOCK_ALLOW_PREFIXES = (
    "/login/", "/logout/", "/license/", "/static/", "/media/",
    "/favicon", "/healthz", "/admin/login/",
)
LOCK_DOWNLOAD_SUFFIXES = (".zip", ".pdf", ".docx", ".xlsx")
LOCK_MESSAGE = "试用期已结束，请导入授权码后继续使用。"


class TrialLockMiddleware:
    """试用期到期后全站锁定（V3.6）。

    只放行登录、锁定页、授权导入与静态资源；下载类直接 403，避免拿到半成品文件。
    开发版不参与锁定（内部环境），由 ``trial.state()`` 判定。
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return self.get_response(request)
        try:
            info = trial_service.state()
        except Exception:  # 试用判定异常不得把系统锁死
            return self.get_response(request)
        request.trial_state = info
        if not info.get("locked"):
            return self.get_response(request)

        path = request.path_info or "/"
        if path.startswith(LOCK_ALLOW_PREFIXES):
            return self.get_response(request)
        if path.lower().endswith(LOCK_DOWNLOAD_SUFFIXES):
            return HttpResponse(
                "试用期已结束，导出功能已停用；导入授权码后恢复。",
                status=403, content_type="text/plain; charset=utf-8",
            )
        if not request.session.get("trial_lock_notified"):
            messages.warning(request, LOCK_MESSAGE)
            request.session["trial_lock_notified"] = True
        return redirect("license_lock")



class OperationLogMiddleware:
    """只记录写请求与下载，读请求不入库，避免日志淹没业务数据。"""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        try:
            self._log(request, response)
        except Exception:  # 日志失败不得影响业务响应
            pass
        return response

    def _log(self, request, response):
        if request.method not in ("POST", "PUT", "DELETE"):
            return
        path = request.path or "/"
        if path.startswith("/admin/") or path.startswith("/static/") or path.startswith("/media/"):
            return
        user = getattr(request, "user", None)
        if user is None or not user.is_authenticated:
            return
        seg = path.strip("/").split("/")[0] if path.strip("/") else ""
        module = MODULE_MAP.get(seg, "系统")
        action = ACTION_MAP.get(request.method, "update")
        if path.endswith("/delete/"):
            action = "delete"
        elif path.endswith("/upload/"):
            action = "upload"
        elif "/review" in path:
            action = "review"
        OperationLog.objects.create(
            user=user,
            username=user.display_name(),
            module=module,
            action=action,
            target=path[:200],
            detail="",
            ip=self._client_ip(request),
            result="成功" if response.status_code < 400 else f"失败({response.status_code})",
        )

    @staticmethod
    def _client_ip(request):
        xff = request.META.get("HTTP_X_FORWARDED_FOR")
        if xff:
            return xff.split(",")[0].strip()[:50]
        return (request.META.get("REMOTE_ADDR") or "")[:50]
