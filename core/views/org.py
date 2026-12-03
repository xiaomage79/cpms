"""单位与定级对象管理。"""
from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from ..models import BizApp, GradedSystem, OrgUnit
from ..permissions import admin_required, assessor_required
from ..services import license as license_service


# ---------------------------------------------------------------- 单位
@assessor_required
def unit_list(request):
    q = (request.GET.get("q") or "").strip()
    qs = OrgUnit.objects.filter(is_deleted=False).annotate(
        system_count=Count("systems", filter=Q(systems__is_deleted=False))
    )
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(code__icontains=q) | Q(contact__icontains=q))
    return render(request, "unit_list.html", {"rows": qs.order_by("name"), "q": q})


@assessor_required
def unit_form(request, pk=None):
    obj = get_object_or_404(OrgUnit, pk=pk) if pk else None
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        code = (request.POST.get("code") or "").strip()
        if not name or not code:
            messages.error(request, "单位名称与编码必填")
        elif OrgUnit.objects.filter(name=name).exclude(pk=pk).exists():
            messages.error(request, "单位名称已存在")
        elif OrgUnit.objects.filter(code=code).exclude(pk=pk).exists():
            messages.error(request, "单位编码已存在")
        else:
            if obj is None:
                obj = OrgUnit()
            obj.name = name
            obj.code = code
            obj.contact = (request.POST.get("contact") or "").strip()
            obj.phone = (request.POST.get("phone") or "").strip()
            obj.status = int(request.POST.get("status") or 1)
            obj.description = (request.POST.get("description") or "").strip()
            obj.save()
            messages.success(request, f"单位「{obj.name}」已保存")
            return redirect("unit_list")
    return render(request, "unit_form.html", {"obj": obj})


@admin_required
def unit_delete(request, pk):
    obj = get_object_or_404(OrgUnit, pk=pk)
    if request.method == "POST":
        if obj.systems.filter(is_deleted=False).exists():
            messages.error(request, "该单位下还有定级对象，不能删除")
        else:
            obj.is_deleted = True
            obj.save(update_fields=["is_deleted"])
            messages.success(request, f"单位「{obj.name}」已删除")
        return redirect("unit_list")
    return render(request, "confirm_delete.html", {
        "obj": obj, "title": "删除单位",
        "warning": f"确认删除单位「{obj.name}」？该操作仅做逻辑删除，可由管理员恢复。",
        "cancel_url": "unit_list",
    })


# ---------------------------------------------------------------- 定级对象
@assessor_required
def system_list(request):
    q = (request.GET.get("q") or "").strip()
    unit_id = request.GET.get("unit") or ""
    app_id = request.GET.get("app") or ""
    level = request.GET.get("level") or ""
    qs = (
        GradedSystem.objects.filter(is_deleted=False)
        .select_related("unit", "app")
        .annotate(assess_count=Count("assessments"))
    )
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(code__icontains=q))
    if unit_id:
        qs = qs.filter(unit_id=unit_id)
    if app_id:
        qs = qs.filter(app_id=app_id)
    if level:
        qs = qs.filter(level=level)
    return render(request, "system_list.html", {
        "rows": qs.order_by("unit__name", "name"),
        "units": OrgUnit.objects.filter(is_deleted=False).order_by("name"),
        "apps": BizApp.objects.filter(is_deleted=False).select_related("unit").order_by("name"),
        "q": q, "unit_id": unit_id, "app_id": app_id, "level": level,
    })


@assessor_required
def system_form(request, pk=None):
    obj = get_object_or_404(GradedSystem, pk=pk) if pk else None
    units = OrgUnit.objects.filter(is_deleted=False).order_by("name")
    apps = (
        BizApp.objects.filter(is_deleted=False)
        .select_related("unit")
        .order_by("unit__name", "name")
    )
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        code = (request.POST.get("code") or "").strip()
        unit_id = request.POST.get("unit") or ""
        app_id = request.POST.get("app") or ""
        errors = []
        if not name or not code or not unit_id:
            errors.append("系统名称、编码、所属单位必填")
        if not app_id:
            errors.append("所属应用必选；若列表中没有，请先在「应用管理」新增")
        if code and GradedSystem.objects.filter(code=code).exclude(pk=pk).exists():
            errors.append("系统编码已存在")
        if app_id:
            app_obj = BizApp.objects.filter(pk=app_id, is_deleted=False).first()
            if app_obj is None:
                errors.append("所选应用不存在或已删除")
            elif unit_id and str(app_obj.unit_id) != str(unit_id):
                errors.append(f"应用「{app_obj.name}」不属于所选单位")
        # 授权上限（V3.4）：仅新建时校验；未授权或上限为 0 视为不限制
        if obj is None:
            cap = license_service.limit("max_systems")
            if cap:
                used = GradedSystem.objects.filter(is_deleted=False).count()
                if used >= cap:
                    errors.append(f"当前授权最多 {cap} 个定级对象（已用 {used} 个），请升级授权后再新增")
        if errors:
            for e in errors:
                messages.error(request, e)
        else:
            if obj is None:
                obj = GradedSystem()
            obj.unit_id = unit_id
            obj.app_id = app_id
            obj.name = name
            obj.code = code
            obj.level = int(request.POST.get("level") or 3)
            obj.filing_no = (request.POST.get("filing_no") or "").strip()
            obj.industry = (request.POST.get("industry") or "").strip()
            obj.supervisor = (request.POST.get("supervisor") or "").strip()
            obj.net_type = request.POST.get("net_type") or "non_secret"
            obj.extension_types = ",".join(request.POST.getlist("extension_types"))
            obj.owner = (request.POST.get("owner") or "").strip()
            obj.owner_phone = (request.POST.get("owner_phone") or "").strip()
            obj.graded_at = request.POST.get("graded_at") or None
            obj.filed_at = request.POST.get("filed_at") or None
            obj.assess_cycle = int(request.POST.get("assess_cycle") or 12)
            obj.status = request.POST.get("status") or "running"
            obj.description = (request.POST.get("description") or "").strip()
            obj.save()
            messages.success(request, f"定级对象「{obj.name}」已保存")
            return redirect("system_detail", pk=obj.pk)

    ext_selected = obj.ext_list if obj else []
    return render(request, "system_form.html", {
        "obj": obj, "units": units, "apps": apps, "ext_selected": ext_selected,
        "preset_unit": request.GET.get("unit") or "",
        "preset_app": request.GET.get("app") or "",
    })


@assessor_required
def system_detail(request, pk):
    obj = get_object_or_404(
        GradedSystem.objects.select_related("unit", "app"), pk=pk
    )
    assessments = obj.assessments.order_by("-created_at")
    return render(request, "system_detail.html", {
        "obj": obj, "assessments": assessments,
    })


@admin_required
def system_delete(request, pk):
    obj = get_object_or_404(GradedSystem, pk=pk)
    if request.method == "POST":
        if obj.assessments.exists():
            messages.error(request, "该定级对象已有测评任务，不能删除")
        else:
            obj.is_deleted = True
            obj.save(update_fields=["is_deleted"])
            messages.success(request, "定级对象已删除")
        return redirect("system_list")
    return render(request, "confirm_delete.html", {
        "obj": obj, "title": "删除定级对象",
        "warning": f"确认删除定级对象「{obj.name}」？",
        "cancel_url": "system_list",
    })


# ---------------------------------------------------------------- 单位详情与批量导入
@assessor_required
def unit_detail(request, pk):
    obj = get_object_or_404(OrgUnit.objects.select_related(), pk=pk)
    systems = obj.systems.filter(is_deleted=False).annotate(
        assess_count=Count("assessments")
    ).order_by("name")
    from ..models import Assessment

    assessments = Assessment.objects.filter(system__unit=obj).select_related("system")
    stats = {
        "systems": systems.count(),
        "assessments": assessments.count(),
        "running": assessments.filter(status__in=["draft", "filling", "reviewing"]).count(),
        "done": assessments.filter(status__in=["done", "archived"]).count(),
    }
    return render(request, "unit_detail.html", {
        "obj": obj, "systems": systems, "assessments": assessments.order_by("-created_at")[:10],
        "stats": stats,
    })


UNIT_IMPORT_HEADER = ["单位名称", "单位编码", "联系人", "联系电话", "状态", "备注"]


@assessor_required
def unit_template(request):
    """单位批量导入模板。"""
    from openpyxl import Workbook
    from django.http import HttpResponse

    wb = Workbook()
    ws = wb.active
    ws.title = "单位"
    ws.append(UNIT_IMPORT_HEADER)
    ws.append(["示例：某某医院", "UNIT-001", "张三", "13800000000", "启用", "三级系统 2 个"])
    for col, width in zip("ABCDEF", [28, 16, 12, 16, 10, 30]):
        ws.column_dimensions[col].width = width
    resp = HttpResponse(
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    resp["Content-Disposition"] = "attachment; filename*=UTF-8''unit_import_template.xlsx"
    wb.save(resp)
    return resp


@admin_required
def unit_import(request):
    """按编码幂等导入：编码存在则更新，不存在则新增。"""
    result = None
    if request.method == "POST":
        upload = request.FILES.get("file")
        if not upload:
            messages.error(request, "未选择文件")
        elif not upload.name.lower().endswith((".xlsx", ".xlsm")):
            messages.error(request, "仅支持 .xlsx")
        else:
            from openpyxl import load_workbook

            try:
                wb = load_workbook(upload, read_only=True, data_only=True)
                ws = wb.active
                created = updated = skipped = 0
                errors = []
                for idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
                    if row is None or all(c in (None, "") for c in row):
                        continue
                    cells = list(row) + [None] * (len(UNIT_IMPORT_HEADER) - len(row))
                    name = str(cells[0] or "").strip()
                    code = str(cells[1] or "").strip()
                    if not name or not code:
                        errors.append(f"第 {idx} 行：单位名称与编码必填")
                        skipped += 1
                        continue
                    status_text = str(cells[4] or "启用").strip()
                    status = 0 if status_text in ("停用", "0", "否") else 1
                    obj = OrgUnit.objects.filter(code=code).first()
                    if obj:
                        obj.name = name
                        obj.contact = str(cells[2] or "").strip()
                        obj.phone = str(cells[3] or "").strip()
                        obj.status = status
                        obj.description = str(cells[5] or "").strip()
                        obj.is_deleted = False
                        obj.save()
                        updated += 1
                    else:
                        if OrgUnit.objects.filter(name=name).exists():
                            errors.append(f"第 {idx} 行：单位名称「{name}」已被其他编码占用")
                            skipped += 1
                            continue
                        OrgUnit.objects.create(
                            name=name, code=code,
                            contact=str(cells[2] or "").strip(),
                            phone=str(cells[3] or "").strip(),
                            status=status,
                            description=str(cells[5] or "").strip(),
                        )
                        created += 1
                result = {"created": created, "updated": updated,
                          "skipped": skipped, "errors": errors[:20]}
                messages.success(
                    request, f"导入完成：新增 {created}，更新 {updated}，跳过 {skipped}"
                )
            except Exception as exc:  # noqa: BLE001 文件格式错误直接反馈给用户
                messages.error(request, f"文件解析失败：{exc}")
    return render(request, "unit_import.html", {"result": result})
