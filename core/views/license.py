"""许可证管理：dev 台账 CRUD + 授权签发；base/pro 机器码与授权导入。

只校验不拦截——授权状态仅在页面顶部提示，不锁登录、不关能力（确认口径）。
"""
import json
from datetime import date

from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils import timezone

from ..models import SystemLicense
from ..permissions import admin_required
from ..services import license as svc
from edition.capabilities import has

# 授权咨询方式（锁定页与授权页共用）
CONTACT = {
    "phone": "18049876995",
    "wechat": "18049876995",
    "email": "18049876995@163.com",
}


def _log(request, action, target, detail=""):
    from ..models import OperationLog
    OperationLog.objects.create(
        user=request.user,
        username=request.user.display_name() if hasattr(request.user, "display_name") else request.user.username,
        module="系统管理", action=action, target=target, detail=detail,
        ip=request.META.get("REMOTE_ADDR", ""), result="成功",
    )


@admin_required
def license_machine(request):
    """机器码与授权导入（base/pro）：展示本机机器码，粘贴完整授权码三重校验后写台账。"""
    if not has("license_import"):
        return redirect("dashboard")
    ctx = {"machine_code": svc.machine_code(), "status": svc.status()}
    if request.method == "POST":
        token = (request.POST.get("token") or "").strip()
        try:
            payload = svc.verify(token)
            key = svc._sign(json.dumps(payload, ensure_ascii=False, sort_keys=True,
                                       separators=(",", ":")))[:16].upper()
            row, created = SystemLicense.objects.update_or_create(
                license_key=key,
                defaults={
                    "customer": payload.get("customer", ""),
                    "edition": payload.get("edition", "base"),
                    "source": "imported",
                    "issue_date": date.fromisoformat(payload["issue_date"]),
                    "validity_years": payload.get("years", 0),
                    "expire_date": date.fromisoformat(payload["expire_date"]),
                    "max_users": payload.get("max_users", 0),
                    "max_systems": payload.get("max_systems", 0),
                    "installation_id": svc.installation_id(),
                    "machine_code": svc.machine_code(),
                    "payload": token,
                    "verified_at": timezone.now(),
                    "remark": "授权码导入",
                },
            )
            _log(request, "license_import", key, f"导入 {row.get_edition_display()} 授权")
            request.session.pop("trial_lock_notified", None)
            messages.success(request, "授权校验通过，已导入台账")
            ctx["status"] = svc.status()
        except (ValueError, svc.LicenseError) as exc:
            messages.error(request, f"导入失败：{exc}")
    return render(request, "license/machine.html", ctx)


def license_lock(request):
    """试用期到期后的锁定说明页（V3.6）。

    任何登录用户都能看到状态与机器码；仅管理员能直接进入授权导入。
    导入成功后清掉提示标记，下一次请求即恢复全站可用。
    """
    from ..services import trial as trial_service

    info = trial_service.state()
    if not info["locked"]:
        return redirect("dashboard")
    user = request.user
    can_import = has("license_import") and (
        getattr(user, "is_superuser", False) or getattr(user, "role", "") == "admin"
    )
    ctx = {
        "trial": info,
        "machine_code": svc.machine_code(),
        "can_import": can_import,
        "contact": CONTACT,
    }
    return render(request, "license/lock.html", ctx)
