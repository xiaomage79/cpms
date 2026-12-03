"""CPMS 路由。"""
from django.urls import path

from . import views as v

urlpatterns = [
    # 认证
    path("login/", v.login_view, name="login"),
    path("logout/", v.logout_view, name="logout"),
    path("password/", v.password_change, name="password_change"),

    # 工作台
    path("", v.dashboard, name="dashboard"),
    path("compliance/", v.compliance_dashboard, name="compliance_dashboard"),

    # 单位
    path("units/", v.unit_list, name="unit_list"),
    path("units/add/", v.unit_form, name="unit_add"),
    path("units/import/", v.unit_import, name="unit_import"),
    path("units/template/", v.unit_template, name="unit_template"),
    path("units/<int:pk>/", v.unit_detail, name="unit_detail"),
    path("units/<int:pk>/edit/", v.unit_form, name="unit_edit"),
    path("units/<int:pk>/delete/", v.unit_delete, name="unit_delete"),

    # 应用
    path("apps/", v.app_list, name="app_list"),
    path("apps/add/", v.app_form, name="app_add"),
    path("apps/<int:pk>/edit/", v.app_form, name="app_edit"),
    path("apps/<int:pk>/delete/", v.app_delete, name="app_delete"),

    # 定级对象
    path("systems/", v.system_list, name="system_list"),    path("systems/add/", v.system_form, name="system_add"),
    path("systems/<int:pk>/", v.system_detail, name="system_detail"),
    path("systems/<int:pk>/edit/", v.system_form, name="system_edit"),
    path("systems/<int:pk>/delete/", v.system_delete, name="system_delete"),

    # 条款库
    path("catalog/", v.catalog_home, name="catalog_home"),
    path("catalog/class/<int:pk>/", v.catalog_class, name="catalog_class"),
    path("catalog/item/<int:pk>/edit/", v.item_form, name="item_edit"),
    path("catalog/weights/save/", v.weight_save, name="weight_save"),
    path("catalog/import/", v.item_import, name="catalog_item_import"),
    path("catalog/template/", v.import_template, name="item_import_template"),

    # 测评任务
    path("assessments/", v.assessment_list, name="assessment_list"),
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

    # 备案管理
    path("filing/", v.filing_board, name="filing_board"),
    path("filing/<int:pk>/document/", v.filing_document, name="filing_document"),

    # 差距
    path("gaps/", v.gap_list, name="gap_list"),
    path("gaps/add/", v.gap_add, name="gap_add"),
    path("gaps/<int:pk>/", v.gap_detail, name="gap_detail"),
    path("gaps/<int:pk>/close/", v.gap_close, name="gap_close"),

    # 管理中心
    path("manage/policies/", v.policy_list, name="policy_list"),
    path("manage/policies/sync/", v.policy_sync, name="policy_sync"),
    path("manage/policies/<int:pk>/", v.policy_detail, name="policy_detail"),
    path("manage/policies/<int:pk>/edit/", v.policy_edit, name="policy_edit"),
    path("manage/policies/<int:pk>/template.docx", v.policy_template, name="policy_template"),
    path("manage/policies/<int:pk>/document/", v.policy_document, name="policy_document"),
    path("manage/policies/<int:pk>/document/upload/", v.policy_document_upload,
         name="policy_document_upload"),
    path("manage/policies/<int:pk>/document/delete/", v.policy_document_delete,
         name="policy_document_delete"),

    # 流程中心
    path("process/", v.process_list, name="process_list"),
    path("process/plan/<str:key>/", v.process_plan, name="process_plan"),
    path("process/plan/<str:key>/start/", v.run_start, name="run_start"),
    path("process/ledger/", v.process_ledger, name="process_ledger"),
    path("process/sync/", v.process_sync, name="process_sync"),
    path("process/runs/", v.run_list, name="run_list"),
    path("process/runs/<int:pk>/", v.run_detail, name="run_detail"),
    path("process/runs/<int:pk>/steps/<str:seq>/act/", v.run_step_act, name="run_step_act"),
    path("process/runs/<int:pk>/steps/<str:seq>/document/", v.run_step_document,
         name="run_step_document"),
    path("process/runs/<int:pk>/cancel/", v.run_cancel, name="run_cancel"),
    path("process/<int:pk>/", v.process_detail, name="process_detail"),
    path("process/<int:pk>/edit/", v.process_edit, name="process_edit"),
    path("process/<int:pk>/docx", v.process_docx, name="process_docx"),

    # 培训中心
    path("training/clauses/", v.training_clauses, name="training_clauses"),
    path("training/docs/", v.training_docs, name="training_docs"),

    # 专项中心（空壳占位；人员中心 V2.8 起有实体页面，占位移除）
    path("center/audit/", v.center_overview, {"key": "audit"}, name="center_audit"),
    path("center/emergency/", v.center_overview, {"key": "emergency"}, name="center_emergency"),
    path("center/security/", v.center_overview, {"key": "security"}, name="center_security"),
    path("center/procurement/", v.center_overview, {"key": "procurement"}, name="center_procurement"),

    # 人员中心（背景调查 / 技能考核 / 保密协议 / 岗位责任协议）
    path("staff/background/", v.staff_list, {"type_key": "background"}, name="staff_background"),
    path("staff/skill/", v.staff_list, {"type_key": "skill"}, name="staff_skill"),
    path("staff/confidential/", v.staff_list, {"type_key": "confidential"}, name="staff_confidential"),
    path("staff/responsibility/", v.staff_list, {"type_key": "responsibility"}, name="staff_responsibility"),
    path("staff/background/add/", v.staff_form, {"type_key": "background"}, name="staff_add_background"),
    path("staff/skill/add/", v.staff_form, {"type_key": "skill"}, name="staff_add_skill"),
    path("staff/confidential/add/", v.staff_form, {"type_key": "confidential"}, name="staff_add_confidential"),
    path("staff/responsibility/add/", v.staff_form, {"type_key": "responsibility"}, name="staff_add_responsibility"),
    path("staff/background/<int:pk>/edit/", v.staff_form, {"type_key": "background"}, name="staff_edit_background"),
    path("staff/skill/<int:pk>/edit/", v.staff_form, {"type_key": "skill"}, name="staff_edit_skill"),
    path("staff/confidential/<int:pk>/edit/", v.staff_form, {"type_key": "confidential"}, name="staff_edit_confidential"),
    path("staff/responsibility/<int:pk>/edit/", v.staff_form, {"type_key": "responsibility"}, name="staff_edit_responsibility"),
    path("staff/background/<int:pk>/delete/", v.staff_delete, {"type_key": "background"}, name="staff_delete_background"),
    path("staff/skill/<int:pk>/delete/", v.staff_delete, {"type_key": "skill"}, name="staff_delete_skill"),
    path("staff/confidential/<int:pk>/delete/", v.staff_delete, {"type_key": "confidential"}, name="staff_delete_confidential"),
    path("staff/responsibility/<int:pk>/delete/", v.staff_delete, {"type_key": "responsibility"}, name="staff_delete_responsibility"),
    path("staff/records/<int:pk>/document/", v.staff_document, name="staff_document"),
    path("staff/records/<int:pk>/document/delete/", v.staff_document_delete, name="staff_document_delete"),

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
    path("brand/", v.brand_settings, name="brand_settings"),
    path("brand/logo/", v.brand_logo, name="brand_logo"),
    path("logs/", v.log_list, name="log_list"),
    path("config/", v.config_edit, name="config_edit"),

    # 许可证管理（V3.1）
    path("license/admin/", v.license_list, name="license_list"),
    path("license/issue/", v.license_issue, name="license_issue"),
    path("license/machine/", v.license_machine, name="license_machine"),
    path("license/admin/<int:pk>/delete/", v.license_delete, name="license_delete"),

    # 版本装配（V3.1）
    path("edition/", v.edition_info, name="edition_info"),
    path("edition/switch/<str:code>/", v.edition_switch, name="edition_switch"),
    path("edition/follow/", v.edition_follow_config, name="edition_follow_config"),
]
