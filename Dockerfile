# syntax=docker/dockerfile:1
# CPMS 基础版镜像：SQLite 内置、无 MySQL 依赖、无演示数据、无专业版实现。
# 构建上下文应为基础版代码树（不含 core/views_pro、core/services_pro、media、db）。

FROM python:3.12-slim AS builder

ENV PIP_INDEX_URL=https://mirrors.aliyun.com/pypi/simple/ \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /build
COPY docker/requirements-base.txt /build/requirements.txt
RUN pip install --no-cache-dir --prefix=/install -r /build/requirements.txt


FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=Asia/Shanghai \
    CPMS_EDITION=base \
    CPMS_DB=sqlite \
    CPMS_SQLITE_PATH=/app/data/cpms.sqlite3 \
    CPMS_DEBUG=0 \
    CPMS_EDITION_SWITCH=0 \
    CPMS_ALLOWED_HOSTS=* \
    CPMS_PORT=8001

# 只装时区数据：PDF 用 reportlab 内置 STSong-Light，无需系统字体
RUN set -eux; \
    if [ -f /etc/apt/sources.list.d/debian.sources ]; then \
        sed -i 's|deb.debian.org|mirrors.aliyun.com|g; s|security.debian.org|mirrors.aliyun.com|g' \
            /etc/apt/sources.list.d/debian.sources; \
    fi; \
    apt-get update; \
    apt-get install -y --no-install-recommends tzdata; \
    rm -rf /var/lib/apt/lists/*; \
    ln -snf /usr/share/zoneinfo/$TZ /etc/localtime; \
    echo $TZ > /etc/timezone

COPY --from=builder /install /usr/local

WORKDIR /app
COPY . /app

# 构建期只建种子库：migrate + 基础数据，不写任何演示业务数据、不建管理员。
# 种子库放 /app/seed，运行时由 entrypoint 复制到数据卷，卷被删可自愈。
RUN set -eux; \
    useradd -r -u 10001 -m -s /usr/sbin/nologin cpms; \
    python manage.py collectstatic --noinput; \
    mkdir -p /app/seed; \
    CPMS_SQLITE_PATH=/app/seed/cpms.sqlite3 python manage.py migrate --noinput; \
    CPMS_SQLITE_PATH=/app/seed/cpms.sqlite3 python manage.py initdata --skip-demo --skip-admin; \
    CPMS_SQLITE_PATH=/app/seed/cpms.sqlite3 python manage.py seed_levels; \
    CPMS_SQLITE_PATH=/app/seed/cpms.sqlite3 python -c "\
import os, django; \
os.environ.setdefault('DJANGO_SETTINGS_MODULE','cpms.settings'); \
django.setup(); \
from core.models import User, OrgUnit, BizApp, GradedSystem, Assessment, AssessItem, Evidence, Gap; \
assert User.objects.count() == 0, '种子库不得含用户'; \
assert OrgUnit.objects.count() == 0, '种子库不得含单位'; \
assert BizApp.objects.count() == 0, '种子库不得含应用'; \
assert GradedSystem.objects.count() == 0, '种子库不得含定级对象'; \
assert Assessment.objects.count() == 0, '种子库不得含测评任务'; \
assert AssessItem.objects.count() == 0, '种子库不得含测评项实例'; \
assert Evidence.objects.count() == 0, '种子库不得含证据'; \
assert Gap.objects.count() == 0, '种子库不得含差距'; \
print('SEED_ASSERT_OK')"; \
    rm -rf /app/media /app/db /app/__pycache__; \
    chmod +x /app/docker/entrypoint.sh; \
    chown -R cpms:cpms /app

USER cpms
EXPOSE 8001

HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8001/login/', timeout=4).status == 200 else 1)"

ENTRYPOINT ["/app/docker/entrypoint.sh"]
