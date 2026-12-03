"""证据附件存储（说明书 2.5）。"""
import hashlib
import os
import uuid
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from ..models import EvidenceFile, SystemConfig

MIME_GUESS = {
    "pdf": "application/pdf",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "gif": "image/gif",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xls": "application/vnd.ms-excel",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "ppt": "application/vnd.ms-powerpoint",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "txt": "text/plain",
    "csv": "text/csv",
    "zip": "application/zip",
    "rar": "application/vnd.rar",
    "7z": "application/x-7z-compressed",
}


class UploadError(Exception):
    """上传校验失败。"""


def _ext(filename: str) -> str:
    return os.path.splitext(filename)[1].lower().lstrip(".")


def check_file(upload) -> None:
    cfg = SystemConfig.get_solo()
    ext = _ext(upload.name)
    if ext not in cfg.ext_list:
        raise UploadError(f"不支持的文件类型 .{ext}，允许：{cfg.upload_ext_whitelist}")
    if upload.size > cfg.upload_max_size * 1024 * 1024:
        raise UploadError(f"文件超过 {cfg.upload_max_size}MB 上限")


def save_upload(evidence, upload, user) -> EvidenceFile:
    """UUID 重命名落盘 + SHA-256 去重提示，返回附件行。"""
    check_file(upload)

    now = timezone.now()
    rel_dir = Path("evidence") / str(now.year) / f"{now.month:02d}"
    abs_dir = Path(settings.MEDIA_ROOT) / rel_dir
    abs_dir.mkdir(parents=True, exist_ok=True)

    ext = _ext(upload.name)
    stored = f"{uuid.uuid4().hex}.{ext}" if ext else uuid.uuid4().hex
    rel_path = (rel_dir / stored).as_posix()
    abs_path = abs_dir / stored

    digest = hashlib.sha256()
    with open(abs_path, "wb") as fh:
        for chunk in upload.chunks():
            fh.write(chunk)
            digest.update(chunk)

    is_first = not evidence.files.filter(is_deleted=False).exists()
    return EvidenceFile.objects.create(
        evidence=evidence,
        file_path=rel_path,
        original_name=upload.name[:300],
        file_size=upload.size,
        mime=MIME_GUESS.get(ext, getattr(upload, "content_type", "") or "application/octet-stream"),
        sha256=digest.hexdigest(),
        is_primary=is_first,
        uploaded_by=user,
    )


def duplicate_hint(evidence, sha256: str) -> str:
    """同一任务内同哈希的其他证据号，用于页面提示（不阻断上传）。"""
    dup = (
        EvidenceFile.objects.filter(
            evidence__assessment_id=evidence.assessment_id,
            sha256=sha256,
            is_deleted=False,
        )
        .exclude(evidence_id=evidence.id)
        .select_related("evidence")
        .first()
    )
    return dup.evidence.evidence_no if dup else ""
