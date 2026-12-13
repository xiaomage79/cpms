"""专业版路由占位（基础版发行树）。

path 与 name 必须与 ``core/urls_pro.py`` 逐条一致——基础版模板里仍可能
``{% url 'policy_list' %}`` 之类，缺 name 会直接 ``NoReverseMatch`` 500。
这里只保留路径字符串与名称，视图统一 404，与中间件拦截行为一致。
"""
from django.http import Http404
from django.urls import path


def not_available(request, **kwargs):
    raise Http404("该功能属于专业版能力，当前版本不可用")


urlpatterns = [
    path("compliance/", not_available, name="compliance_dashboard"),

    path("filing/", not_available, name="filing_board"),
    path("filing/<int:pk>/document/", not_available, name="filing_document"),

    path("catalog/item/<int:pk>/edit/", not_available, name="item_edit"),
    path("catalog/weights/", not_available, name="catalog_weights"),
    path("catalog/weights/save/", not_available, name="weight_save"),
    path("catalog/import/", not_available, name="catalog_item_import"),
    path("catalog/template/", not_available, name="item_import_template"),

    path("manage/policies/", not_available, name="policy_list"),
    path("manage/policies/sync/", not_available, name="policy_sync"),
    path("manage/policies/<int:pk>/", not_available, name="policy_detail"),
    path("manage/policies/<int:pk>/edit/", not_available, name="policy_edit"),
    path("manage/policies/<int:pk>/template.docx", not_available, name="policy_template"),
    path("manage/policies/<int:pk>/document/", not_available, name="policy_document"),
    path("manage/policies/<int:pk>/document/upload/", not_available, name="policy_document_upload"),
    path("manage/policies/<int:pk>/document/delete/", not_available, name="policy_document_delete"),

    path("process/", not_available, name="process_list"),
    path("process/plan/<str:key>/", not_available, name="process_plan"),
    path("process/plan/<str:key>/start/", not_available, name="run_start"),
    path("process/ledger/", not_available, name="process_ledger"),
    path("process/sync/", not_available, name="process_sync"),
    path("process/runs/", not_available, name="run_list"),
    path("process/runs/<int:pk>/", not_available, name="run_detail"),
    path("process/runs/<int:pk>/steps/<str:seq>/act/", not_available, name="run_step_act"),
    path("process/runs/<int:pk>/steps/<str:seq>/document/", not_available,
         name="run_step_document"),
    path("process/runs/<int:pk>/cancel/", not_available, name="run_cancel"),
    path("process/<int:pk>/", not_available, name="process_detail"),
    path("process/<int:pk>/edit/", not_available, name="process_edit"),
    path("process/<int:pk>/docx", not_available, name="process_docx"),

    path("training/clauses/", not_available, name="training_clauses"),
    path("training/docs/", not_available, name="training_docs"),

    path("center/audit/", not_available, name="center_audit"),
    path("center/emergency/", not_available, name="center_emergency"),
    path("center/security/", not_available, name="center_security"),
    path("center/procurement/", not_available, name="center_procurement"),

    path("staff/background/", not_available, name="staff_background"),
    path("staff/skill/", not_available, name="staff_skill"),
    path("staff/confidential/", not_available, name="staff_confidential"),
    path("staff/responsibility/", not_available, name="staff_responsibility"),
    path("staff/background/add/", not_available, name="staff_add_background"),
    path("staff/skill/add/", not_available, name="staff_add_skill"),
    path("staff/confidential/add/", not_available, name="staff_add_confidential"),
    path("staff/responsibility/add/", not_available, name="staff_add_responsibility"),
    path("staff/background/<int:pk>/edit/", not_available, name="staff_edit_background"),
    path("staff/skill/<int:pk>/edit/", not_available, name="staff_edit_skill"),
    path("staff/confidential/<int:pk>/edit/", not_available, name="staff_edit_confidential"),
    path("staff/responsibility/<int:pk>/edit/", not_available, name="staff_edit_responsibility"),
    path("staff/background/<int:pk>/delete/", not_available, name="staff_delete_background"),
    path("staff/skill/<int:pk>/delete/", not_available, name="staff_delete_skill"),
    path("staff/confidential/<int:pk>/delete/", not_available, name="staff_delete_confidential"),
    path("staff/responsibility/<int:pk>/delete/", not_available, name="staff_delete_responsibility"),
    path("staff/records/<int:pk>/document/", not_available, name="staff_document"),
    path("staff/records/<int:pk>/document/delete/", not_available, name="staff_document_delete"),

    path("brand/", not_available, name="brand_settings"),
    path("brand/logo/", not_available, name="brand_logo"),

    path("license/admin/", not_available, name="license_list"),
    path("license/issue/", not_available, name="license_issue"),
    path("license/admin/<int:pk>/delete/", not_available, name="license_delete"),
]
