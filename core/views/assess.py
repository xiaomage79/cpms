"""测评任务：创建、详情、填报、得分、报告。"""
from decimal import Decimal

from django.contrib import messages
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from ..models import (
    Assessment, AssessmentMember, AssessItem, Evidence, Gap, Item,
    StdVersion, User,
)
from ..permissions import admin_required, assessor_required, reviewer_required
from ..services import assessments as assess_service
from ..services import clause_no
from ..services import reports as report_service
from ..services import scoring
from ..services.scoring import percent

from edition.capabilities import has

FILTERS = {
    "all": "全部",
    "unjudged": "未判定",
    "nonconform": "不符合",
    "partial": "部分符合",
    "conform": "符合",
    "na": "不适用",
    "draft": "待填报",
    "submitted": "待复核",
    "returned": "已退回",
}


def _get_assessment(pk):
    return get_object_or_404(
        Assessment.objects.select_related("system", "system__unit", "std_version"), pk=pk
    )


def task_row(a):
    """测评任务列表行的统一口径：判定进度、得分率（列表页与登记填报共用）。"""
    total = a.total_items or a.rows.count()
    judged = a.rows.exclude(result="").count()
    return {
        "obj": a,
        "total": total,
        "judged": judged,
        "progress": round(judged / total * 100, 1) if total else 0,
        "score": percent(a.score_rate),
    }


@assessor_required
def assessment_list(request):
    status = request.GET.get("status") or ""
    q = (request.GET.get("q") or "").strip()
    qs = Assessment.objects.select_related("system", "system__unit")
    if status:
        qs = qs.filter(status=status)
    if q:
        qs = qs.filter(Q(code__icontains=q) | Q(system__name__icontains=q))
    rows = [task_row(a) for a in qs.order_by("-created_at")]
    return render(request, "assessment_list.html", {
        "rows": rows, "status": status, "q": q,
        "status_choices": Assessment._meta.get_field("status").choices,
    })


@assessor_required
def assessment_form(request):
    from ..models import GradedSystem

    systems = GradedSystem.objects.filter(is_deleted=False).select_related("unit")
    stds = StdVersion.objects.all().order_by("-is_current", "std_no")
    if request.method == "POST":
        system = get_object_or_404(GradedSystem, pk=request.POST.get("system"))
        level = int(request.POST.get("level") or system.level)
        reason = (request.POST.get("level_override_reason") or "").strip()
        if level != system.level and not reason:
            messages.error(request, "等级与定级对象不一致时必须填写覆盖原因")
        elif level > 4:
            messages.error(request, "本期仅支持第三级；一 / 二 / 四级为预留，暂不开放")
        else:
            exts = request.POST.getlist("extension_types") or system.ext_list
            a = assess_service.create_assessment(
                system=system,
                level=level,
                assess_type=request.POST.get("assess_type") or "initial",
                created_by=request.user,
                agency=(request.POST.get("agency") or "").strip(),
                start_date=request.POST.get("start_date") or None,
                end_date=request.POST.get("end_date") or None,
                std_version=StdVersion.objects.get(pk=request.POST.get("std_version")),
                extension_types=",".join(exts),
                override_reason=reason,
            )
            messages.success(request, f"任务 {a.code} 已创建，纳入 {a.total_items} 个测评项")
            return redirect("assessment_detail", pk=a.pk)
    return render(request, "assessment_form.html", {
        "systems": systems, "stds": stds, "preset_system": request.GET.get("system") or "",
    })


@assessor_required
def assessment_detail(request, pk):
    a = _get_assessment(pk)
    data = scoring.recalculate(a)
    counts = data["counts"]
    class_rows = []
    for cid, info in sorted(data["classes"].items(), key=lambda kv: kv[1]["class"].code):
        class_rows.append({
            "cls": info["class"],
            "rate": percent(info["rate"]),
            "rate_value": info["rate"],
            "applicable": info["applicable"],
            "valid_controls": info["valid_controls"],
            "total_controls": info["total_controls"],
            "conform": info["conform"],
            "partial": info["partial"],
            "nonconform": info["nonconform"],
            "unfinished": info["unfinished"],
        })
    gaps = a.gaps.select_related("assess_item__item")
    return render(request, "assessment_detail.html", {
        "a": a,
        "data": data,
        "counts": counts,
        "progress": assess_service.progress(a),
        "class_rows": class_rows,
        "score": percent(data["total_rate"]),
        "gaps": gaps.order_by("-risk_level")[:12],
        "gap_open": gaps.exclude(status__in=["verified", "waived"]).count(),
        "gap_high": gaps.filter(risk_level="high").exclude(status__in=["verified", "waived"]).count(),
        "members": a.members.select_related("user"),
    })


@assessor_required
def fill(request, pk):
    a = _get_assessment(pk)
    class_id = request.GET.get("class") or ""
    control_id = request.GET.get("control") or ""
    state = request.GET.get("state") or "all"
    row_id = request.GET.get("row") or ""

    # 标准章节号（V3.14）：安全类 8.1 / 控制点 8.1.1 / 条款 8.1.1 a)
    classes_no, controls_by_class, item_map = clause_no.build(a.std_version, a.level)
    ctrl_no = clause_no.control_no_map(controls_by_class)
    class_by_id = {c.pk: c for c in classes_no}

    # 筛选条（V3.17）：能力域 = 安全类、能力项 = 控制点、判定 = 符合性 / 复核状态。
    # 控制点下拉只列本任务实际存在的控制点，并按安全类分组；已选安全类时只留该类。
    class_order = {c.pk: i for i, c in enumerate(classes_no)}
    seen = {}
    for co in a.rows.values("control_id", "control__code", "control__name", "sec_class_id"):
        if co["control_id"] in seen:
            continue
        seen[co["control_id"]] = {
            "id": co["control_id"],
            "code": ctrl_no.get(co["control_id"], co["control__code"]),
            "name": co["control__name"],
            "class_id": co["sec_class_id"],
        }
    control_groups = []
    ctrl_group_index = {}
    for opt in sorted(seen.values(), key=lambda r: (class_order.get(r["class_id"], 99), r["code"])):
        if class_id and str(opt["class_id"]) != str(class_id):
            continue
        grp = ctrl_group_index.get(opt["class_id"])
        if grp is None:
            cobj = class_by_id.get(opt["class_id"])
            disp = getattr(cobj, "disp_no", "") or ""
            grp = {"label": f"{disp} {cobj.name if cobj else ''}".strip(), "controls": []}
            ctrl_group_index[opt["class_id"]] = grp
            control_groups.append(grp)
        grp["controls"].append(opt)
    valid_ctrl = {str(o["id"]) for g in control_groups for o in g["controls"]}
    if control_id and control_id not in valid_ctrl:
        control_id = ""

    base = a.rows.select_related("item", "control", "sec_class")
    if class_id:
        base = base.filter(sec_class_id=class_id)
    if control_id:
        base = base.filter(control_id=control_id)
    if state in ("unjudged",):
        base = base.filter(result="")
    elif state in ("nonconform", "partial", "conform", "na"):
        base = base.filter(result=state)
    elif state in ("draft", "submitted", "returned"):
        base = base.filter(review_state=state)

    rows = list(base.order_by("item__code"))
    current = None
    if row_id:
        current = next((r for r in rows if str(r.pk) == str(row_id)), None)
    if current is None and rows:
        current = rows[0]

    for r in rows:
        clause_no.apply_to_row(r, item_map)
    if current is not None:
        clause_no.apply_to_row(current, item_map)

    classes = []
    for cls in a.rows.values("sec_class__code", "sec_class__name", "sec_class_id").distinct().order_by("sec_class__code"):
        total = a.rows.filter(sec_class_id=cls["sec_class_id"]).count()
        judged = a.rows.filter(sec_class_id=cls["sec_class_id"]).exclude(result="").count()
        cls_obj = class_by_id.get(cls["sec_class_id"])
        classes.append({
            "id": cls["sec_class_id"],
            "code": getattr(cls_obj, "disp_no", cls["sec_class__code"]),
            "name": cls["sec_class__name"],
            "total": total,
            "judged": judged,
            "percent": round(judged / total * 100) if total else 0,
            "active": str(cls["sec_class_id"]) == str(class_id),
        })
    selected_class = next((c for c in classes if c["active"]), None)

    # 左栏条款列表按控制点分组（rows 已按 item.code 排序，故分组顺序即编码顺序）
    class_stat = {c["id"]: c for c in classes}
    groups = []
    group_index = {}
    last_class_id = None
    for r in rows:
        group = group_index.get(r.control_id)
        if group is None:
            stat = class_stat.get(r.sec_class_id, {})
            group = {
                "code": ctrl_no.get(r.control_id, r.control.code),
                "name": r.control.name,
                "rows": [],
                "total": 0,
                "judged": 0,
                "new_class": r.sec_class_id != last_class_id,
                "class_label": f"{ctrl_no.get(r.control_id, r.control.code).rsplit('.', 1)[0]} {r.sec_class.name}",
                "class_stat": stat,
            }
            last_class_id = r.sec_class_id
            group_index[r.control_id] = group
            groups.append(group)
        group["rows"].append(r)
        group["total"] += 1
        group["judged"] += 1 if r.result else 0

    linked = []
    if current:
        linked = current.evidence_links.select_related("evidence")
    available = Evidence.objects.filter(assessment=a, status="active").order_by("-created_at")[:50]

    idx = None
    if current and rows:
        for i, r in enumerate(rows):
            if r.pk == current.pk:
                idx = i
                break
    prev_row = rows[idx - 1] if idx not in (None, 0) else None
    next_row = rows[idx + 1] if idx is not None and idx + 1 < len(rows) else None

    current_class = class_by_id.get(current.sec_class_id) if current else None
    current_control = None
    if current is not None:
        current_control = next(
            (c for c in controls_by_class.get(current.sec_class_id, []) if c.pk == current.control_id),
            None,
        )

    return render(request, "fill.html", {
        "a": a, "classes": classes, "rows": rows, "current": current,
        "current_class": current_class, "current_control": current_control, "level": a.level,
        "class_id": class_id, "state": state, "filters": FILTERS,
        "control_id": control_id, "control_groups": control_groups,
        "linked": linked, "available": available,
        "prev_row": prev_row, "next_row": next_row,
        "judged_in_view": sum(1 for r in rows if r.result),
        "selected_class": selected_class, "groups": groups,
    })


@assessor_required
def save_row(request, pk, row_id):
    a = _get_assessment(pk)
    row = get_object_or_404(a.rows.select_related("item"), pk=row_id)
    if request.method != "POST":
        return redirect("fill", pk=a.pk)

    if row.review_state == "passed":
        messages.warning(request, f"{row.item.code} 已通过复核，不能再改；如需更正请先退回")
        return redirect(f"{request.POST.get('next') or '/assessments/%s/fill/' % a.pk}")

    data = {
        "measure_text": request.POST.get("measure_text"),
        "evidence_desc": request.POST.get("evidence_desc"),
        "gap_desc": request.POST.get("gap_desc"),
        "rectify_suggestion": request.POST.get("rectify_suggestion"),
        "is_applicable": request.POST.get("is_applicable") == "on",
        "na_reason": request.POST.get("na_reason"),
        "result": request.POST.get("result"),
    }
    back = (
        f"/assessments/{a.pk}/fill/?class={request.POST.get('class_id') or ''}"
        f"&control={request.POST.get('control_id') or ''}"
    )
    if data["is_applicable"] is False and not (data["na_reason"] or "").strip():
        messages.error(request, "标记不适用时必须填写不适用理由")
        return redirect(request.POST.get("next") or f"{back}&row={row.pk}")

    # 提交复核
    if request.POST.get("action") == "submit":
        data["review_state"] = "submitted"
        row.review_state = "submitted"
    else:
        row.review_state = "draft"

    assess_service.save_row(row, data=data, user=request.user)
    scoring.recalculate(a)
    if request.POST.get("action") == "submit":
        messages.success(request, f"{row.item.code} 已提交复核")
    else:
        messages.success(request, f"{row.item.code} 已保存")

    nxt = request.POST.get("next_row")
    if request.POST.get("action") == "save_next" and nxt:
        return redirect(f"{back}&row={nxt}")
    return redirect(f"{back}&row={row.pk}")


@assessor_required
def generate(request, pk):
    a = _get_assessment(pk)
    if request.method == "POST":
        n = assess_service.generate_items(a)
        a.total_items = n
        a.save(update_fields=["total_items"])
        messages.success(request, f"清单已生成，共 {n} 个测评项")
    return redirect("assessment_detail", pk=a.pk)


@admin_required
def members(request, pk):
    a = _get_assessment(pk)
    users = User.objects.filter(is_active=True).order_by("username")
    if request.method == "POST":
        a.members.all().delete()
        for uid in request.POST.getlist("assessors"):
            AssessmentMember.objects.create(assessment=a, user_id=uid, role="assessor")
        for uid in request.POST.getlist("reviewers"):
            AssessmentMember.objects.create(assessment=a, user_id=uid, role="reviewer")
        messages.success(request, "任务成员已更新")
        return redirect("assessment_detail", pk=a.pk)
    return render(request, "assessment_members.html", {
        "a": a, "users": users,
        "assessor_ids": set(a.members.filter(role="assessor").values_list("user_id", flat=True)),
        "reviewer_ids": set(a.members.filter(role="reviewer").values_list("user_id", flat=True)),
    })


@assessor_required
def recalc(request, pk):
    a = _get_assessment(pk)
    if request.method == "POST":
        data = scoring.recalculate(a)
        messages.success(request, f"已重算，综合得分率 {percent(data['total_rate'])}")
    return redirect("assessment_detail", pk=a.pk)


@assessor_required
def report(request, pk):
    a = _get_assessment(pk)
    view = request.GET.get("view") or "simple"
    if view not in ("simple", "full"):
        view = "simple"
    if view == "full" and not has("report_full"):
        messages.info(request, "完整版报告属于专业版能力，已为你切换到简版。")
        return redirect(f"/assessments/{pk}/report/?view=simple")
    ctx = report_service.build_context(a)
    return render(request, "report.html", {
        "a": a, "data": ctx["data"], "class_rows": ctx["classes"], "controls": ctx["controls"],
        "gaps": ctx["gaps"], "evidences": ctx["evidences"],
        "policy_evidences": ctx["policy_evidences"],
        "process_evidences": ctx["process_evidences"],
        "staff_evidences": ctx["staff_evidences"],
        "run_evidences": ctx["run_evidences"],
        "score": ctx["score"], "today": ctx["today"],
        "cfg_agency": ctx["agency"], "view": view,
        "item_rows": ctx["item_rows"],
    })


@assessor_required
def report_download(request, pk, kind, fmt):
    """下载简版 / 完整版报告的 Word 或 PDF。"""
    if kind not in ("simple", "full") or fmt not in ("docx", "pdf"):
        from django.http import Http404
        raise Http404("不支持的报告版本或格式")
    if kind == "full" and not has("report_full"):
        from django.http import Http404
        raise Http404("完整版报告属于专业版能力，当前版本不可用")
    a = _get_assessment(pk)
    ctx = report_service.build_context(a)
    full = kind == "full"
    if fmt == "docx":
        data = report_service.build_docx(ctx, full=full)
        ctype = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ext = "docx"
    else:
        data = report_service.build_pdf(ctx, full=full)
        ctype = "application/pdf"
        ext = "pdf"
    from urllib.parse import quote
    name = f"{a.code}_{'完整版' if full else '简版'}测评报告"
    resp = HttpResponse(data, content_type=ctype)
    resp["Content-Disposition"] = (
        f"attachment; filename=\"report-{a.pk}-{kind}.{ext}\"; "
        f"filename*=UTF-8''{quote(name)}.{ext}"
    )
    return resp


@assessor_required
def export_evidence(request, pk):
    """一键导出本任务证据 ZIP（证据库附件 + 实时推导补充材料）。"""
    if not has("evidence_package"):
        from django.http import Http404
        raise Http404("证据包导出属于专业版能力，当前版本不可用")
    try:
        from ..services_pro import export as export_service
    except ImportError:  # 基础版发行树未装专业版实现
        from django.http import Http404
        raise Http404("证据包导出属于专业版能力，当前版本不可用")
    a = _get_assessment(pk)
    data, stat = export_service.build_evidence_zip(a)
    resp = HttpResponse(data, content_type="application/zip")
    name = f"{a.code}_证据包"
    from urllib.parse import quote
    resp["Content-Disposition"] = (
        f"attachment; filename=\"evidence-{a.pk}.zip\"; filename*=UTF-8''{quote(name)}.zip"
    )
    resp["X-Evidence-Files"] = str(stat["files"])
    return resp


@assessor_required
def compare(request, pk):
    a = _get_assessment(pk)
    previous = (
        Assessment.objects.filter(system=a.system, created_at__lt=a.created_at)
        .order_by("-created_at").first()
    )
    diff = []
    if previous:
        prev_rows = {r.item_id: r for r in previous.rows.select_related("item")}
        for row in a.rows.select_related("item"):
            old = prev_rows.get(row.item_id)
            if old and old.result != row.result:
                diff.append({"item": row.item, "old": old.result_label, "new": row.result_label,
                             "old_css": old.result_css, "new_css": row.result_css})
        cur = scoring.recalculate(a, commit=False)
        old_data = scoring.recalculate(previous, commit=False)
    else:
        cur = old_data = None
    return render(request, "compare.html", {
        "a": a, "previous": previous, "diff": diff, "cur": cur, "old": old_data,
    })
