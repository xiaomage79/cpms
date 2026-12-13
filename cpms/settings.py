"""
Django settings for CPMS（网络安全等级保护管理系统）。

技术栈：Django 6.1.3 + HTMX + Whitenoise + Waitress + MySQL
监听端口：8001（与同机 OSAM 的 8000 区分，见设计说明书 2.1 / 2.4）
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_env_file(path):
    """读取 .env（KEY=VALUE，# 注释）；已存在的环境变量优先，不覆盖。"""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_env_file(BASE_DIR / ".env")


def _env(key, default=""):
    return (os.environ.get(key) or default).strip()


# 密钥、调试开关、允许域名一律环境变量优先，缺省值只服务本机开发。
# 容器镜像由 entrypoint 生成随机密钥并落盘，禁止沿用仓库里的占位值。
SECRET_KEY = _env("CPMS_SECRET_KEY") or "dev-insecure-cpms-change-before-deploy"
DEBUG = _env("CPMS_DEBUG", "1") not in ("0", "false", "False", "no", "off")

# 内网系统，默认放开；生产建议显式填写 CPMS_ALLOWED_HOSTS=host1,host2
ALLOWED_HOSTS = [h.strip() for h in _env("CPMS_ALLOWED_HOSTS", "*").split(",") if h.strip()]

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    "django_htmx",
    "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.auth.middleware.LoginRequiredMiddleware",
    "edition.middleware.EditionContextMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    # 试用期到期锁定（V3.6）：放在版本门禁之前，锁定优先于能力裁剪
    "core.middleware.TrialLockMiddleware",
    # 门禁在 messages 之后：页面被拦时要能给用户一条提示（V3.4）
    "edition.middleware.EditionGateMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
    "core.middleware.OperationLogMiddleware",
]

ROOT_URLCONF = "cpms.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.site_context",
                "core.context_processors.current_task",
            ],
        },
    },
]

WSGI_APPLICATION = "cpms.wsgi.application"

# ---------------------------------------------------------------- 数据库后端（V3.1）
# 环境变量 CPMS_DB 优先（mysql / sqlite，非法值静默回落版本默认）；
# 版本默认：base → SQLite（零配置）、pro / dev → MySQL（贴近生产）。
# 会话切版本只改菜单与能力，不改数据库连接（连接由启动配置决定）。
from edition import CONFIGURED_EDITION

DB_BACKEND = (os.environ.get("CPMS_DB") or "").strip().lower()
if DB_BACKEND not in ("mysql", "sqlite"):
    DB_BACKEND = "sqlite" if CONFIGURED_EDITION == "base" else "mysql"

if DB_BACKEND == "sqlite":
    SQLITE_PATH = Path(os.environ.get("CPMS_SQLITE_PATH") or (BASE_DIR / "db" / "cpms.sqlite3"))
    SQLITE_PATH.parent.mkdir(parents=True, exist_ok=True)
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": SQLITE_PATH,
            "OPTIONS": {
                "timeout": 20,
                "transaction_mode": "IMMEDIATE",  # 写事务直接取写锁，避免锁升级僵持
            },
        }
    }
    # WAL / busy_timeout / foreign_keys 在连接建立时设置（见下）
    if CONFIGURED_EDITION == "pro":
        print("⚠️  专业版使用 SQLite 单文件库：不适合多人并发与备份，仅建议 POC 演示。")
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.mysql",
            "NAME": _env("CPMS_DB_NAME", "cpms"),
            "USER": _env("CPMS_DB_USER", "root"),
            "PASSWORD": _env("CPMS_DB_PASSWORD"),
            "HOST": _env("CPMS_DB_HOST", "127.0.0.1"),
            "PORT": _env("CPMS_DB_PORT", "3306"),
            "OPTIONS": {
                "charset": "utf8mb4",
                "init_command": "SET sql_mode='STRICT_TRANS_TABLES'",
            },
        }
    }

AUTH_USER_MODEL = "core.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
     "OPTIONS": {"min_length": 8}},
]

LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
USE_TZ = False

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# 登录与跳转
LOGIN_URL = "/login/"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/login/"

# CSRF：失败时给可自愈的提示页（默认 403 页会让人以为系统坏了）
CSRF_FAILURE_VIEW = "core.views.errors.csrf_failure"
CSRF_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_SAMESITE = "Lax"
# 允许通过本机 / 局域网地址访问（反向代理或换地址访问时 Origin 校验不至于误拦）
# 部署到域名 / 其他端口时用 CPMS_CSRF_TRUSTED_ORIGINS 覆盖，逗号分隔
CSRF_TRUSTED_ORIGINS = [
    o.strip() for o in _env(
        "CPMS_CSRF_TRUSTED_ORIGINS",
        "http://127.0.0.1:8001,http://localhost:8001,http://[::1]:8001",
    ).split(",") if o.strip()
]

# 上传限制（单文件 20MB，单证据 50MB，见说明书 2.5）
DATA_UPLOAD_MAX_MEMORY_SIZE = 25 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 25 * 1024 * 1024

MESSAGE_STORAGE = "django.contrib.messages.storage.session.SessionStorage"

# 系统展示信息
SYSTEM_NAME = "网络安全等级保护管理系统"
SYSTEM_VERSION = "V1.0"
