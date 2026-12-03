"""初始化数据：管理员、标准版本、条款库、权重、示例数据、系统配置。

幂等：重复执行只补缺失、更新要点，不产生重复行。
"""
import os
import secrets
import string
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import (
    Class as SecClass,
    ClassWeight,
    Control,
    GradedSystem,
    Item,
    OrgUnit,
    StdVersion,
    SystemConfig,
    User,
)
from core.seed_items import CLASSES, CONTROLS, ITEMS

STD_NO = "GB/T 22239-2019"
STD_NAME = "信息安全技术 网络安全等级保护基本要求"


class Command(BaseCommand):
    help = "初始化 CPMS 基础数据（幂等）"

    def add_arguments(self, parser):
        parser.add_argument("--skip-demo", action="store_true", help="不写示例单位与定级对象")
        parser.add_argument("--skip-admin", action="store_true",
                            help="不建 admin（容器镜像用，首启由 ensure_admin 建号）")

    @transaction.atomic
    def handle(self, *args, **options):
        self.stdout.write("== 初始化 CPMS ==")

        # 1 管理员
        if options.get("skip_admin"):
            self.stdout.write("  跳过管理员创建（交由 ensure_admin / 部署方设置）")
        else:
            admin, created = User.objects.get_or_create(
                username="admin",
                defaults={"real_name": "系统管理员", "role": "admin",
                          "is_staff": True, "is_superuser": True},
            )
            if created:
                pwd = (os.environ.get("CPMS_ADMIN_PASSWORD") or "").strip()
                generated = False
                if not pwd:
                    pwd = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(16))
                    generated = True
                admin.set_password(pwd)
                admin.save()
                self.stdout.write("  管理员 admin 已创建")
                if generated:
                    self.stdout.write(f"  初始密码：{pwd}（仅显示一次，请登录后修改）")
            else:
                self.stdout.write("  管理员 admin 已存在，跳过")

        # 2 标准版本
        std, _ = StdVersion.objects.get_or_create(
            std_no=STD_NO,
            defaults={"name": STD_NAME, "is_current": True,
                      "description": "等级保护 2.0 核心标准，本期落地第三级"},
        )
        if not std.is_current:
            std.is_current = True
            std.save(update_fields=["is_current"])
        StdVersion.objects.exclude(pk=std.pk).update(is_current=False)

        # 3 安全类
        class_map = {}
        for code, name, part, _weight in CLASSES:
            obj, _ = SecClass.objects.get_or_create(
                std_version=std, code=code,
                defaults={"name": name, "part": part, "sort": int(code)},
            )
            class_map[code] = obj
        self.stdout.write(f"  安全类 {SecClass.objects.filter(std_version=std).count()} 个")

        # 4 控制点
        for class_code, ctrl_code, ctrl_name, sort in CONTROLS:
            Control.objects.get_or_create(
                sec_class=class_map[class_code], code=ctrl_code,
                defaults={"name": ctrl_name, "sort": sort},
            )
        self.stdout.write(f"  控制点 {Control.objects.filter(sec_class__std_version=std).count()} 个")

        # 5 测评项
        created_cnt = updated_cnt = 0
        sort_by_class = {}
        for code, class_code, ctrl_code, title, req, imp, method, _seq in ITEMS:
            sec_class = class_map[class_code]
            control = Control.objects.get(sec_class=sec_class, code=ctrl_code)
            sort_by_class[class_code] = sort_by_class.get(class_code, 0) + 1
            obj, is_new = Item.objects.update_or_create(
                code=code,
                defaults={
                    "std_version": std,
                    "sec_class": sec_class,
                    "control": control,
                    "title": title[:200],
                    "requirement": req,
                    "importance": imp,
                    "method": method,
                    "levels": "3",
                    "ext_type": "general",
                    "sort": sort_by_class[class_code],
                    "is_active": True,
                },
            )
            created_cnt += 1 if is_new else 0
            updated_cnt += 0 if is_new else 1
        total = Item.objects.filter(std_version=std).count()
        tech = Item.objects.filter(std_version=std, sec_class__part="tech").count()
        mgmt = Item.objects.filter(std_version=std, sec_class__part="mgmt").count()
        self.stdout.write(
            f"  测评项 新增 {created_cnt} / 更新 {updated_cnt}，库内共 {total} 条（技术 {tech} / 管理 {mgmt}）"
        )
        if total != 211:
            self.stdout.write(self.style.WARNING("  ! 测评项条数不等于 211，请检查种子数据"))

        # 6 三级权重
        for code, name, part, weight in CLASSES:
            ClassWeight.objects.update_or_create(
                std_version=std, level=3, sec_class=class_map[code],
                defaults={"weight": Decimal(weight)},
            )
        ws = ClassWeight.objects.filter(std_version=std, level=3)
        self.stdout.write(f"  三级权重 {ws.count()} 条，合计 {sum(w.weight for w in ws)}")

        # 7 示例数据
        if not options["skip_demo"]:
            unit, _ = OrgUnit.objects.get_or_create(
                code="DEMO001",
                defaults={"name": "示例单位（某某集团）", "contact": "张工",
                          "phone": "13800000000", "description": "初始化示例数据，可删除"},
            )
            GradedSystem.objects.get_or_create(
                code="SYS-DEMO-001",
                defaults={
                    "unit": unit, "name": "示例业务系统", "level": 3,
                    "filing_no": "11000000000-00001", "industry": "其他",
                    "net_type": "non_secret", "owner": "李工", "owner_phone": "13900000000",
                    "assess_cycle": 12, "status": "running",
                    "description": "初始化示例定级对象，可删除",
                },
            )

        # 8 信息中心：法律法规与行业标准（按名称 / 编号幂等，只补缺失不动已有）
        from core.models import IndustryStandard, LawRegulation
        from core.seed_info import LAWS, STANDARDS

        law_new = 0
        for (name, doc_no, law_type, issuer, pub, eff, status, summary, relation) in LAWS:
            _, is_new = LawRegulation.objects.get_or_create(
                name=name,
                defaults={
                    "doc_no": doc_no, "law_type": law_type, "issuer": issuer,
                    "publish_date": pub, "effective_date": eff, "status": status,
                    "summary": summary, "relation": relation, "need_verify": True,
                },
            )
            law_new += 1 if is_new else 0
        self.stdout.write(
            f"  法律法规 新增 {law_new}，库内共 {LawRegulation.objects.filter(is_deleted=False).count()} 条"
        )

        std_new = 0
        for (code, name, topic, issuer, pub, eff, status, relation, tags) in STANDARDS:
            _, is_new = IndustryStandard.objects.get_or_create(
                code=code,
                defaults={
                    "name": name, "topic": topic, "issuer": issuer,
                    "publish_date": pub, "effective_date": eff, "status": status,
                    "relation": relation, "tags": tags, "need_verify": True,
                },
            )
            std_new += 1 if is_new else 0
        self.stdout.write(
            f"  行业标准 新增 {std_new}，库内共 {IndustryStandard.objects.filter(is_deleted=False).count()} 条"
        )

        # 9 系统配置
        SystemConfig.get_solo()

        self.stdout.write(self.style.SUCCESS("== 初始化完成 =="))
