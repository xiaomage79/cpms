"""导入法规 / 行业标准原文：优先本地目录，缺失时按公开 URL 补下（V3.2，V3.3 扩展法规外链）。

用法：
    python manage.py import_docs
    python manage.py import_docs --law-dir <目录> --standard-dir <目录>
    python manage.py import_docs --no-online

只更新现有 13 条法规 + 13 条标准的 document_* 与 source_url 字段；
不新增记录、不改元数据、不覆盖已有附件。
V3.3 新增 LAW_ONLINE_FILES：对本地目录缺失的 6 条法规，按外部检索确认的
官方 / 政府站点 PDF 直链补下；source_url 保留对应的法规发布页面。
"""
import argparse
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import IndustryStandard, LawRegulation
from core.services import files as file_service

DEFAULT_LAW_DIR = Path(r"D:\temp\uv\envs\法律法规")
DEFAULT_STANDARD_DIR = Path(r"D:\temp\uv\envs\行业标准")

# 文件名 -> 台账名称（仅本地实际存在的命中项）
LAW_FILES = {
    "中华人民共和国网络安全法.pdf": "中华人民共和国网络安全法",
    "中华人民共和国数据安全法.pdf": "中华人民共和国数据安全法",
    "中华人民共和国个人信息保护法.pdf": "中华人民共和国个人信息保护法",
    "关键信息基础设施安全保护条例.pdf": "关键信息基础设施安全保护条例",
    "中华人民共和国计算机信息系统安全保护条例.pdf": "计算机信息系统安全保护条例",
    "商用密码管理条例.pdf": "商用密码管理条例",
    "数据出境安全评估办法.pdf": "数据出境安全评估办法",
}
STANDARD_FILES = {
    "信息安全技术 网络安全等级保护基本要求.pdf": "GB/T 22239-2019",
    "信息安全技术 网络安全等级保护安全设计技术要求.pdf": "GB/T 25070-2019",
    "信息安全技术 个人信息安全规范.pdf": "GB/T 35273-2020",
}

# 本地缺失、但找到公开可下载 PDF 的条目（id -> URL）
ONLINE_FILES = {
    "GB/T 28448-2019": (
        "https://www.safehegui.com/dl.php?id=gbt-28448-2019",
        "GB_T 28448-2019 网络安全等级保护测评要求.pdf",
    ),
    "GB/T 20984-2022": (
        "https://www.safehegui.com/dl.php?id=gbt-20984-2022",
        "GB_T 20984-2022 信息安全风险评估方法.pdf",
    ),
}

# V3.3：本地目录缺失的 6 条法规，按外部检索确认的公开 PDF 补下。
# 格式：法规名 -> (PDF 直链, 保存文件名, 法规发布页面 URL)
LAW_ONLINE_FILES = {
    "中华人民共和国密码法": (
        "https://amr.yn.gov.cn/ztzl/gjaqxcjy/202404/P020260820806530468292.pdf",
        "中华人民共和国密码法.pdf",
        "http://www.npc.gov.cn/c2/c30834/201910/t20191026_301700.html",
    ),
    "中华人民共和国保守国家秘密法": (
        "https://cgzf.sh.gov.cn/cmsres/30/30b59a83347048099f09d519e94854be/14835c5d9d2cf4304114ba78db7873cc.pdf",
        "中华人民共和国保守国家秘密法.pdf",
        "https://www.gov.cn/govweb/yaowen/liebiao/202402/content_6934648.htm",
    ),
    "网络数据安全管理条例": (
        "http://xzfg.moj.gov.cn/law/download?LawID=1734&type=pdf",
        "网络数据安全管理条例.pdf",
        "https://www.gov.cn/zhengce/content/202409/content_6977766.htm",
    ),
    "信息安全等级保护管理办法": (
        "https://nic.upc.edu.cn/_upload/article/files/af/0d/892d8881475ca517f5a2f8148a82/69a5052a-9d7c-4471-89c6-663703838172.pdf",
        "信息安全等级保护管理办法.pdf",
        "https://app.mps.gov.cn/gdnps/pc/content.jsp?id=7424075",
    ),
    "网络安全审查办法": (
        "http://www.miit.gov.cn/api-gateway/jpaas-web-server/front/document/file-download"
        "?fileUrl=/cms_files/filemanager/1226211233/attach/20235/36d3d27fbb0a4e699298920959fd4ea0.pdf"
        "&fileName=36d3d27fbb0a4e699298920959fd4ea0.pdf",
        "网络安全审查办法.pdf",
        "https://www.cac.gov.cn/2022-01/04/c_1642894602182845.htm",
    ),
    "贯彻落实网络安全等级保护制度的指导意见": (
        "https://www.jinjiang.gov.cn/xxgk/zfxxgkzl/bmzfxxgk/gaj/zfxxgkml/202010/P020210321710133085927.pdf",
        "贯彻落实网络安全等级保护制度的指导意见.pdf",
        "https://www.mps.gov.cn:8000/n6557558/c7369310/content.html",
    ),
}

# 未能下载原文的条目：仅登记来源 URL，保留 need_verify
SOURCE_URLS = {
    "中华人民共和国密码法": "http://www.npc.gov.cn/c2/c30834/201910/t20191026_301700.html",
    "中华人民共和国保守国家秘密法": "https://www.npc.gov.cn/",
    "网络数据安全管理条例": "https://www.gov.cn/zhengce/content/202409/content_6977766.htm",
    "信息安全等级保护管理办法": "https://app.mps.gov.cn/gdnps/pc/content.jsp?id=7424075",
    "贯彻落实网络安全等级保护制度的指导意见": "https://www.mps.gov.cn/",
    "网络安全审查办法": "https://www.cac.gov.cn/2022-01/04/c_1642894602182845.htm",
    "GB/T 22240-2020": "https://openstd.samr.gov.cn/",
    "GB/T 25058-2019": "https://openstd.samr.gov.cn/",
    "GB/T 28449-2018": "https://openstd.samr.gov.cn/",
    "GB/T 39786-2021": "https://openstd.samr.gov.cn/",
    "GB/T 36627-2018": "https://openstd.samr.gov.cn/",
    "GB 17859-1999": "https://openstd.samr.gov.cn/",
    "GB/T 31167-2023": "https://openstd.samr.gov.cn/",
    "GB/T 31168-2023": "https://openstd.samr.gov.cn/",
}


class Command(BaseCommand):
    help = "从本地目录 / 公开 URL 导入法规标准原文（幂等，不覆盖已有附件）"

    def add_arguments(self, parser):
        parser.add_argument("--law-dir", default=str(DEFAULT_LAW_DIR))
        parser.add_argument("--standard-dir", default=str(DEFAULT_STANDARD_DIR))
        parser.add_argument("--no-online", action="store_true")

    @transaction.atomic
    def handle(self, *args, **opts):
        law_dir = Path(opts["law_dir"])
        std_dir = Path(opts["standard_dir"])
        stats = {"local": 0, "online": 0, "skipped": 0, "missing": 0, "urls": 0}

        def attach(obj, src: Path | str, source_url: str, kind: str,
                   filename_hint: str = "") -> bool:
            if obj.document_path:
                stats["skipped"] += 1
                return False
            if isinstance(src, Path):
                if not src.exists():
                    stats["missing"] += 1
                    return False
                data = src.read_bytes()
                filename = src.name
                key = "local"
            else:
                import urllib.request
                try:
                    req = urllib.request.Request(
                        src, headers={"User-Agent": "Mozilla/5.0 (compatible; CPMS doc import)"}
                    )
                    with urllib.request.urlopen(req, timeout=60) as resp:
                        data = resp.read()
                    filename = filename_hint or f"{kind}.pdf"
                except Exception as exc:
                    self.stdout.write(f"  ! 下载失败 {obj.pk}: {exc}")
                    stats["missing"] += 1
                    return False
                key = "online"
            if not data.startswith(b"%PDF") and not data.startswith(b"PK"):
                self.stdout.write(f"  ! 非 PDF/Word 文件，跳过 {obj.pk}")
                stats["missing"] += 1
                return False
            file_service.save_bytes(obj, filename, data, kind, max_mb=50)
            obj.source_url = source_url
            obj.save(update_fields=["source_url"])
            stats[key] += 1
            return True

        for filename, name in LAW_FILES.items():
            obj = LawRegulation.objects.filter(name=name, is_deleted=False).first()
            if obj is None:
                stats["missing"] += 1
                continue
            attach(obj, law_dir / filename, f"本地目录：{law_dir / filename}", "law")

        for filename, code in STANDARD_FILES.items():
            obj = IndustryStandard.objects.filter(code=code, is_deleted=False).first()
            if obj is None:
                stats["missing"] += 1
                continue
            attach(obj, std_dir / filename, f"本地目录：{std_dir / filename}", "standard")

        if not opts["no_online"]:
            for name, (url, filename, page_url) in LAW_ONLINE_FILES.items():
                obj = LawRegulation.objects.filter(name=name, is_deleted=False).first()
                if obj:
                    attach(obj, url, page_url, "law", filename)
            for code, (url, filename) in ONLINE_FILES.items():
                obj = IndustryStandard.objects.filter(code=code, is_deleted=False).first()
                if obj:
                    attach(obj, url, url, "standard", filename)

        for name, url in SOURCE_URLS.items():
            obj = LawRegulation.objects.filter(name=name, is_deleted=False).first()
            obj = obj or IndustryStandard.objects.filter(code=name, is_deleted=False).first()
            if obj and not obj.source_url:
                obj.source_url = url
                obj.save(update_fields=["source_url"])
                stats["urls"] += 1

        self.stdout.write(
            f"原文导入完成：本地 {stats['local']}，联网 {stats['online']}，"
            f"已有附件跳过 {stats['skipped']}，缺失/失败 {stats['missing']}，登记 URL {stats['urls']}"
        )
        for kind, model in (("法规", LawRegulation), ("标准", IndustryStandard)):
            total = model.objects.filter(is_deleted=False).count()
            with_doc = model.objects.filter(is_deleted=False).exclude(document_path="").count()
            self.stdout.write(f"  {kind}：{with_doc}/{total} 条有原文附件")
