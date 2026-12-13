"""条款库：全部条款平铺（首页）与按安全类浏览（V3.15）。

展示口径（V3.14）：一律用《等保基本要求》的章节号（如 8.1.1 a)），
不再展示自造编码；等级由页面上的等级选择器决定。
V3.15：条款库首页不再停在安全类一览，直接平铺当前等级的全部条款并按安全类分节；
安全类权重移到独立二级菜单（`views_pro.catalog_admin.catalog_weights`）。
V3.16：首页筛选条增加「控制点」（排在安全类之后，按安全类分组、选了安全类只列该类控制点）。
"""
from decimal import Decimal

from django.shortcuts import get_object_or_404, render

from ..models import (
    Class as SecClass, ClassWeight, Item, StdVersion,
)
from ..permissions import assessor_required
from ..services import clause_no


LEVEL_LABELS = {"1": "一级", "2": "二级", "3": "三级", "4": "四级"}
LEVEL_OPTIONS = [("1", "一级"), ("2", "二级"), ("3", "三级"), ("4", "四级")]
IMPORTANCE_OK = ("key", "important", "normal")
METHOD_OK = ("interview", "check", "test")


def current_std():
    return StdVersion.objects.filter(is_current=True).first() or StdVersion.objects.first()


def _hit(q, item, control):
    """关键词命中：原文要求、条款号、控制点名称、条款标题。"""
    hay = " ".join([
        getattr(item, "disp_no", "") or "",
        getattr(item, "letter_no", "") or "",
        item.title or "",
        item.requirement or "",
        control.name or "",
        getattr(control, "disp_no", "") or "",
    ])
    return q.lower() in hay.lower()


def _level(request):
    level = request.GET.get("level") or "3"
    return level if level in ("1", "2", "3", "4") else "3"


@assessor_required
def catalog_home(request):
    """全部条款：当前等级下按安全类分节、控制点内按 a) b) c) 连续排列。"""
    std = current_std()
    level = _level(request)
    class_id = request.GET.get("class") or ""
    control_id = request.GET.get("control") or ""
    importance = request.GET.get("importance") or ""
    method = request.GET.get("method") or ""
    q = (request.GET.get("q") or "").strip()
    if importance not in IMPORTANCE_OK:
        importance = ""
    if method not in METHOD_OK:
        method = ""

    classes, controls_by_class, _ = clause_no.build(std, level) if std else ([], {}, {})

    # 控制点下拉：按安全类分组；已选安全类时只列该类控制点（V3.16）
    control_groups = []
    for c in classes:
        if class_id and str(c.pk) != class_id:
            continue
        ctrls = controls_by_class.get(c.pk, [])
        if ctrls:
            control_groups.append({"cls": c, "controls": ctrls})
    valid_control_ids = {str(ct.pk) for g in control_groups for ct in g["controls"]}
    if control_id and control_id not in valid_control_ids:
        control_id = ""

    sections = []
    total = tech = mgmt = 0
    for c in classes:
        if class_id and str(c.pk) != class_id:
            continue
        controls = controls_by_class.get(c.pk, [])
        rows = []
        ctrl_hit = 0
        for ctrl in controls:
            if control_id and str(ctrl.pk) != control_id:
                continue
            items = ctrl.items_list
            if importance:
                items = [it for it in items if it.importance == importance]
            if method:
                items = [it for it in items if method in (it.method or "")]
            if q:
                items = [it for it in items if _hit(q, it, ctrl)]
            for it in items:
                rows.append({"control": ctrl, "item": it})
            if items:
                ctrl_hit += 1
        if not rows:
            continue
        sections.append({
            "cls": c, "controls": ctrl_hit, "ctrl_total": len(controls), "rows": rows,
        })
        total += len(rows)
        if c.part == "tech":
            tech += len(rows)
        else:
            mgmt += len(rows)

    return render(request, "catalog_home.html", {
        "std": std,
        "level": level,
        "level_label": LEVEL_LABELS[level],
        "level_options": LEVEL_OPTIONS,
        "chapter": clause_no.chapter_of(level),
        "class_options": classes,
        "class_id": class_id,
        "control_groups": control_groups,
        "control_id": control_id,
        "importance": importance,
        "method": method,
        "q": q,
        "sections": sections,
        "total": total,
        "tech_count": tech,
        "mgmt_count": mgmt,
    })


@assessor_required
def catalog_class(request, pk):
    """单个安全类的条款一览：按章节号连续排列，控制点内按 a) b) c) 排列。"""
    sec_class = get_object_or_404(SecClass, pk=pk)
    level = _level(request)
    classes, controls_by_class, _ = clause_no.build(sec_class.std_version, level)
    current = next((c for c in classes if c.pk == sec_class.pk), sec_class)
    controls = controls_by_class.get(sec_class.pk, [])

    # 下拉筛选：控制点 / 重要程度 / 方式 / 关键词，服务端过滤、可叠加
    control_id = request.GET.get("control") or ""
    importance = request.GET.get("importance") or ""
    method = request.GET.get("method") or ""
    if importance not in IMPORTANCE_OK:
        importance = ""
    if method not in METHOD_OK:
        method = ""
    q = (request.GET.get("q") or "").strip()
    all_controls = controls
    view_controls = []
    for c in controls:
        if control_id and str(c.pk) != control_id:
            continue
        items = c.items_list
        if importance:
            items = [it for it in items if it.importance == importance]
        if method:
            items = [it for it in items if method in (it.method or "")]
        if q:
            items = [it for it in items if _hit(q, it, c)]
        if not items and (importance or method or q):
            continue
        c.items_view = items
        view_controls.append(c)
    controls = view_controls
    weight = ClassWeight.objects.filter(
        std_version=sec_class.std_version, level=int(level), sec_class=sec_class
    ).first()
    return render(request, "catalog_class.html", {
        "cls": current,
        "controls": controls,
        "item_total": sum(len(c.items_view) for c in controls),
        "all_controls": all_controls,
        "control_id": control_id,
        "importance": importance,
        "method": method,
        "q": q,
        "weight": weight,
        "level": level,
        "level_label": LEVEL_LABELS[level],
        "chapter": clause_no.chapter_of(level),
        "level_options": LEVEL_OPTIONS,
    })
