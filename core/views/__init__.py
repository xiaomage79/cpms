"""视图聚合出口（基础版）。

专业版视图在 ``core.views_pro``，由 ``core/urls_pro.py`` 单独装配；
基础版发行树不含该包时，路由回落到 ``core/urls_stub.py``。
"""
from edition.views import edition_follow_config, edition_info, edition_switch

from .admin import config_edit, log_list, user_form, user_list
from .assess import (
    assessment_detail, assessment_form, assessment_list, compare, export_evidence,
    fill, generate, members, recalc, report, report_download, save_row,
)
from .auth import login_view, logout_view, password_change
from .base import dashboard
from .catalog import catalog_class, catalog_home
from .evidence import (
    evidence_detail, evidence_form, evidence_list, evidence_upload, evidence_void,
    file_delete, file_download, link_add, link_delete,
)
from .gap import gap_add, gap_close, gap_detail, gap_list
from .info import (
    law_delete, law_document, law_document_delete, law_form, law_list,
    standard_delete, standard_document, standard_document_delete, standard_form,
    standard_list,
)
from .license import license_lock, license_machine
from .org import (
    system_delete, system_detail, system_form, system_list,
    unit_delete, unit_detail, unit_form, unit_import, unit_list, unit_template,
)
from .overview import assessment_overview, assessment_register, assessment_switch
from .ops import ops_class, ops_home
from .review import finish, review_list, review_row
from .roles import role_list

__all__ = [
    "edition_info", "edition_switch", "edition_follow_config",
    "dashboard",
    "login_view", "logout_view", "password_change",
    "unit_list", "unit_form", "unit_delete", "unit_detail", "unit_import", "unit_template",
    "system_list", "system_form", "system_detail", "system_delete",
    "assessment_overview", "assessment_register", "assessment_switch", "ops_home", "ops_class",
    "catalog_home", "catalog_class",
    "assessment_list", "assessment_form", "assessment_detail", "fill", "save_row",
    "generate", "members", "recalc", "report", "report_download", "compare",
    "export_evidence",
    "review_list", "review_row", "finish",
    "evidence_list", "evidence_form", "evidence_detail", "evidence_upload",
    "evidence_void", "file_download", "file_delete", "link_add", "link_delete",
    "gap_list", "gap_detail", "gap_close", "gap_add",
    "user_list", "user_form", "log_list", "config_edit",
    "role_list",
    "law_list", "law_form", "law_delete", "law_document", "law_document_delete",
    "standard_list", "standard_form", "standard_delete",
    "standard_document", "standard_document_delete",
    "license_lock",
    "license_machine",
]
