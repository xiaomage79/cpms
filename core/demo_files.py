"""演示用样例文件生成器（docx / xlsx / pdf），只在 seed_demo 中使用。

docx 直接拼最小 OOXML 包，pdf 直接拼最小 PDF 结构，均不引入额外依赖；
xlsx 用已安装的 openpyxl。生成结果全部走 evidence_store.save_upload 落盘，
因此大小、扩展名、哈希、UUID 重命名与手工上传完全一致。
"""
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from .services.docx import build_docx

# ---------------------------------------------------------------- docx
# OOXML 拼装与制度模板共用 core/services/docx.py，此处仅保留演示调用口径
def make_docx(spec: dict) -> bytes:
    """spec: {title: str, sections: [(head, body), ...]}"""
    return build_docx(spec.get("title", ""), spec.get("sections", []))


# ---------------------------------------------------------------- xlsx
def make_xlsx(spec: dict) -> bytes:
    """spec: {sheet: str, headers: [...], rows: [[...], ...]}"""
    wb = Workbook()
    ws = wb.active
    ws.title = (spec.get("sheet") or "Sheet1")[:31]

    headers = spec.get("headers") or []
    rows = spec.get("rows") or []
    ws.append(headers)
    head_font = Font(bold=True, color="FFFFFF")
    head_fill = PatternFill("solid", fgColor="4A5568")
    for cell in ws[1]:
        cell.font = head_font
        cell.fill = head_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for row in rows:
        ws.append(row)

    for idx, _ in enumerate(headers, start=1):
        width = 10
        for row in [headers] + rows:
            val = row[idx - 1] if idx - 1 < len(row) else ""
            width = max(width, min(len(str(val)) * 2 + 4, 46))
        ws.column_dimensions[ws.cell(row=1, column=idx).column_letter].width = width
    ws.freeze_panes = "A2"

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- pdf
def _pdf_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(spec: dict) -> bytes:
    """单页 A4 PDF，仅用内置 Helvetica，内容限 ASCII。"""
    lines = [_pdf_escape(str(x)) for x in (spec.get("lines") or [])]
    title = _pdf_escape(str(spec.get("title", "")))

    ops = ["BT", "/F1 16 Tf", "60 780 Td", f"({title}) Tj", "/F1 10 Tf", "0 -30 Td"]
    for line in lines:
        ops.append(f"({line}) Tj")
        ops.append("0 -15 Td")
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1", "replace")

    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
    ]

    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref_pos = len(out)
    out += b"xref\n0 %d\n" % (len(objs) + 1)
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref_pos)
    return bytes(out)


BUILDERS = {"docx": make_docx, "xlsx": make_xlsx, "pdf": make_pdf}
