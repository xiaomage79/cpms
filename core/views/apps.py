"""系统管理 → 应用管理。

应用是单位下承载具体业务的一层，定级对象与管理制度都按「单位 + 应用」归属；
编码全局唯一，被引用时（定级对象 / 制度）不允许删除。
"""
from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from ..models import BizApp, OrgUnit
from ..permissions import assessor_required


@assessor_required
def app_list(request):
    q = (request.GET.get("q") or "").strip()
    unit_id = request.GET.get("unit") or ""
    status = request.GET.get("status") or ""
    qs = (
        BizApp.objects.filter(is_deleted=False)
        .select_related("unit")
        .annotate(
            system_count=Count("systems", filter=Q(systems__is_deleted=False), distinct=True),
            policy_count=Count("policies", distinct=True),
        )
    )
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(code__icontains=q) | Q(owner__icontains=q))
    if unit_id:
        qs = qs.filter(unit_id=unit_id)
    if status:
        qs = qs.filter(status=status)
    return render(request, "app_list.html", {
        "rows": qs.order_by("unit__name", "name"),
        "units": OrgUnit.objects.filter(is_deleted=False).order_by("name"),
        "q": q, "unit_id": unit_id, "status": status,
        "statuses": BizApp.STATUS_CHOICES,
        "total": BizApp.objects.filter(is_deleted=False).count(),
        "no_system": BizApp.objects.filter(is_deleted=False, systems__isnull=True).count(),
    })


@assessor_required
def app_form(request, pk=None):
    obj = get_object_or_404(BizApp, pk=pk) if pk else None
    units = OrgUnit.objects.filter(is_deleted=False).order_by("name")
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        code = (request.POST.get("code") or "").strip()
        unit_id = request.POST.get("unit") or ""
        errors = []
        if not name or not code or not unit_id:
            errors.append("应用名称、应用编码、所属单位必填")
        if code and BizApp.objects.filter(code=code).exclude(pk=pk).exists():
            errors.append(f"应用编码「{code}」已存在")
        if errors:
            for e in errors:
                messages.error(request, e)
        else:
            if obj is None:
                obj = BizApp()
            obj.unit_id = unit_id
            obj.name = name[:200]
            obj.code = code[:50]
            obj.owner = (request.POST.get("owner") or "").strip()[:100]
            obj.owner_phone = (request.POST.get("owner_phone") or "").strip()[:30]
            obj.status = request.POST.get("status") or "running"
            obj.description = (request.POST.get("description") or "").strip()
            obj.is_deleted = False
            obj.save()
            messages.success(request, f"应用「{obj.name}」已保存")
            return redirect("app_list")
    return render(request, "app_form.html", {
        "obj": obj, "units": units, "statuses": BizApp.STATUS_CHOICES,
        "preset_unit": request.GET.get("unit") or "",
    })


@assessor_required
def app_delete(request, pk):
    obj = get_object_or_404(BizApp, pk=pk)
    if request.method == "POST":
        used = obj.systems.filter(is_deleted=False).count()
        if used:
            messages.error(request, f"该应用下有 {used} 个定级对象，不能删除")
        elif obj.policies.exists():
            messages.error(request, f"该应用被 {obj.policies.count()} 份管理制度引用，不能删除")
        else:
            obj.is_deleted = True
            obj.save(update_fields=["is_deleted"])
            messages.success(request, f"应用「{obj.name}」已删除")
        return redirect("app_list")
    return render(request, "confirm_delete.html", {
        "obj": obj, "title": "删除应用",
        "warning": f"确认删除应用「{obj.name}（{obj.code}）」？逻辑删除，可由管理员恢复。",
        "cancel_url": "app_list",
    })
