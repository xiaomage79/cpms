"""模板上下文：系统信息、品牌与按「版本 + 角色」过滤的菜单。"""
from django.urls import NoReverseMatch, reverse

from edition import LABELS, VALID_EDITIONS, can_switch, current_edition
from edition.capabilities import has, snapshot
from edition.menu import GROUP_ORDER, visible_groups

from .models import SystemConfig

CLASS_MENU_GROUP = "运维中心"


def _menu_href(url_name):
    try:
        return reverse(url_name)
    except NoReverseMatch:  # 版本裁剪掉的条目不应拖垮整页
        return ""


def _mark_active(groups, path):
    """同一路径可能命中多个菜单项时取最长前缀，避免父页与子页同时高亮。"""
    best, best_len = None, -1
    for group in groups:
        for item in group["items"]:
            href = item.get("href") or ""
            if not href:
                continue
            if path == href or (href != "/" and path.startswith(href)):
                if len(href) > best_len:
                    best, best_len = item, len(href)
    for group in groups:
        for item in group["items"]:
            item["active"] = item is best


def _ops_class_items(edition):
    """运维中心二级菜单：条款库中的安全类（现行标准版本，按类编码排序）。"""
    if not has("clause_read", edition):
        return []
    from .models import Class as SecClass, StdVersion

    std = StdVersion.objects.filter(is_current=True).first() or StdVersion.objects.first()
    if std is None:
        return []
    items = []
    for c in SecClass.objects.filter(std_version=std).order_by("sort", "code"):
        href = reverse("ops_class", args=[c.pk])
        items.append({"label": c.name, "url": "ops_class", "href": href})
    return items


def _decorate_menu(groups, path, edition):
    """补齐 href、计算高亮，并在「运维中心」下挂安全类二级菜单。"""
    for group in groups:
        for item in group["items"]:
            item.setdefault("href", _menu_href(item["url"]))
    try:
        extra = _ops_class_items(edition)
    except Exception:  # 未迁移 / 无条款数据时退化为无二级菜单，不影响其余页面
        extra = []
    if extra:
        target = next((g for g in groups if g["name"] == CLASS_MENU_GROUP), None)
        if target is None:  # 该分组没有静态条目，由安全类撑起
            target = {"name": CLASS_MENU_GROUP, "items": []}
            groups.append(target)
        target["items"].extend(extra)
    rank = {name: i for i, name in enumerate(GROUP_ORDER)}
    groups.sort(key=lambda g: rank.get(g["name"], len(rank)))
    _mark_active(groups, path)
    return groups


def site_context(request):
    try:
        cfg = SystemConfig.get_solo()
        system_name = cfg.brand_name or cfg.system_name
        brand_logo = cfg.brand_logo
    except Exception:
        system_name = "网络安全等级保护管理系统"
        brand_logo = ""

    user = getattr(request, "user", None)
    edition = current_edition()

    # 试用期与授权：trial 已含授权结论，命中即不再单独查一次授权（避免每请求两次校验）
    license_notice = ""
    license_machine_code = ""
    trial = getattr(request, "trial_state", None)
    if user and getattr(user, "is_authenticated", False) and edition != "dev":
        if trial is None:
            try:
                from .services import trial as trial_service
                trial = trial_service.state(edition)
            except Exception:
                trial = None
        if trial is None:  # 试用判定异常时退回旧提示口径，不影响使用
            try:
                from .services import license as license_service
                state = license_service.status()
                license_machine_code = state["machine_code"]
                if state["state"] != "licensed":
                    license_notice = state.get("message") or "尚未导入有效授权码"
            except Exception:
                pass

    return {
        "site_name": system_name,
        "brand_name": system_name,
        "brand_logo": brand_logo,
        "brand_initial": (system_name or "等")[:1],
        "menu_groups": _decorate_menu(visible_groups(user, edition), getattr(request, "path", ""), edition),
        "current_path": getattr(request, "path", ""),
        "edition": edition,
        "edition_label": LABELS[edition],
        "caps": snapshot(edition),
        "edition_switch_allowed": can_switch(user),
        "edition_options": [(c, LABELS[c], c == edition) for c in VALID_EDITIONS],
        "license_notice": license_notice,
        "license_machine_code": license_machine_code,
        "trial": trial,
    }


def current_task(request):
    """顶栏「切换测评任务」与测评概况共用：会话级当前任务 + 可选任务列表。"""
    user = getattr(request, "user", None)
    if not user or not getattr(user, "is_authenticated", False):
        return {}
    try:
        from .views.overview import current_assessment, visible_assessments

        obj = current_assessment(request)
        choices = list(visible_assessments(user).order_by("-created_at")[:30])
    except Exception:
        return {}
    return {"current_task": obj, "task_choices": choices}
