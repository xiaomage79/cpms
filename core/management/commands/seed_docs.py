"""把随镜像分发的法规 / 标准原文挂到台账（不覆盖已有附件）。

镜像里不放业务 media（演示数据、客户附件），只带 ``seed_media``：
    seed_media/law/*.pdf
    seed_media/standard/*.pdf
    seed_media/docs_map.json     ← 台账条目与文件的对应关系

本命令按映射把文件复制进 ``MEDIA_ROOT/docs/{law,standard}/`` 并回写
``document_path / document_name / document_size``。已有原文的条目默认跳过，
因此换镜像不会覆盖客户自己替换的版本。
"""
import json
import shutil
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.utils import timezone

from core.models import IndustryStandard, LawRegulation

KINDS = (
    ("law", LawRegulation, "name"),
    ("standard", IndustryStandard, "code"),
)


class Command(BaseCommand):
    help = "挂载随镜像分发的法规 / 标准原文（不覆盖已有）"

    def add_arguments(self, parser):
        parser.add_argument("--map", dest="map_file", default="seed_media/docs_map.json")
        parser.add_argument("--src", dest="src_dir", default="seed_media")
        parser.add_argument("--force", action="store_true", help="覆盖已有原文")

    def handle(self, *args, **options):
        map_file = Path(options["map_file"])
        src_dir = Path(options["src_dir"])
        if not map_file.exists():
            self.stdout.write(f"未找到映射文件 {map_file}，跳过原文挂载")
            return

        data = json.loads(map_file.read_text(encoding="utf-8"))
        media_root = Path(settings.MEDIA_ROOT)
        attached = skipped = missing = 0

        for kind, model, key_field in KINDS:
            for row in data.get(kind, []):
                obj = model.objects.filter(**{key_field: row["key"]}).first()
                if obj is None:
                    missing += 1
                    continue
                # 库里有路径且文件确实在 → 视为客户已自备，跳过；
                # 库里有路径但文件丢了（media 卷被清空 / 换了新卷）→ 重新补挂。
                if obj.document_path and not options["force"]:
                    if (media_root / obj.document_path).exists():
                        skipped += 1
                        continue
                source = src_dir / kind / row["file"]
                if not source.exists():
                    missing += 1
                    continue
                rel = f"docs/{kind}/{row['file']}"
                dest = media_root / rel
                if not dest.exists() or options["force"]:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, dest)
                obj.document_path = rel
                obj.document_name = row.get("name") or source.name
                obj.document_size = dest.stat().st_size
                obj.document_uploaded_at = timezone.now()
                obj.save(update_fields=[
                    "document_path", "document_name", "document_size", "document_uploaded_at",
                ])
                attached += 1

        self.stdout.write(f"原文挂载：新挂 {attached}，已有跳过 {skipped}，缺文件或条目 {missing}")
