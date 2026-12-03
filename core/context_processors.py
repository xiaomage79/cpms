"""模板上下文：系统信息、品牌与按「版本 + 角色」过滤的菜单。"""
from edition import LABELS, VALID_EDITIONS, can_switch, current_edition
from edition.capabilities import snapshot
from edition.menu import visible_groups

from .models import SystemConfig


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

    # 授权状态提示（只校验不拦截；dev 内部环境不提示）
    license_notice = ""
    license_machine_code = ""
    if user and getattr(user, "is_authenticated", False) and edition != "dev":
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
        "menu_groups": visible_groups(user, edition),
        "current_path": getattr(request, "path", ""),
        "edition": edition,
        "edition_label": LABELS[edition],
        "caps": snapshot(edition),
        "edition_switch_allowed": can_switch(user),
        "edition_options": [(c, LABELS[c], c == edition) for c in VALID_EDITIONS],
        "license_notice": license_notice,
        "license_machine_code": license_machine_code,
    }
