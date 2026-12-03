"""信息中心：法律法规、行业标准。

口径与参考项目一致——法规按文号与效力维护，标准按编号与主题维护，两者分开建表。
全部登录角色可看；新增 / 编辑 / 删除 / 原文上传仅管理员（下载对全部登录用户开放）。
原文不经 /media/ 公开，由受保护的下载视图输出，中文名用 RFC 5987 编码。
"""
from urllib.parse import quote

from django.contrib import messages
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from ..models import (
    LAW_STATUS_CHOICES,
    LAW_TYPE_CHOICES,
    STANDARD_STATUS_CHOICES,
    STANDARD_TOPIC_CHOICES,
    IndustryStandard,
    LawRegulation,
)
from ..permissions import admin_required
from ..services import files as file_service


def _attachment(name: str, ascii_fallback: str) -> str:
    quoted = quote(name)
    return f"attachment; filename=\"{ascii_fallback}\"; filename*=UTF-8''{quoted}"


def _download(obj, fallback: str):
    path = file_service.doc_abspath(obj)
    if path is None:
        raise Http404("原文不存在")
    data = path.read_bytes()
    resp = HttpResponse(data, content_type=file_service.mime_of(obj.document_name or path.name))
    resp["Content-Disposition"] = _attachment(obj.document_name or path.name, fallback)
    return resp


def _date(value):
    return value or None


# ---------------------------------------------------------------- 法律法规
def law_list(request):
    q = (request.GET.get("q") or "").strip()
    law_type = request.GET.get("type") or ""
    status = request.GET.get("status") or ""
    qs = LawRegulation.objects.filter(is_deleted=False)
    if q:
        qs = qs.filter(name__icontains=q) | qs.filter(doc_no__icontains=q)
    if law_type:
        qs = qs.filter(law_type=law_type)
    if status:
        qs = qs.filter(status=status)
    return render(request, "law_list.html", {
        "rows": qs.order_by("-publish_date", "name"),
        "q": q, "law_type": law_type, "status": status,
        "types": LAW_TYPE_CHOICES, "statuses": LAW_STATUS_CHOICES,
        "total": LawRegulation.objects.filter(is_deleted=False).count(),
        "need_verify": LawRegulation.objects.filter(is_deleted=False, need_verify=True).count(),
    })


@admin_required
def law_form(request, pk=None):
    obj = get_object_or_404(LawRegulation, pk=pk) if pk else None
    if request.method == "POST":
        name = (request.POST.get("name") or "").strip()
        if not name:
            messages.error(request, "法规名称必填")
        else:
            if obj is None:
                obj = LawRegulation()
            obj.name = name
            obj.doc_no = (request.POST.get("doc_no") or "").strip()
            obj.law_type = request.POST.get("law_type") or "law"
            obj.issuer = (request.POST.get("issuer") or "").strip()
            obj.publish_date = _date(request.POST.get("publish_date"))
            obj.effective_date = _date(request.POST.get("effective_date"))
            obj.status = request.POST.get("status") or "effective"
            obj.summary = (request.POST.get("summary") or "").strip()
            obj.relation = (request.POST.get("relation") or "").strip()
            obj.source_url = (request.POST.get("source_url") or "").strip()
            obj.need_verify = request.POST.get("need_verify") == "on"
            obj.save()
            upload = request.FILES.get("document")
            if upload:
                try:
                    file_service.save_doc(obj, upload, "law")
                except file_service.FileError as exc:
                    messages.error(request, f"原文上传失败：{exc}")
            messages.success(request, f"法规「{obj.name}」已保存")
            return redirect("law_list")
    return render(request, "law_form.html", {
        "obj": obj, "types": LAW_TYPE_CHOICES, "statuses": LAW_STATUS_CHOICES,
    })


@admin_required
def law_delete(request, pk):
    obj = get_object_or_404(LawRegulation, pk=pk)
    if request.method == "POST":
        obj.is_deleted = True
        obj.save(update_fields=["is_deleted"])
        messages.success(request, f"法规「{obj.name}」已删除")
        return redirect("law_list")
    return render(request, "confirm_delete.html", {
        "obj": obj, "title": "删除法律法规",
        "warning": f"确认删除法规「{obj.name}」？逻辑删除，原文文件保留。",
        "cancel_url": "law_list",
    })


def law_document(request, pk):
    obj = get_object_or_404(LawRegulation, pk=pk)
    return _download(obj, f"law-{obj.pk}")


@admin_required
def law_document_delete(request, pk):
    obj = get_object_or_404(LawRegulation, pk=pk)
    if request.method == "POST":
        file_service.clear_doc(obj)
        messages.success(request, "原文已移除")
    return redirect("law_edit", pk=obj.pk)


# ---------------------------------------------------------------- 行业标准
def standard_list(request):
    q = (request.GET.get("q") or "").strip()
    topic = request.GET.get("topic") or ""
    status = request.GET.get("status") or ""
    qs = IndustryStandard.objects.filter(is_deleted=False)
    if q:
        qs = qs.filter(code__icontains=q) | qs.filter(name__icontains=q)
    if topic:
        qs = qs.filter(topic=topic)
    if status:
        qs = qs.filter(status=status)
    return render(request, "standard_list.html", {
        "rows": qs.order_by("code"),
        "q": q, "topic": topic, "status": status,
        "topics": STANDARD_TOPIC_CHOICES, "statuses": STANDARD_STATUS_CHOICES,
        "total": IndustryStandard.objects.filter(is_deleted=False).count(),
        "need_verify": IndustryStandard.objects.filter(is_deleted=False, need_verify=True).count(),
    })


@admin_required
def standard_form(request, pk=None):
    obj = get_object_or_404(IndustryStandard, pk=pk) if pk else None
    if request.method == "POST":
        code = (request.POST.get("code") or "").strip()
        name = (request.POST.get("name") or "").strip()
        if not code or not name:
            messages.error(request, "标准编号与名称必填")
        elif IndustryStandard.objects.filter(code=code).exclude(pk=pk).exists():
            messages.error(request, f"标准编号「{code}」已存在")
        else:
            if obj is None:
                obj = IndustryStandard()
            obj.code = code
            obj.name = name
            obj.topic = request.POST.get("topic") or "baseline"
            obj.issuer = (request.POST.get("issuer") or "").strip()
            obj.publish_date = _date(request.POST.get("publish_date"))
            obj.effective_date = _date(request.POST.get("effective_date"))
            obj.status = request.POST.get("status") or "current"
            obj.relation = (request.POST.get("relation") or "").strip()
            obj.tags = (request.POST.get("tags") or "").strip()
            obj.source_url = (request.POST.get("source_url") or "").strip()
            obj.need_verify = request.POST.get("need_verify") == "on"
            obj.save()
            upload = request.FILES.get("document")
            if upload:
                try:
                    file_service.save_doc(obj, upload, "standard")
                except file_service.FileError as exc:
                    messages.error(request, f"原文上传失败：{exc}")
            messages.success(request, f"标准「{obj.code}」已保存")
            return redirect("standard_list")
    return render(request, "standard_form.html", {
        "obj": obj, "topics": STANDARD_TOPIC_CHOICES, "statuses": STANDARD_STATUS_CHOICES,
    })


@admin_required
def standard_delete(request, pk):
    obj = get_object_or_404(IndustryStandard, pk=pk)
    if request.method == "POST":
        obj.is_deleted = True
        obj.save(update_fields=["is_deleted"])
        messages.success(request, f"标准「{obj.code}」已删除")
        return redirect("standard_list")
    return render(request, "confirm_delete.html", {
        "obj": obj, "title": "删除行业标准",
        "warning": f"确认删除标准「{obj.code} {obj.name}」？逻辑删除，原文文件保留。",
        "cancel_url": "standard_list",
    })


def standard_document(request, pk):
    obj = get_object_or_404(IndustryStandard, pk=pk)
    return _download(obj, f"standard-{obj.pk}")


@admin_required
def standard_document_delete(request, pk):
    obj = get_object_or_404(IndustryStandard, pk=pk)
    if request.method == "POST":
        file_service.clear_doc(obj)
        messages.success(request, "原文已移除")
    return redirect("standard_edit", pk=obj.pk)
