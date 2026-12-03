"""测评报告数据装配 + Word/PDF 导出（V3.2）。

简版：沿用当前 report.html 的结论 / 分类 / 控制点 / 差距 / 证据清单五段式；
完整版：按 GB/T 28448-2019 章节习惯组织——概述、测评对象与方法、单项测评结果、
整体测评、风险分析、测评结论、附件清单。

导出只写响应字节，不改数据库。
"""
import io
from decimal import Decimal

from django.utils import timezone

from ..models import SystemConfig
from . import extras
from . import scoring

# 制度 / 流程 / 人员 / 审批单材料：基础版由 extras 返回空列表
policy_service = extras.policies
process_service = extras.processes
run_service = extras.runs
staff_service = extras.staff

_RESULT_LABEL = {"": "未判定", "conform": "符合", "partial": "部分符合",
                 "nonconform": "不符合", "na": "不适用"}


def _fmt(value, digits=4):
    if value is None:
        return "—"
    if isinstance(value, Decimal):
        return f"{float(value):.{digits}f}"
    return str(value)


def build_context(assessment) -> dict:
    """装配报告上下文，HTML / Word / PDF 共用。"""
    data = scoring.recalculate(assessment, commit=False)
    classes = sorted(data["classes"].values(),
                     key=lambda x: x["class"].code)
    controls = sorted(data["controls"].values(), key=lambda x: x["control"].code)
    cfg = SystemConfig.get_solo()
    for c in controls:
        if c["rate"] is None:
            c["verdict"] = "全部不适用"
        elif c["unfinished"]:
            c["verdict"] = "未完成"
        elif c["rate"] >= cfg.conform_threshold:
            c["verdict"] = "符合"
        elif c["rate"] >= cfg.basic_threshold:
            c["verdict"] = "基本符合"
        else:
            c["verdict"] = "不符合"

    rows = assessment.rows.select_related("item", "control", "sec_class").order_by("item__code")
    item_rows = [{
        "code": r.item.code,
        "clause": r.item.clause_no or "—",
        "title": r.item.title,
        "requirement": r.item.requirement,
        "result": _RESULT_LABEL.get(r.result, r.result or "未判定"),
        "measure": r.measure_text or "—",
        "evidence": r.evidence_desc or "—",
        "applicable": "是" if r.is_applicable else "否",
        "na_reason": r.na_reason or "",
    } for r in rows]

    gaps = assessment.gaps.select_related("assess_item__item", "close_evidence").order_by("gap_no")
    evidences = assessment.evidences.prefetch_related("files", "links").order_by("evidence_no")
    return {
        "a": assessment,
        "data": data,
        "classes": classes,
        "controls": controls,
        "item_rows": item_rows,
        "gaps": list(gaps),
        "evidences": list(evidences),
        "policy_evidences": policy_service.evidence_docs(assessment),
        "process_evidences": process_service.evidence_docs(assessment),
        "staff_evidences": staff_service.evidence_docs(assessment),
        "run_evidences": run_service.run_evidence_docs(assessment),
        "score": scoring.percent(data["total_rate"]),
        "today": timezone.now().date(),
        "agency": cfg.agency_name,
        "cfg": cfg,
    }


# ---------------------------------------------------------------- DOCX
def _set_font(run, size=10.5, bold=False):
    from docx.oxml.ns import qn
    run.font.size = None
    run.font.name = "宋体"
    run.font.bold = bold
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        from docx.oxml import OxmlElement
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), "宋体")
    rfonts.set(qn("w:ascii"), "Times New Roman")
    from docx.shared import Pt
    run.font.size = Pt(size)


def _para(doc, text, *, size=10.5, bold=False, align=None, space_after=4):
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    p = doc.add_paragraph()
    if align == "center":
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = None
    r = p.add_run(str(text or ""))
    _set_font(r, size, bold)
    return p


def _heading(doc, text, level=1):
    p = doc.add_paragraph()
    r = p.add_run(str(text))
    _set_font(r, 14 if level == 1 else 12, True)
    p.paragraph_format.space_before = None
    p.paragraph_format.space_after = None
    return p


def _table(doc, headers, rows, widths=None):
    from docx.shared import Cm
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    for i, h in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.text = ""
        _set_font(cell.paragraphs[0].add_run(str(h)), 9, True)
    for row in rows:
        cells = t.add_row().cells
        for i, value in enumerate(row):
            cells[i].text = ""
            _set_font(cells[i].paragraphs[0].add_run("" if value is None else str(value)), 9)
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    return t


def _docx_base(title: str, subtitle: str):
    from docx import Document
    from docx.shared import Cm
    doc = Document()
    for section in doc.sections:
        section.top_margin = Cm(2.2)
        section.bottom_margin = Cm(2.2)
        section.left_margin = Cm(2.5)
        section.right_margin = Cm(2.5)
    _para(doc, title, size=18, bold=True, align="center")
    _para(doc, subtitle, size=10.5, align="center")
    return doc


def build_docx(ctx: dict, full: bool = False) -> bytes:
    a = ctx["a"]
    title = "网络安全等级保护测评报告"
    subtitle = ("完整版（GB/T 28448 结构）" if full else "简版") + f"　{a.code}　{ctx['today']}"
    doc = _docx_base(title, subtitle)
    data = ctx["data"]

    if full:
        _heading(doc, "1 测评概述")
        _table(doc, ["项目", "内容"], [
            ["被测系统", f"{a.system.name}（{a.system.code}）"],
            ["所属单位", a.system.unit.name],
            ["安全保护等级", f"第 {a.level} 级"],
            ["任务编号 / 类型", f"{a.code} / {a.get_assess_type_display()}"],
            ["测评机构", ctx["agency"] or "—"],
            ["依据标准", f"{a.std_version.std_no} {a.std_version.name}；GB/T 28448-2019"],
            ["测评起止", f"{a.start_date or '—'} ~ {a.end_date or '—'}"],
            ["扩展要求", a.extension_types or "通用要求"],
        ], widths=[4, 12])
        _heading(doc, "2 测评对象、方法与过程", 2)
        _para(doc, "测评对象为上述定级对象及其承载的应用、主机/网络/安全设备与管理活动；"
                   "测评方式为访谈、核查与测试验证相结合，判定结果由测评项填报推导，不手工调分。")
        _para(doc, f"测评项统计：纳入 {data['counts']['total']} 项，适用 {data['counts']['applicable']} 项；"
                   f"符合 {data['counts']['conform']}、部分符合 {data['counts']['partial']}、"
                   f"不符合 {data['counts']['nonconform']}、不适用 {data['counts']['na']}、"
                   f"未判定 {data['counts']['unjudged']}。")
        _heading(doc, "3 单项测评结果", 2)
        _para(doc, "下表按安全类与控制点列出单项测评的判定结果；逐条测评项见本章明细。")
        _table(doc, ["安全类", "适用", "符合", "部分", "不符合", "得分率"],
               [[f"{c['class'].code} {c['class'].name}", c["applicable"], c["conform"],
                 c["partial"], c["nonconform"], _fmt(c["rate"])] for c in ctx["classes"]])
        _para(doc, "")
        _table(doc, ["控制点", "判定", "适用项", "得分率"],
               [[f"{c['control'].code} {c['control'].name}", c["verdict"],
                 c["applicable"], _fmt(c["rate"])] for c in ctx["controls"]])
        _para(doc, "")
        _table(doc, ["编号", "条款号", "测评项", "判定", "安全措施", "证据描述"],
               [[r["code"], r["clause"], r["title"], r["result"],
                 r["measure"][:200], r["evidence"][:200]] for r in ctx["item_rows"]],
               widths=[2.6, 2.0, 3.6, 1.8, 3.2, 3.2])
        _heading(doc, "4 整体测评", 2)
        _para(doc, "整体测评从安全控制点、控制点间关联和区域间关联三个层面进行："
                   "各安全类得分率见第 3 章；控制点间关联按同安全类内措施互补性核对；"
                   "区域间关联按边界防护、通信网络与计算环境的衔接关系核对。")
        _heading(doc, "5 安全风险分析与整改建议", 2)
        _table(doc, ["编号", "风险", "测评项", "差距描述", "整改建议", "状态"],
               [[g.gap_no, g.risk_label, g.assess_item.item.code,
                 g.description[:220], (g.suggestion or "—")[:220], g.status_label]
                for g in ctx["gaps"]] or [["—", "—", "—", "无", "—", "—"]])
        _heading(doc, "6 测评结论", 2)
        _table(doc, ["项目", "内容"], [
            ["综合得分率", ctx["score"]],
            ["结论档位", a.conclusion_label],
            ["关键项一票否决", "是" if data.get("key_veto") else "否"],
            ["说明", "结论由系统按配置阈值计算，仅供参考；正式结论以测评机构出具报告为准。"],
        ], widths=[4, 12])
    else:
        _table(doc, ["项目", "内容"], [
            ["定级对象", f"{a.system.name}（{a.system.code}）"],
            ["所属单位", a.system.unit.name],
            ["安全保护等级", f"第 {a.level} 级"],
            ["任务编号", a.code],
            ["测评类型", a.get_assess_type_display()],
            ["依据标准", f"{a.std_version.std_no} {a.std_version.name}"],
        ], widths=[4, 12])
        _heading(doc, "一、测评结论")
        _table(doc, ["项目", "内容"], [
            ["综合得分率", ctx["score"]],
            ["结论档位", a.conclusion_label],
            ["统计口径", f"纳入 {data['counts']['total']} 项，适用 {data['counts']['applicable']} 项；"
                       f"符合 {data['counts']['conform']}、部分 {data['counts']['partial']}、"
                       f"不符合 {data['counts']['nonconform']}、不适用 {data['counts']['na']}。"],
        ], widths=[4, 12])
        _heading(doc, "二、各类得分率")
        _table(doc, ["安全类", "适用", "得分率"],
               [[f"{c['class'].code} {c['class'].name}", c["applicable"], _fmt(c["rate"])]
                for c in ctx["classes"]])
        _heading(doc, "三、控制点判定")
        _table(doc, ["控制点", "判定", "得分率"],
               [[f"{c['control'].code} {c['control'].name}", c["verdict"], _fmt(c["rate"])]
                for c in ctx["controls"]])
        _heading(doc, "四、差距与整改建议")
        _table(doc, ["编号", "测评项", "风险", "差距描述", "整改建议"],
               [[g.gap_no, g.assess_item.item.code, g.risk_label,
                 g.description[:220], (g.suggestion or "—")[:220]] for g in ctx["gaps"]]
               or [["—", "—", "—", "无", "—"]])

    _heading(doc, "附录 A 证据材料清单", 2)
    _table(doc, ["编号", "名称", "类别", "附件数", "关联项"],
           [[e.evidence_no, e.name, e.category_label, e.files.filter(is_deleted=False).count(),
             e.links.count()] for e in ctx["evidences"]] or [["—", "无", "—", "0", "0"]])
    for label, key in (("制度管理材料", "policy_evidences"), ("人员管理材料", "staff_evidences"),
                       ("审批流程单", "run_evidences"), ("业务流程", "process_evidences")):
        rows = ctx[key]
        if not rows:
            continue
        _para(doc, f"补充证据：{label}（不计入证据编号）", bold=True)
        _table(doc, ["编号", "名称", "依据条款数"],
               [[getattr(r["doc"], "code", "") or f"RUN-{r['doc'].pk}",
                 getattr(r["doc"], "name", None) or getattr(r["doc"], "title", None)
                 or getattr(r["doc"], "person_name", ""), r["items"]] for r in rows])

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------- PDF
def build_pdf(ctx: dict, full: bool = False) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    from xml.sax.saxutils import escape

    if "STSong-Light" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    FONT = "STSong-Light"
    H1 = ParagraphStyle("h1", fontName=FONT, fontSize=16, leading=22, alignment=TA_CENTER,
                        spaceAfter=10)
    H2 = ParagraphStyle("h2", fontName=FONT, fontSize=12, leading=18, spaceBefore=10, spaceAfter=6)
    BODY = ParagraphStyle("body", fontName=FONT, fontSize=9, leading=13, wordWrap="CJK")
    CELL = ParagraphStyle("cell", fontName=FONT, fontSize=8, leading=11, wordWrap="CJK")

    def P(text, style=BODY):
        return Paragraph(escape(str(text or "")), style)

    def T(headers, rows, widths=None):
        data_rows = [[P(h, CELL) for h in headers]]
        for row in rows:
            data_rows.append([P(v, CELL) for v in row])
        table = Table(data_rows, colWidths=widths, repeatRows=1, hAlign="LEFT")
        table.setStyle(TableStyle([
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9aa5b1")),
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef7")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]))
        return table

    a = ctx["a"]
    data = ctx["data"]
    story = [
        P("网络安全等级保护测评报告", H1),
        P(("完整版（GB/T 28448 结构）" if full else "简版")
          + f"　{a.code}　{ctx['today']}", BODY),
        Spacer(1, 8),
    ]

    if full:
        story.append(P("1 测评概述", H2))
        story.append(T(["项目", "内容"], [
            ["被测系统", f"{a.system.name}（{a.system.code}）"],
            ["所属单位", a.system.unit.name],
            ["安全保护等级", f"第 {a.level} 级"],
            ["任务编号 / 类型", f"{a.code} / {a.get_assess_type_display()}"],
            ["测评机构", ctx["agency"] or "—"],
            ["依据标准", f"{a.std_version.std_no}；GB/T 28448-2019"],
        ], [3.5 * cm, 12 * cm]))
        story.append(P("2 测评对象、方法与过程", H2))
        story.append(P("测评对象为上述定级对象及其承载的应用、设备与管理活动；采用访谈、核查与测试验证相结合，"
                       "判定结果由填报推导，不手工调分。"))
        story.append(P("3 单项测评结果", H2))
        story.append(T(["安全类", "适用", "符合", "部分", "不符合", "得分率"],
                       [[f"{c['class'].code} {c['class'].name}", c["applicable"], c["conform"],
                         c["partial"], c["nonconform"], _fmt(c["rate"])] for c in ctx["classes"]]))
        story.append(Spacer(1, 6))
        story.append(T(["编号", "条款号", "测评项", "判定", "安全措施"],
                       [[r["code"], r["clause"], r["title"], r["result"], r["measure"][:120]]
                        for r in ctx["item_rows"]],
                       [2.1 * cm, 1.8 * cm, 3.8 * cm, 1.8 * cm, 6.7 * cm]))
        story.append(P("4 整体测评", H2))
        story.append(P("从安全控制点、控制点间关联、区域间关联三个层面进行整体测评，详见各类得分率与控制点判定。"))
        story.append(P("5 安全风险分析与整改建议", H2))
        story.append(T(["编号", "风险", "测评项", "差距描述", "整改建议"],
                       [[g.gap_no, g.risk_label, g.assess_item.item.code,
                         g.description[:180], (g.suggestion or "—")[:180]] for g in ctx["gaps"]]
                       or [["—", "—", "—", "无", "—"]],
                       [2.2 * cm, 1.4 * cm, 2.4 * cm, 5.2 * cm, 5.2 * cm]))
        story.append(P("6 测评结论", H2))
        story.append(P(f"综合得分率 {ctx['score']}；结论档位 {a.conclusion_label}。"
                       f"{'存在关键项不符合，结论最高为中。' if data.get('key_veto') else ''}"
                       "结论仅供参考，正式结论以测评机构出具报告为准。"))
    else:
        story.append(T(["项目", "内容"], [
            ["定级对象", f"{a.system.name}（{a.system.code}）"],
            ["所属单位", a.system.unit.name],
            ["安全保护等级", f"第 {a.level} 级"],
            ["任务编号", a.code],
            ["测评类型", a.get_assess_type_display()],
            ["依据标准", f"{a.std_version.std_no} {a.std_version.name}"],
        ], [3.5 * cm, 12 * cm]))
        story.append(P("一、测评结论", H2))
        story.append(P(f"综合得分率 {ctx['score']}；结论档位 {a.conclusion_label}。"
                       f"纳入 {data['counts']['total']} 项，适用 {data['counts']['applicable']} 项；"
                       f"符合 {data['counts']['conform']}、部分 {data['counts']['partial']}、"
                       f"不符合 {data['counts']['nonconform']}、不适用 {data['counts']['na']}。"))
        story.append(P("二、各类得分率", H2))
        story.append(T(["安全类", "适用", "得分率"],
                       [[f"{c['class'].code} {c['class'].name}", c["applicable"], _fmt(c["rate"])]
                        for c in ctx["classes"]]))
        story.append(P("三、控制点判定", H2))
        story.append(T(["控制点", "判定", "得分率"],
                       [[f"{c['control'].code} {c['control'].name}", c["verdict"], _fmt(c["rate"])]
                        for c in ctx["controls"]]))
        story.append(P("四、差距与整改建议", H2))
        story.append(T(["编号", "测评项", "风险", "差距描述"],
                       [[g.gap_no, g.assess_item.item.code, g.risk_label, g.description[:220]]
                        for g in ctx["gaps"]] or [["—", "—", "—", "无"]]))

    story.append(P("附录 A 证据材料清单", H2))
    story.append(T(["编号", "名称", "类别", "附件数", "关联项"],
                   [[e.evidence_no, e.name, e.category_label,
                     e.files.filter(is_deleted=False).count(), e.links.count()]
                    for e in ctx["evidences"]] or [["—", "无", "—", "0", "0"]]))

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm)
    doc.build(story)
    return buf.getvalue()
