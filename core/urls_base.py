"""基础版路由（三版本共有）。"""
from django.urls import path

from . import views as v

urlpatterns = [
    # 认证
    path("login/", v.login_view, name="login"),
    path("logout/", v.logout_view, name="logout"),
    path("password/", v.password_change, name="password_change"),

    # 工作台
    path("", v.dashboard, name="dashboard"),

    # 单位
    path("units/", v.unit_list, name="unit_list"),
    path("units/add/", v.unit_form, name="unit_add"),
    path("units/import/", v.unit_import, name="unit_import"),
    path("units/template/", v.unit_template, name="unit_template"),
    path("units/<int:pk>/", v.unit_detail, name="unit_detail"),
    path("units/<int:pk>/edit/", v.unit_form, name="unit_edit"),
    path("units/<int:pk>/delete/", v.unit_delete, name="unit_delete"),

    # 定级对象
    path("systems/", v.system_list, name="system_list"),
    path("systems/add/", v.system_form, name="system_add"),
    path("systems/<int:pk>/", v.system_detail, name="system_detail"),
    path("systems/<int:pk>/edit/", v.system_form, name="system_edit"),
    path("systems/<int:pk>/delete/", v.system_delete, name="system_delete"),

    # 条款库（浏览）
    path("catalog/", v.catalog_home, name="catalog_home"),
    path("catalog/class/<int:pk>/", v.catalog_class, name="catalog_class"),

    # 测评任务
    path("assessments/", v.assessment_list, name="assessment_list"),
    path("assessments/overview/", v.assessment_overview, name="assessment_overview"),
    path("assessments/register/", v.assessment_register, name="assessment_register"),
    path("assessments/switch/", v.assessment_switch, name="assessment_switch"),
    path("assessments/add/", v.assessment_form, name="assessment_add"),
    path("assessments/<int:pk>/", v.assessment_detail, name="assessment_detail"),
    path("assessments/<int:pk>/fill/", v.fill, name="fill"),
    path("assessments/<int:pk>/row/<int:row_id>/save/", v.save_row, name="save_row"),
    path("assessments/<int:pk>/generate/", v.generate, name="assessment_generate"),
    path("assessments/<int:pk>/members/", v.members, name="assessment_members"),
    path("assessments/<int:pk>/recalc/", v.recalc, name="assessment_recalc"),
    path("assessments/<int:pk>/review/", v.review_list, name="assessment_review"),
    path("assessments/<int:pk>/row/<int:row_id>/review/", v.review_row, name="review_row"),
    path("assessments/<int:pk>/finish/", v.finish, name="assessment_finish"),
    path("assessments/<int:pk>/report/", v.report, name="assessment_report"),
    path("assessments/<int:pk>/report/<str:kind>.<str:fmt>", v.report_download,
         name="assessment_report_download"),
    path("assessments/<int:pk>/evidence.zip", v.export_evidence, name="assessment_evidence_zip"),
    path("assessments/<int:pk>/compare/", v.compare, name="assessment_compare"),

    # 运维中心（安全类作二级菜单，控制点作页内标签）
    path("ops/", v.ops_home, name="ops_home"),
    path("ops/class/<int:pk>/", v.ops_class, name="ops_class"),

    # 证据
    path("evidences/", v.evidence_list, name="evidence_list"),
    path("evidences/add/", v.evidence_form, name="evidence_add"),
    path("evidences/<int:pk>/", v.evidence_detail, name="evidence_detail"),
    path("evidences/<int:pk>/edit/", v.evidence_form, name="evidence_edit"),
    path("evidences/<int:pk>/upload/", v.evidence_upload, name="evidence_upload"),
    path("evidences/<int:pk>/void/", v.evidence_void, name="evidence_void"),
    path("evidences/<int:pk>/link/", v.link_add, name="evidence_link_add"),
    path("evidences/link/<int:pk>/delete/", v.link_delete, name="evidence_link_delete"),
    path("files/<int:pk>/download/", v.file_download, name="file_download"),
    path("files/<int:pk>/delete/", v.file_delete, name="file_delete"),

    # 差距
    path("gaps/", v.gap_list, name="gap_list"),
    path("gaps/add/", v.gap_add, name="gap_add"),
    path("gaps/<int:pk>/", v.gap_detail, name="gap_detail"),
    path("gaps/<int:pk>/close/", v.gap_close, name="gap_close"),

    # 信息中心
    path("legal/", v.law_list, name="law_list"),
    path("legal/add/", v.law_form, name="law_add"),
    path("legal/<int:pk>/edit/", v.law_form, name="law_edit"),
    path("legal/<int:pk>/delete/", v.law_delete, name="law_delete"),
    path("legal/<int:pk>/document/", v.law_document, name="law_document"),
    path("legal/<int:pk>/document/delete/", v.law_document_delete, name="law_document_delete"),

    path("standards/", v.standard_list, name="standard_list"),
    path("standards/add/", v.standard_form, name="standard_add"),
    path("standards/<int:pk>/edit/", v.standard_form, name="standard_edit"),
    path("standards/<int:pk>/delete/", v.standard_delete, name="standard_delete"),
    path("standards/<int:pk>/document/", v.standard_document, name="standard_document"),
    path("standards/<int:pk>/document/delete/", v.standard_document_delete,
         name="standard_document_delete"),

    # 系统管理
    path("users/", v.user_list, name="user_list"),
    path("users/add/", v.user_form, name="user_add"),
    path("users/<int:pk>/edit/", v.user_form, name="user_edit"),
    path("roles/", v.role_list, name="role_list"),
    path("logs/", v.log_list, name="log_list"),
    path("config/", v.config_edit, name="config_edit"),

    # 授权导入（base / pro 均开放）
    path("license/machine/", v.license_machine, name="license_machine"),
    path("license/lock/", v.license_lock, name="license_lock"),

    # 版本信息
    path("edition/", v.edition_info, name="edition_info"),
    path("edition/switch/<str:code>/", v.edition_switch, name="edition_switch"),
    path("edition/follow/", v.edition_follow_config, name="edition_follow_config"),
]
