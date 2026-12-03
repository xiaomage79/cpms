"""信息中心原文附件与品牌 logo 的存储。

法规 / 标准原文：落盘 `media/docs/{law|standard}/<uuid>.<ext>`，不回显原文件名到路径，
下载时按 `document_name` 还原（与证据附件同一套防目录穿越思路）。
品牌 logo：固定名 `branding/logo.<ext>`，换图先删旧文件——Windows 上文件被占用会删不掉，
因此上传前先关句柄，只做 unlink。
"""
import os
import uuid
from pathlib import Path

from django.conf import settings
from django.utils import timezone

DOC_EXTS = {"pdf", "doc", "docx", "txt", "md", "html", "htm", "ofd"}
LOGO_EXTS = {"png", "jpg", "jpeg", "svg", "webp"}
LOGO_MAX_MB = 2

DOC_MIME = {
    "pdf": "application/pdf",
    "doc": "application/msword",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
    "html": "text/html; charset=utf-8",
    "htm": "text/html; charset=utf-8",
    "ofd": "application/ofd",
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "svg": "image/svg+xml",
    "webp": "image/webp",
}


class FileError(Exception):
    """上传校验失败。"""


def _ext(name: str) -> str:
    return os.path.splitext(name)[1].lower().lstrip(".")


def _abs(rel: str) -> Path:
    return Path(settings.MEDIA_ROOT) / rel


# ---------------------------------------------------------------- 法规 / 标准原文
def check_doc(upload, max_mb: int = 50) -> None:
    ext = _ext(upload.name)
    if ext not in DOC_EXTS:
        raise FileError(f"不支持的文件类型 .{ext}，允许：{'、'.join(sorted(DOC_EXTS))}")
    if upload.size > max_mb * 1024 * 1024:
        raise FileError(f"文件超过 {max_mb}MB 上限")


def save_doc(obj, upload, kind: str) -> object:
    """kind: law / standard / policy。写入 document_* 四个字段并保存。"""
    check_doc(upload)
    return save_bytes(obj, upload.name, b"".join(upload.chunks()), kind)


def save_bytes(obj, filename: str, data: bytes, kind: str, max_mb: int = 50) -> object:
    """按字节写入附件，供内部生成的文件（如演示正文）复用同一套落盘规则。"""
    ext = _ext(filename)
    if ext not in DOC_EXTS:
        raise FileError(f"不支持的文件类型 .{ext}，允许：{'、'.join(sorted(DOC_EXTS))}")
    if len(data) > max_mb * 1024 * 1024:
        raise FileError(f"文件超过 {max_mb}MB 上限")

    rel_dir = Path("docs") / kind
    (Path(settings.MEDIA_ROOT) / rel_dir).mkdir(parents=True, exist_ok=True)

    stored = f"{uuid.uuid4().hex}.{ext}" if ext else uuid.uuid4().hex
    rel_path = (rel_dir / stored).as_posix()

    with open(_abs(rel_path), "wb") as fh:
        fh.write(data)

    old = obj.document_path
    obj.document_path = rel_path
    obj.document_name = filename[:300]
    obj.document_size = len(data)
    obj.document_uploaded_at = timezone.now()
    obj.save(update_fields=["document_path", "document_name", "document_size", "document_uploaded_at"])
    if old and old != rel_path:
        try:
            _abs(old).unlink()
        except OSError:
            pass
    return obj


def clear_doc(obj) -> object:
    old = obj.document_path
    obj.document_path = ""
    obj.document_name = ""
    obj.document_size = 0
    obj.document_uploaded_at = None
    obj.save(update_fields=["document_path", "document_name", "document_size", "document_uploaded_at"])
    if old:
        try:
            _abs(old).unlink()
        except OSError:
            pass
    return obj


def doc_abspath(obj) -> Path | None:
    if not obj.document_path:
        return None
    p = _abs(obj.document_path)
    return p if p.exists() else None


def mime_of(name: str) -> str:
    return DOC_MIME.get(_ext(name), "application/octet-stream")


# ---------------------------------------------------------------- 品牌 logo
def save_logo(upload) -> str:
    ext = _ext(upload.name)
    if ext not in LOGO_EXTS:
        raise FileError(f"logo 仅支持 {'、'.join(sorted(LOGO_EXTS))}")
    if upload.size > LOGO_MAX_MB * 1024 * 1024:
        raise FileError(f"logo 不得超过 {LOGO_MAX_MB}MB")

    rel_dir = Path("branding")
    abs_dir = Path(settings.MEDIA_ROOT) / rel_dir
    abs_dir.mkdir(parents=True, exist_ok=True)

    # 换图先删同类旧文件（扩展名可能不同）
    for old in abs_dir.glob("logo.*"):
        try:
            old.unlink()
        except OSError:
            pass

    stored = f"logo.{ext}"
    with open(abs_dir / stored, "wb") as fh:
        for chunk in upload.chunks():
            fh.write(chunk)
    return stored


def clear_logo() -> None:
    abs_dir = Path(settings.MEDIA_ROOT) / "branding"
    for old in abs_dir.glob("logo.*"):
        try:
            old.unlink()
        except OSError:
            pass


def logo_abspath(filename: str) -> Path | None:
    if not filename:
        return None
    p = _abs(str(Path("branding") / filename))
    return p if p.exists() else None
