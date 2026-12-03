"""菜单注册表：单一数据源，按「版本能力 + 角色」过滤后注入模板。

格式：(分组, 名称, url name, 角色集合, 所需能力或 None, 门禁路径前缀或 None)
门禁前缀用于路径中间件（未开放能力的 URL 直接 404）。
"""
from .capabilities import has
from . import current_edition

# (group, label, url_name, roles, capability)
NAV = [
    ("工作台", "首页", "dashboard", {"admin", "assessor", "reviewer"}, None),
    ("工作台", "合规看板", "compliance_dashboard", {"admin", "assessor", "reviewer"}, "compliance_dashboard"),
    ("测评中心", "测评任务", "assessment_list", {"admin", "assessor", "reviewer"}, None),
    ("测评中心", "差距清单", "gap_list", {"admin", "assessor", "reviewer"}, None),
    ("测评中心", "定级对象", "system_list", {"admin", "assessor"}, None),
    ("测评中心", "证据库", "evidence_list", {"admin", "assessor", "reviewer"}, None),
    ("测评中心", "备案管理", "filing_board", {"admin", "assessor"}, "filing_manage"),
    ("管理中心", "制度管理", "policy_list", {"admin", "assessor", "reviewer"}, "management_hub"),
    ("管理中心", "流程管理", "process_list", {"admin", "assessor", "reviewer"}, "management_hub"),
    ("管理中心", "培训管理", "training_clauses", {"admin", "assessor", "reviewer"}, "management_hub"),
    ("管理中心", "审计管理", "center_audit", {"admin", "assessor", "reviewer"}, "management_hub"),
    ("管理中心", "应急管理", "center_emergency", {"admin", "assessor", "reviewer"}, "management_hub"),
    ("管理中心", "安全管理", "center_security", {"admin", "assessor", "reviewer"}, "management_hub"),
    ("管理中心", "人员管理", "staff_background", {"admin", "assessor", "reviewer"}, "management_hub"),
    ("管理中心", "采购管理", "center_procurement", {"admin", "assessor", "reviewer"}, "management_hub"),
    ("信息中心", "法律法规", "law_list", {"admin", "assessor", "reviewer"}, None),
    ("信息中心", "行业标准", "standard_list", {"admin", "assessor", "reviewer"}, None),
    ("基础数据", "条款库", "catalog_home", {"admin", "assessor", "reviewer"}, "clause_read"),
    ("系统管理", "单位管理", "unit_list", {"admin", "assessor"}, None),
    ("系统管理", "应用管理", "app_list", {"admin", "assessor"}, None),
    ("系统管理", "用户管理", "user_list", {"admin"}, None),
    ("系统管理", "角色管理", "role_list", {"admin"}, None),
    ("系统管理", "品牌设置", "brand_settings", {"admin"}, "brand"),
    ("系统管理", "操作日志", "log_list", {"admin"}, None),
    ("系统管理", "系统配置", "config_edit", {"admin"}, None),
    ("系统管理", "版本信息", "edition_info", {"admin"}, None),
    ("系统管理", "许可证管理", "license_list", {"admin"}, "license_admin"),
    ("系统管理", "授权导入", "license_machine", {"admin"}, "license_import"),
]

# 路径门禁：路径前缀 -> 所需能力（命中但能力未开放时：页面重定向、下载 404）
GATE_PREFIXES = [
    ("/manage/", "management_hub"),
    ("/process/", "management_hub"),
    ("/training/", "management_hub"),
    ("/center/", "management_hub"),
    ("/staff/", "management_hub"),
    ("/compliance/", "compliance_dashboard"),
    ("/filing/", "filing_manage"),
    ("/brand/", "brand"),
    ("/catalog/weights/", "clause_admin"),
    ("/catalog/import/", "clause_admin"),
    ("/catalog/template/", "clause_admin"),
    ("/catalog/item/", "clause_admin"),
    ("/license/admin/", "license_admin"),
    ("/license/issue/", "license_admin"),
    ("/license/machine/", "license_import"),
    # 版本切换接口不进门禁：它按「启动配置」而非会话版本判定，
    # 否则切到 base 后会被自己拦住、再也切不回来（由视图 404 交付环境）。
]


def visible_groups(user, edition=None):
    """按角色 + 版本能力过滤，输出 base.html 需要的分组结构。"""
    e = edition or current_edition()
    role = getattr(user, "role", None) if user and getattr(user, "is_authenticated", False) else None
    groups = []
    if not role:
        return groups
    for group, label, url_name, roles, cap in NAV:
        if role not in roles and not getattr(user, "is_superuser", False):
            continue
        if cap and not has(cap, e):
            continue
        if not groups or groups[-1]["name"] != group:
            groups.append({"name": group, "items": []})
        groups[-1]["items"].append({"label": label, "url": url_name})
    return groups


def blocked(path, edition=None):
    e = edition or current_edition()
    for prefix, cap in GATE_PREFIXES:
        if path.startswith(prefix) and not has(cap, e):
            return True
    return False
