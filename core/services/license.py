"""软件许可服务：机器码派生、授权码签发与三重校验（标准库实现）。

- 机器码：db/installation.id（随机安装 ID，删文件即换装）+ MAC + 主机名，
  经 HMAC-SHA256 派生 CPMS-XXXX-XXXX-XXXX-XXXX，页面可复制。
- 授权码：JSON 载荷（机器码指纹 / 类型 / 年数 / 签发日 / 到期日 / 客户 / 数量）
  经 base64 + HMAC 签名，台账 license_key 存 16 位短码、payload 存完整令牌。
- 校验：签名一致性 + 机器码匹配 + 有效期；只校验不拦截，失败在页面顶部提示。
"""
import base64
import hashlib
import hmac
import json
import os
import socket
import uuid
from datetime import date
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from ..models import SystemLicense
from edition import current_edition
from edition.capabilities import EDITION_RANK

INSTALL_FILE_ENV = "CPMS_LICENSE_INSTALL_FILE"
SECRET_ENV = "CPMS_LICENSE_SECRET"


class LicenseError(Exception):
    pass


def _secret():
    return os.environ.get(SECRET_ENV) or settings.SECRET_KEY


def _install_file():
    custom = os.environ.get(INSTALL_FILE_ENV)
    if custom:
        return Path(custom)
    db_dir = settings.DATABASES["default"].get("NAME")
    if db_dir and str(db_dir).endswith(".sqlite3"):
        return Path(str(db_dir)).parent / "installation.id"
    return settings.BASE_DIR / "db" / "installation.id"


def installation_id(write=True):
    """返回（必要时创建）持久化安装 ID；删除文件即视为重新装机。"""
    path = _install_file()
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    value = uuid.uuid4().hex[:16]
    if write:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value, encoding="utf-8")
    return value


def machine_code():
    """派生 CPMS-XXXX-XXXX-XXXX-XXXX 机器码。"""
    raw = f"{installation_id()}|{uuid.getnode()}|{socket.gethostname()}".encode("utf-8")
    digest = hmac.new(_secret().encode("utf-8"), raw, hashlib.sha256).hexdigest().upper()
    groups = [digest[i:i + 4] for i in range(0, 16, 4)]
    return "CPMS-" + "-".join(groups)


def _fingerprint(code):
    return hashlib.sha256(code.encode("utf-8")).hexdigest()[:16]


def _sign(payload_text):
    return hmac.new(_secret().encode("utf-8"), payload_text.encode("utf-8"), hashlib.sha256).hexdigest()[:16]


def issue(customer, edition, years, issue_day, max_users=0, max_systems=0, machine=None):
    """签发授权：返回 (短码, 完整令牌, 载荷 dict)。"""
    years = int(years)
    if years not in (1, 2, 3, 4, 5):
        raise LicenseError("有效期只能为 1～5 年整数")
    try:
        year = issue_day.year + years
        expire_day = issue_day.replace(year=year)
    except ValueError:  # 2 月 29 日回退到 2 月 28 日
        expire_day = issue_day.replace(year=year, day=28)
    machine = machine or machine_code()
    payload = {
        "fingerprint": _fingerprint(machine),
        "edition": edition,
        "years": years,
        "issue_date": issue_day.isoformat(),
        "expire_date": expire_day.isoformat(),
        "customer": customer or "",
        "max_users": int(max_users or 0),
        "max_systems": int(max_systems or 0),
    }
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    token = base64.b64encode(text.encode("utf-8")).decode("ascii") + "." + _sign(text)
    return _sign(text)[:16].upper(), token, payload


def verify(token, expected_machine=None, required_edition=None):
    """校验完整授权码：签名 + 机器码 + 版本 + 有效期，返回载荷 dict。"""
    if not token or "." not in token:
        raise LicenseError("授权码格式不正确（缺少签名段）")
    body, signature = token.rsplit(".", 1)
    try:
        text = base64.b64decode(body.encode("ascii")).decode("utf-8")
        payload = json.loads(text)
    except Exception:
        raise LicenseError("授权码内容无法解析")
    if not hmac.compare_digest(_sign(text), signature):
        raise LicenseError("授权码签名校验失败（签发端与部署端密钥不一致，或授权码被篡改）")
    machine = expected_machine or machine_code()
    if payload.get("fingerprint") != _fingerprint(machine):
        raise LicenseError("机器码不匹配（换机或重装须重新签发授权）")
    # 版本绑定（V3.4）：高版本授权可覆盖低版本运行，反之拒绝；开发版不校验
    required = required_edition or current_edition()
    licensed = payload.get("edition") or "pro"  # 历史载荷无版本字段，按专业版处理
    if required != "dev" and EDITION_RANK.get(licensed, 0) < EDITION_RANK.get(required, 99):
        raise LicenseError(
            f"授权版本为 {licensed}，低于当前运行版本 {required}；请更换对应版本的授权码"
        )
    try:
        expire = date.fromisoformat(payload["expire_date"])
    except (KeyError, ValueError):
        raise LicenseError("授权码缺少合法的到期日期")
    if expire < date.today():
        raise LicenseError("授权已过期")
    return payload


def status():
    """当前授权状态：licensed / unlicensed / expired / invalid。只提示不拦截。"""
    machine = machine_code()
    edition = current_edition()
    rows = SystemLicense.objects.filter(source__in=("signed", "imported")).order_by("-created_at")
    for row in rows:
        try:
            payload = verify(row.payload, machine, edition)
        except LicenseError:
            continue
        SystemLicense.objects.filter(pk=row.pk).update(verified_at=timezone.now())
        return {
            "state": "licensed", "license": row, "payload": payload,
            "machine_code": machine, "edition": payload.get("edition") or "pro",
            "limits": {
                "max_users": int(payload.get("max_users") or 0),
                "max_systems": int(payload.get("max_systems") or 0),
            },
        }
    if rows.exists():
        return {"state": "unlicensed", "license": None, "machine_code": machine,
                "message": "本机未找到有效授权（授权码不匹配、版本不符、签名错误或已过期）"}
    return {"state": "unlicensed", "license": None, "machine_code": machine,
            "message": "尚未导入授权码"}


def limit(name):
    """取授权上限（0 表示不限制；未授权同样不限制，仅页面提示）。"""
    try:
        state = status()
    except Exception:
        return 0
    return int((state.get("limits") or {}).get(name) or 0)
