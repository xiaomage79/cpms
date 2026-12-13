"""运维中心：安全类作二级菜单，控制点作页内标签。

V3.15 口径（用户指定）：
- 「运维首页」菜单去掉，十个安全类直接作为「运维中心」下的二级菜单，菜单只显示名称、不带编号；
- 安全类页的控制点标签同样不带编号，标签页内**先留空**（暂不放条款内容），
  条款内容的接入留待后续指令；
- `/ops/` 仍保留路由（旧链接、面包屑可达），直接跳到第一个安全类。
"""
from django.shortcuts import get_object_or_404, redirect, render

from ..models import Class as SecClass, StdVersion
from ..permissions import roles_required
from ..services import clause_no
from .overview import current_assessment

ANY_ROLE = roles_required("admin", "assessor", "reviewer")
DEFAULT_LEVEL = "3"
LEVEL_LABELS = {"1": "一级", "2": "二级", "3": "三级", "4": "四级"}


def current_std():
    return StdVersion.objects.filter(is_current=True).first() or StdVersion.objects.first()


def _level(request):
    level = request.GET.get("level") or DEFAULT_LEVEL
    return level if level in ("1", "2", "3", "4") else DEFAULT_LEVEL


@ANY_ROLE
def ops_home(request):
    """运维中心入口：直接落到第一个安全类；条款库为空时给空态页。"""
    std = current_std()
    classes = clause_no.number_classes(std, _level(request)) if std else []
    if classes:
        return redirect("ops_class", pk=classes[0].pk)
    return render(request, "ops_home.html", {
        "std": std,
        "rows": [],
        "current_task": current_assessment(request),
        "total_classes": 0,
        "total_controls": 0,
        "total_items": 0,
    })


@ANY_ROLE
def ops_class(request, pk):
    """运维中心 · 安全类页：控制点作标签（不带编号），标签页内容按用户要求先留空。"""
    sec_class = get_object_or_404(SecClass, pk=pk)
    level = _level(request)
    classes, controls_by_class, _ = clause_no.build(sec_class.std_version, level)
    current = next((c for c in classes if c.pk == sec_class.pk), sec_class)
    controls = controls_by_class.get(sec_class.pk, [])

    # 深链：?c=<控制点 pk> 指定默认选中的标签，缺省为第一个控制点
    want = request.GET.get("c") or ""
    active_id = next((c.pk for c in controls if str(c.pk) == want), None)
    if active_id is None and controls:
        active_id = controls[0].pk

    return render(request, "ops_class.html", {
        "cls": current,
        "std": sec_class.std_version,
        "controls": controls,
        "level": level,
        "level_label": LEVEL_LABELS[level],
        "active_control_id": active_id,
    })
