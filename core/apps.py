from django.apps import AppConfig
from django.db.backends.signals import connection_created


def _sqlite_pragmas(sender, connection, **kwargs):
    """SQLite 连接建立时设置 WAL 等参数（提升并发、避免 database is locked）。"""
    if connection.vendor != "sqlite":
        return
    with connection.cursor() as cur:
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.execute("PRAGMA busy_timeout=20000")
        cur.execute("PRAGMA foreign_keys=ON")


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "core"
    verbose_name = "等级保护测评"

    def ready(self):
        connection_created.connect(_sqlite_pragmas, dispatch_uid="cpms.sqlite.pragmas")
