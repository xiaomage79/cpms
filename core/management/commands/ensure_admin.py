"""首启创建管理员（容器镜像用，幂等）。

镜像种子库里不含任何用户（``auth_user`` 为 0 行）。容器每次启动都会执行本命令：
- 目标账号已存在 → 跳过，重启不会重置密码；
- 不存在 → 按 ``--password`` / ``CPMS_ADMIN_PASSWORD`` 创建，两者都没有则随机
  16 位并**只打印一次**到启动日志，避免镜像里带固定口令。
"""
import os
import secrets
import string

from django.core.management.base import BaseCommand

from core.models import User


class Command(BaseCommand):
    help = "首启创建管理员（已存在则跳过）"

    def add_arguments(self, parser):
        parser.add_argument("--username", default="admin", help="管理员账号，默认 admin")
        parser.add_argument("--password", default="", help="管理员密码；留空取 CPMS_ADMIN_PASSWORD，再空则随机")
        parser.add_argument("--real-name", default="系统管理员", help="真实姓名")

    def handle(self, *args, **options):
        username = (options["username"] or "admin").strip()
        if User.objects.filter(username=username).exists():
            self.stdout.write(f"管理员 {username} 已存在，跳过")
            return

        password = (options["password"] or os.environ.get("CPMS_ADMIN_PASSWORD") or "").strip()
        generated = False
        if not password:
            alphabet = string.ascii_letters + string.digits
            password = "".join(secrets.choice(alphabet) for _ in range(16))
            generated = True
        elif len(password) < 8:
            self.stderr.write("管理员密码少于 8 位，拒绝创建")
            return

        User.objects.create_superuser(
            username=username,
            password=password,
            role="admin",
            real_name=(options["real_name"] or "系统管理员"),
        )
        self.stdout.write(f"管理员 {username} 已创建")
        if generated:
            self.stdout.write("=" * 56)
            self.stdout.write(f"  初始密码：{password}")
            self.stdout.write("  仅显示一次，请立即登录后修改")
            self.stdout.write("=" * 56)
