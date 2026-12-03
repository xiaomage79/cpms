"""编号服务：证据编号 / 任务编号 / 差距编号。

取号一律走序列表 + 行锁（SELECT ... FOR UPDATE），不用 MAX+1，避免并发重号。
"""
from django.db import transaction
from django.utils import timezone

from ..models import Assessment, NoSequence, SystemConfig


def _next(scope_key: str, digits: int) -> int:
    """在事务内取下一个流水号，返回整数。调用方需保证已在事务中或由本函数开启。"""
    with transaction.atomic():
        seq, created = NoSequence.objects.select_for_update().get_or_create(
            scope_key=scope_key, defaults={"current_value": 0}
        )
        if not created:
            seq = NoSequence.objects.select_for_update().get(pk=seq.pk)
        seq.current_value += 1
        seq.save(update_fields=["current_value", "updated_at"])
        return seq.current_value


def _fmt(value: int, digits: int) -> str:
    return str(value).zfill(digits)


def next_assessment_code(year: int | None = None) -> str:
    """任务编号 AS2026-001。"""
    year = year or timezone.now().year
    n = _next(f"AS-{year}", 3)
    return f"AS{year}-{_fmt(n, 3)}"


def next_evidence_no(assessment: Assessment, class_code: str | None = None) -> str:
    """证据编号 AS2026-001-04-001：测评任务编号-安全类章节号-本章节序号。

    序号作用域为「任务 + 安全类」，每个任务每章独立从 1 起，天然按任务分段，
    不会出现同一章下多个任务共用流水。未指定安全类的用 00 段。
    序号固定 3 位（每任务每章 999 条上限，实测单任务单类远低于此）。
    """
    cls = class_code or "00"
    n = _next(f"EV-{assessment.code}-{cls}", 3)
    return f"{assessment.code}-{cls}-{_fmt(n, 3)}"


def next_gap_no(assessment: Assessment) -> str:
    """差距编号 GAP-AS2026-001-001，按任务分段。"""
    cfg = SystemConfig.get_solo()
    n = _next(f"{cfg.gap_prefix}-{assessment.code}", 3)
    return f"{cfg.gap_prefix}-{assessment.code}-{_fmt(n, 3)}"
