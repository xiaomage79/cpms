"""条款库：安全类 / 控制点 / 测评项浏览（基础版）。"""
from decimal import Decimal

from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, render

from ..models import (
    Class as SecClass, ClassWeight, Item, StdVersion,
)
from ..permissions import assessor_required


def current_std():
    return StdVersion.objects.filter(is_current=True).first() or StdVersion.objects.first()


@assessor_required
def catalog_home(request):
    std = current_std()
    level = request.GET.get("level") or "3"
    if level not in ("1", "2", "3", "4"):
        level = "3"
    classes = (
        SecClass.objects.filter(std_version=std)
        .annotate(control_count=Count("controls", distinct=True),
                  item_count=Count("items", distinct=True, filter=Q(items__levels__contains=level)))
        .order_by("sort", "code")
    )
    weight_map = {
        w.sec_class_id: w.weight
        for w in ClassWeight.objects.filter(std_version=std, level=int(level))
    }
    rows = []
    total_items = 0
    for c in classes:
        total_items += c.item_count
        rows.append({
            "obj": c,
            "controls": c.control_count,
            "items": c.item_count,
            "weight": weight_map.get(c.pk, Decimal("0")),
        })
    versions = StdVersion.objects.all().order_by("-is_current", "std_no")
    level_counts = {
        str(lv): Item.objects.filter(std_version=std, levels__contains=str(lv)).count()
        for lv in (1, 2, 3, 4)
    }
    return render(request, "catalog_home.html", {
        "std": std, "rows": rows, "total_items": total_items,
        "total_weight": sum(weight_map.values()) if weight_map else Decimal("0"),
        "level": level, "versions": versions, "level_counts": level_counts,
        "level_options": [
            {"code": str(lv), "count": level_counts[str(lv)]} for lv in (1, 2, 3, 4)
        ],
    })


@assessor_required
def catalog_class(request, pk):
    sec_class = get_object_or_404(SecClass, pk=pk)
    controls = sec_class.controls.all().prefetch_related("items")
    weight = ClassWeight.objects.filter(
        std_version=sec_class.std_version, level=3, sec_class=sec_class
    ).first()
    return render(request, "catalog_class.html", {
        "cls": sec_class, "controls": controls, "weight": weight,
    })
