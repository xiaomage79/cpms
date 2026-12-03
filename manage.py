#!/usr/bin/env python
"""Django 命令行入口。"""
import os
import sys


def main():
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cpms.settings")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "无法导入 Django，请确认已执行 uv sync 且虚拟环境可用。"
        ) from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
