"""证据材料：编号、上传、关联、下载、作废。"""
import os
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render

from ..models import (
    Assessment, AssessItem, Evidence, EvidenceFile, EvidenceLink, SystemConfig,
)
from ..permissions import assessor_required, reviewer_required
from ..services import evidence_store
from ..services.numbering import next_evidence_no
from .gap import ALL_TASKS, _scope
from .overview import current_assessment, visible_assessments


def _assessments(user):
    return visible_assessments(user).select_related("system").order_by("-created_at")


@assessor_required
def evidence_list(request):
    q = (request.GET.get("q") or "").strip()
    status = request.GET.get("status") or ""
    # 与差距清单同口径（V3.20）：默认跟随右上角当前任务，``?assessment=all`` 才看全部
    base, task, assessment_id = _scope(
        request,
        Evidence.objects.select_related("assessment", "sec_class").annotate(
            n_files=Count("files", filter=Q(files__is_deleted=False), distinct=True),
            n_links=Count("links", distinct=True),
        ),
    )
    qs = base
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(evidence_no__icontains=q))
    if status:
        qs = qs.filter(status=status)
    return render(request, "evidence_list.html", {
        "rows": qs.order_by("-created_at")[:300],
        "assessments": _assessments(request.user), "assessment_id": assessment_id,
        "task": task, "show_all": assessment_id == ALL_TASKS,
        "q": q, "status": status, "total_count": base.count(),
    })


@assessor_required
def evidence_form(request, pk=None):
    obj = get_object_or_404(Evidence, pk=pk) if pk else None
    assessment = None
    raw = request.GET.get("assessment")
    if raw and raw != ALL_TASKS:  # 「全部任务」视图下登记：落到当前任务
        assessment = visible_assessments(request.user).filter(pk=raw).first()
    if obj:
        assessment = obj.assessment
    if assessment is None and obj is None:
        assessment = current_assessment(request)
    link_row = None
    if request.GET.get("assess_item"):
        link_row = get_object_or_404(AssessItem.objects.select_related("item"), pk=request.GET["assess_item"])

    if request.method == "POST":
        a = get_object_or_404(Assessment, pk=request.POST.get("assessment"))
        name = (request.POST.get("name") or "").strip()
        target_row = None
        target_row_id = request.POST.get("assess_item") or ""
        if target_row_id:
            # 只允许关联本任务下的测评项，避免跨任务挂证据
            target_row = a.rows.select_related("item").filter(pk=target_row_id).first()
            if target_row is None:
                messages.error(request, "测评项不属于该测评任务，证据未保存")
                return redirect("evidence_list")
        if not name:
            messages.error(request, "证据名称必填")
        else:
            if obj is None:
                obj = Evidence(assessment=a)
                cls_id = request.POST.get("sec_class") or ""
                if cls_id:
                    from ..models import Class as SecClass
                    cls = SecClass.objects.filter(
                        pk=cls_id, std_version=a.std_version
                    ).first()
                else:
                    cls = target_row.sec_class if target_row else None
                obj.sec_class = cls
                obj.evidence_no = next_evidence_no(a, cls.code if cls else None)
                obj.created_by = request.user
            obj.name = name[:300]
            cls_id = request.POST.get("sec_class") or ""
            if cls_id:
                obj.sec_class_id = cls_id
            elif target_row is not None and obj.sec_class_id is None:
                obj.sec_class = target_row.sec_class
            obj.category = request.POST.get("category") or "policy"
            obj.form_date = request.POST.get("form_date") or None
            obj.owner_dept = (request.POST.get("owner_dept") or "").strip()
            obj.sensitivity = request.POST.get("sensitivity") or "normal"
            obj.remark = (request.POST.get("remark") or "").strip()
            obj.save()

            upload = request.FILES.get("file")
            if upload:
                try:
                    f = evidence_store.save_upload(obj, upload, request.user)
                    dup = evidence_store.duplicate_hint(obj, f.sha256)
                    if dup:
                        messages.warning(request, f"提示：同一任务内已存在相同文件（{dup}）")
                except evidence_store.UploadError as exc:
                    messages.error(request, str(exc))

            if target_row is not None:
                EvidenceLink.objects.get_or_create(
                    evidence=obj, assess_item=target_row, defaults={"created_by": request.user}
                )
                messages.success(request, f"证据 {obj.evidence_no} 已保存并关联到 {target_row.item.code}")
                return redirect(f"/assessments/{target_row.assessment_id}/fill/?row={target_row.pk}")

            messages.success(request, f"证据 {obj.evidence_no} 已保存")
            return redirect("evidence_detail", pk=obj.pk)

    from ..models import Class as SecClass
    from ..models import EVIDENCE_CATEGORY_CHOICES
    classes = SecClass.objects.none()
    if assessment:
        classes = SecClass.objects.filter(std_version=assessment.std_version).order_by("code")
    return render(request, "evidence_form.html", {
        "obj": obj, "assessment": assessment, "assessments": _assessments(request.user),
        "classes": classes, "link_row": link_row,
        "categories": EVIDENCE_CATEGORY_CHOICES,
    })


@assessor_required
def evidence_detail(request, pk):
    obj = get_object_or_404(Evidence.objects.select_related("assessment", "sec_class"), pk=pk)
    return render(request, "evidence_detail.html", {
        "obj": obj,
        "files": obj.files.filter(is_deleted=False).order_by("-is_primary", "id"),
        "links": obj.links.select_related("assess_item__item", "assess_item__control"),
        "rows": obj.assessment.rows.select_related("item").order_by("item__code"),
        "cfg": SystemConfig.get_solo(),
    })


@assessor_required
def evidence_upload(request, pk):
    obj = get_object_or_404(Evidence, pk=pk)
    if request.method == "POST":
        uploads = request.FILES.getlist("files")
        if not uploads:
            messages.error(request, "未选择文件")
        done = 0
        for upload in uploads:
            try:
                f = evidence_store.save_upload(obj, upload, request.user)
                done += 1
                dup = evidence_store.duplicate_hint(obj, f.sha256)
                if dup:
                    messages.warning(request, f"提示：同一任务内已存在相同文件（{dup}）")
            except evidence_store.UploadError as exc:
                messages.error(request, f"{upload.name}：{exc}")
        if done:
            messages.success(request, f"已上传 {done} 个附件")
    return redirect("evidence_detail", pk=obj.pk)


@assessor_required
def file_download(request, pk):
    f = get_object_or_404(EvidenceFile, pk=pk, is_deleted=False)
    path = Path(settings.MEDIA_ROOT) / f.file_path
    if not path.exists():
        raise Http404("文件不存在或已被清理")
    return FileResponse(open(path, "rb"), as_attachment=True, filename=f.original_name)


@assessor_required
def file_delete(request, pk):
    f = get_object_or_404(EvidenceFile, pk=pk)
    if request.method == "POST":
        f.is_deleted = True
        f.save(update_fields=["is_deleted"])
        messages.success(request, "附件已移除（物理文件保留，避免报告引用断链）")
        return redirect("evidence_detail", pk=f.evidence_id)
    return render(request, "confirm_delete.html", {
        "obj": f, "title": "移除附件",
        "warning": f"确认移除附件「{f.original_name}」？物理文件会保留，仅从证据中移除。",
        "cancel_url": "evidence_detail",
        "cancel_args": f.evidence_id,
    })


@assessor_required
def evidence_void(request, pk):
    obj = get_object_or_404(Evidence, pk=pk)
    if request.method == "POST":
        reason = (request.POST.get("void_reason") or "").strip()
        if not reason:
            messages.error(request, "作废理由必填")
        else:
            obj.status = "void"
            obj.void_reason = reason[:300]
            obj.save(update_fields=["status", "void_reason", "updated_at"])
            messages.success(request, f"证据 {obj.evidence_no} 已作废，编号保留不回收")
            return redirect("evidence_detail", pk=obj.pk)
    return render(request, "evidence_void.html", {"obj": obj})


@assessor_required
def link_add(request, pk):
    """把证据关联到测评项（证据详情页表单）。"""
    obj = get_object_or_404(Evidence, pk=pk)
    if request.method == "POST":
        item_id = request.POST.get("assess_item") or ""
        note = (request.POST.get("note") or "").strip()
        row = obj.assessment.rows.select_related("item").filter(pk=item_id).first()
        if row is None:
            messages.error(request, "请选择本任务下的测评项")
        else:
            _, created = EvidenceLink.objects.get_or_create(
                evidence=obj, assess_item=row,
                defaults={"note": note[:300], "created_by": request.user},
            )
            messages.success(request, "已关联" if created else "该关联已存在")
        return redirect("evidence_detail", pk=obj.pk)
    return redirect("evidence_detail", pk=obj.pk)


@assessor_required
def link_delete(request, pk):
    link = get_object_or_404(EvidenceLink, pk=pk)
    evidence_id = link.evidence_id
    if request.method == "POST":
        link.delete()
        messages.success(request, "关联已解除（证据本身保留）")
    return redirect("evidence_detail", pk=evidence_id)
