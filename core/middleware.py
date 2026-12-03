"""中间件：操作日志自动留痕。"""
from .models import OperationLog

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
