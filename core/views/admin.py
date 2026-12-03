"""系统管理：用户、操作日志、系统配置。"""
from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render

from ..models import OperationLog, OrgUnit, SystemConfig, User
from ..permissions import admin_required


@admin_required
def user_list(request):
    q = (request.GET.get("q") or "").strip()
    qs = User.objects.select_related("unit").order_by("username")
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(real_name__icontains=q))
    return render(request, "user_list.html", {"rows": qs, "q": q})


@admin_required
def user_form(request, pk=None):
    obj = get_object_or_404(User, pk=pk) if pk else None
    units = OrgUnit.objects.filter(is_deleted=False).order_by("name")
    if request.method == "POST":
        username = (request.POST.get("username") or "").strip()
        password = request.POST.get("password") or ""
        if not username:
            messages.error(request, "用户名必填")
        elif User.objects.filter(username=username).exclude(pk=pk).exists():
            messages.error(request, "用户名已存在")
        elif obj is None and len(password) < 8:
            messages.error(request, "新建用户必须设置至少 8 位密码")
        else:
            if obj is None:
                obj = User(username=username)
            obj.real_name = (request.POST.get("real_name") or "").strip()[:50]
            obj.role = request.POST.get("role") or "assessor"
            obj.unit_id = request.POST.get("unit") or None
            obj.is_active = bool(request.POST.get("is_active"))
            obj.is_locked = bool(request.POST.get("is_locked"))
            if password:
                obj.set_password(password)
            obj.save()
            messages.success(request, f"用户 {obj.username} 已保存")
            return redirect("user_list")
    return render(request, "user_form.html", {"obj": obj, "units": units})


@admin_required
def log_list(request):
    module = request.GET.get("module") or ""
    q = (request.GET.get("q") or "").strip()
    qs = OperationLog.objects.select_related("user")
    if module:
        qs = qs.filter(module=module)
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(target__icontains=q) | Q(action__icontains=q))
    modules = (
        OperationLog.objects.values_list("module", flat=True).distinct().order_by("module")
    )
    return render(request, "log_list.html", {
        "rows": qs.order_by("-created_at")[:300], "module": module, "q": q,
        "modules": [m for m in modules if m],
    })


@admin_required
def config_edit(request):
    cfg = SystemConfig.get_solo()
    if request.method == "POST":
        cfg.system_name = (request.POST.get("system_name") or "").strip()[:100]
        cfg.agency_name = (request.POST.get("agency_name") or "").strip()[:200]
        cfg.gap_prefix = (request.POST.get("gap_prefix") or "GAP").strip()[:10]
        cfg.conform_threshold = request.POST.get("conform_threshold") or "0.90"
        cfg.basic_threshold = request.POST.get("basic_threshold") or "0.60"
        cfg.conclusion_excellent = request.POST.get("conclusion_excellent") or "0.90"
        cfg.conclusion_good = request.POST.get("conclusion_good") or "0.80"
        cfg.conclusion_medium = request.POST.get("conclusion_medium") or "0.70"
        cfg.veto_on_key_item = bool(request.POST.get("veto_on_key_item"))
        cfg.upload_max_size = int(request.POST.get("upload_max_size") or 20)
        cfg.upload_ext_whitelist = (request.POST.get("upload_ext_whitelist") or "").strip()
        cfg.watermark_text = (request.POST.get("watermark_text") or "").strip()[:100]
        cfg.updated_by = request.user
        cfg.save()
        messages.success(request, "系统配置已保存")
        return redirect("config_edit")
    return render(request, "config_form.html", {"cfg": cfg})
