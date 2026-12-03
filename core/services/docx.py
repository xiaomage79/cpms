"""最小 DOCX 生成器：直接拼 OOXML，不引入第三方依赖。

body 里的换行会拆成多个段落，便于写制度模板这种多段文本。
演示数据（core/demo_files.py）与制度模板下载共用这一实现。
"""
import io
import zipfile
from xml.sax.saxutils import escape

_DOCX_CT = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>
</Types>"""

_DOCX_RELS = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>
</Relationships>"""

_W_NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
         'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')


def _wp(text: str, *, bold=False, size=None, align=None, spacing=None) -> str:
    ppr = ""
    if align or spacing:
        ppr = "<w:pPr>" + (f'<w:jc w:val="{align}"/>' if align else "")
        ppr += (f'<w:spacing w:before="{spacing}" w:after="{spacing}"/>' if spacing else "") + "</w:pPr>"
    rpr = '<w:rPr><w:rFonts w:ascii="Times New Roman" w:eastAsia="宋体"/>'
    if bold:
        rpr += "<w:b/>"
    if size:
        rpr += f'<w:sz w:val="{size}"/><w:szCs w:val="{size}"/>'
    rpr += "</w:rPr>"
    return (f"<w:p>{ppr}<w:r>{rpr}"
            f'<w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>')


def build_docx(title: str, sections, subtitle: str = "") -> bytes:
    """sections: [(head, body)]；body 中的换行拆成独立段落。"""
    body = [_wp(title, bold=True, size=32, align="center", spacing=120)]
    if subtitle:
        body.append(_wp(subtitle, size=20, align="center", spacing=60))
    for head, text in sections:
        if head:
            body.append(_wp(head, bold=True, size=24, spacing=80))
        for line in str(text).split("\n"):
            body.append(_wp(line, size=21))
    document = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f"<w:document {_W_NS}><w:body>"
        + "".join(body)
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
          '<w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/></w:sectPr>'
          "</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", _DOCX_CT)
        zf.writestr("_rels/.rels", _DOCX_RELS)
        zf.writestr("word/document.xml", document)
    return buf.getvalue()
