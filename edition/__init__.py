"""版本装配：base（基础版）/ pro（专业版）/ dev（开发版）。

设计口径（对齐参考说明书 2.8 / 3.56 / 3.57）：
- 启动配置读环境变量 CPMS_EDITION，未设置或非法值默认 dev（既有部署功能不变）。
- 会话覆盖只影响当前浏览器，且仅在「启动配置为 dev + CPMS_EDITION_SWITCH 未关闭 + 当前账号超管」时生效。
- 数据库后端由启动时的版本默认值/环境变量决定，**不随会话切换**（见 settings.DATABASES）。
"""
import os
import threading

VALID_EDITIONS = ("base", "pro", "dev")
LABELS = {"base": "基础版", "pro": "专业版", "dev": "开发版"}


def _configured():
    raw = (os.environ.get("CPMS_EDITION") or "").strip().lower()
    return raw if raw in VALID_EDITIONS else "dev"


CONFIGURED_EDITION = _configured()
EDITION_SWITCH = os.environ.get("CPMS_EDITION_SWITCH", "1").strip().lower() not in ("0", "false", "no")

SESSION_KEY = "cpms_edition_override"
_local = threading.local()


def current_edition():
    """当前请求生效版本：会话覆盖（若允许）→ 配置 → dev。"""
    override = getattr(_local, "edition", None)
    return override if override in VALID_EDITIONS else CONFIGURED_EDITION


def set_scoped_edition(value):
    _local.edition = value if value in VALID_EDITIONS else None


def clear_scoped_edition():
    _local.edition = None


def can_switch(user):
    """是否允许该账号使用版本切换入口。"""
    return (
        CONFIGURED_EDITION == "dev"
        and EDITION_SWITCH
        and bool(user and getattr(user, "is_authenticated", False)
                 and (getattr(user, "is_superuser", False) or getattr(user, "role", None) == "admin"))
    )


def label(code=None):
    return LABELS.get(code or current_edition(), code or "")
