"""CPMS 路由装配。

基础路由 + 专业路由：能导入 ``core.views_pro`` 就用真实实现（专业版 / 开发版），
否则回落到 ``core.urls_stub``（基础版发行树）——path 与 name 一致，视图 404。
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls_base")),
]

try:
    from core import urls_pro
except ImportError:  # 基础版发行树不含专业实现
    from core import urls_stub as urls_pro

urlpatterns += urls_pro.urlpatterns

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
