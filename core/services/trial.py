"""试用期与授权锁定：首次启动计时，30 天到期后全站锁定。

口径（V3.6，用户确认）：
- 起算点 = 首次启动（首次访问时惰性写入标记文件，与 ``installation.id`` 同目录）；
  删库不重置试用，删数据目录才视为重新装机。
- 时长取 ``CPMS_TRIAL_DAYS``，缺省 30 天。
- 已导入有效授权码则不锁定；授权自身过期同样锁定。
- 开发版（``CPMS_EDITION=dev``）为内部环境，不参与试用锁定。
"""
import json
import os
from datetime import date, timedelta
from pathlib import Path

from django.conf import settings

TRIAL_DAYS_ENV = "CPMS_TRIAL_DAYS"
TRIAL_FILE_ENV = "CPMS_TRIAL_FILE"
DEFAULT_DAYS = 30


def trial_days() -> int:
    raw = (os.environ.get(TRIAL_DAYS_ENV) or "").strip()
    try:
        value = int(raw)
    except (TypeError, ValueError):
        return DEFAULT_DAYS
    return value if value > 0 else DEFAULT_DAYS


def _marker_file() -> Path:
    custom = (os.environ.get(TRIAL_FILE_ENV) or "").strip()
    if custom:
        return Path(custom)
    from .license import _install_file

    return _install_file().parent / "install.json"


def _read_marker() -> dict:
    path = _marker_file()
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def started_at() -> date:
    """首次启动日期；不存在则写入当天（幂等，写入失败也不影响本次判定）。"""
    marker = _read_marker()
    raw = (marker.get("first_run") or "").strip()
    if raw:
        try:
            return date.fromisoformat(raw)
        except ValueError:
            pass
    today = date.today()
    path = _marker_file()
    try:
        marker["first_run"] = today.isoformat()
        marker.setdefault("version", "3.6")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(marker, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass
    return today


def licensed_info():
    """有效授权信息；无有效授权返回 (None, 失败原因)。"""
    from . import license as license_service

    try:
        state = license_service.status()
    except Exception:
        return None, "授权状态读取失败"
    if state.get("state") == "licensed":
        payload = state.get("payload") or {}
        return state, ""
    return None, state.get("message") or "尚未导入有效授权码"


def state(edition: str | None = None) -> dict:
    """当前试用 / 授权状态（供中间件、上下文与页面共用）。"""
    from edition import current_edition

    edition = edition or current_edition()
    days = trial_days()
    start = started_at()
    expire = start + timedelta(days=days)
    today = date.today()
    left = (expire - today).days

    licensed, reason = licensed_info()
    license_expire = None
    if licensed:
        payload = licensed.get("payload") or {}
        try:
            license_expire = date.fromisoformat(payload.get("expire_date"))
        except (TypeError, ValueError):
            license_expire = None

    is_dev = edition == "dev"
    expired = (not licensed) and left < 0
    locked = expired and not is_dev

    return {
        "edition": edition,
        "trial_days": days,
        "started_at": start,
        "expire_at": expire,
        "days_left": left,
        "in_trial": not licensed and not expired,
        "licensed": bool(licensed),
        "license_expire": license_expire,
        "expired": expired,
        "locked": locked,
        "reason": "" if licensed else reason,
    }
