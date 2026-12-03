"""首次启动时落地试用期标记（容器入口调用；幂等）。"""
from django.core.management.base import BaseCommand

from core.services import trial


class Command(BaseCommand):
    help = "写入/读取试用期起始日期，并打印当前试用状态（幂等）"

    def handle(self, *args, **options):
        info = trial.state()
        self.stdout.write(
            f"首次启动 {info['started_at']} · 试用 {info['trial_days']} 天 · "
            f"到期 {info['expire_at']} · 剩余 {info['days_left']} 天"
        )
        if info["licensed"]:
            self.stdout.write(f"已授权，有效期至 {info['license_expire']}")
        elif info["locked"]:
            self.stdout.write(
                self.style.WARNING("试用期已结束，系统处于锁定状态，需导入授权码")
            )
