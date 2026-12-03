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
from ..services import extras
from ..services import reports as report_service
from ..services import scoring
from ..services.scoring import percent

# 制度 / 流程 / 人员 / 审批单的实时证据推导走可选接入：基础版为空实现
policy_service = extras.policies
process_service = extras.processes
run_service = extras.runs
staff_service = extras.staff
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


@assessor_required
def assessment_list(request):
    status = request.GET.get("status") or ""
    q = (request.GET.get("q") or "").strip()
    qs = Assessment.objects.select_related("system", "system__unit")
    if status:
        qs = qs.filter(status=status)
    if q:
        qs = qs.filter(Q(code__icontains=q) | Q(system__name__icontains=q))
    rows = []
    for a in qs.order_by("-created_at"):
        total = a.total_items or a.rows.count()
        judged = a.rows.exclude(result="").count()
        rows.append({
            "obj": a, "total": total, "judged": judged,
            "progress": round(judged / total * 100, 1) if total else 0,
            "score": percent(a.score_rate),
        })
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
    state = request.GET.get("state") or "all"
    row_id = request.GET.get("row") or ""

    base = a.rows.select_related("item", "control", "sec_class")
    if class_id:
        base = base.filter(sec_class_id=class_id)
    if state in ("unjudged",):
        base = base.filter(result="")
    elif state in ("nonconform", "partial", "conform", "na"):
        base = base.filter(result=state)
    elif state in ("draft", "submitted", "returned"):
        base = base.filter(review_state=state)

    rows = list(base.order_by("item__code"))
    current = None
    if row_id:
        current = a.rows.select_related("item", "control", "sec_class").filter(pk=row_id).first()
    if current is None and rows:
        current = rows[0]

    classes = []
    for cls in a.rows.values("sec_class__code", "sec_class__name", "sec_class_id").distinct().order_by("sec_class__code"):
        total = a.rows.filter(sec_class_id=cls["sec_class_id"]).count()
        judged = a.rows.filter(sec_class_id=cls["sec_class_id"]).exclude(result="").count()
        classes.append({
            "id": cls["sec_class_id"],
            "code": cls["sec_class__code"],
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
                "code": r.control.code,
                "name": r.control.name,
                "rows": [],
                "total": 0,
                "judged": 0,
                "new_class": r.sec_class_id != last_class_id,
                "class_label": f"{r.sec_class.code} {r.sec_class.name}",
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
    # 依据制度：条款要求形成制度且该制度已上传正文的，自动作为证据出现在右栏（不写证据库）
    policy_evidences = policy_service.evidence_for_item(a, current.item_id) if current else []
    # 依据流程：条款要求走流程且该流程已发布的，同样自动带出（V2.1）
    process_evidences = process_service.evidence_for_item(a, current.item_id) if current else []
    # 人员材料：人员中心（背景调查/技能考核/保密协议）已上传附件且单位/应用匹配的，自动带出（V2.8）
    staff_evidences = staff_service.evidence_for_item(a, current.item_id) if current else []
    run_evidences = run_service.run_evidence_for_item(a, current.item_id) if current else []

    idx = None
    if current and rows:
        for i, r in enumerate(rows):
            if r.pk == current.pk:
                idx = i
                break
    prev_row = rows[idx - 1] if idx not in (None, 0) else None
    next_row = rows[idx + 1] if idx is not None and idx + 1 < len(rows) else None

    return render(request, "fill.html", {
        "a": a, "classes": classes, "rows": rows, "current": current,
        "class_id": class_id, "state": state, "filters": FILTERS,
        "linked": linked, "available": available,
        "policy_evidences": policy_evidences,
        "process_evidences": process_evidences,
        "staff_evidences": staff_evidences,
        "run_evidences": run_evidences,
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
    if data["is_applicable"] is False and not (data["na_reason"] or "").strip():
        messages.error(request, "标记不适用时必须填写不适用理由")
        return redirect(request.POST.get("next") or f"/assessments/{a.pk}/fill/?row={row.pk}")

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
        return redirect(f"/assessments/{a.pk}/fill/?class={request.POST.get('class_id') or ''}&row={nxt}")
    return redirect(f"/assessments/{a.pk}/fill/?class={request.POST.get('class_id') or ''}&row={row.pk}")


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
