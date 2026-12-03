"""补齐一 / 二 / 四级测评项与各级安全类权重（V3.2，幂等）。"""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import Class, ClassWeight, Control, Item, StdVersion
from core.seed_items import CLASSES, ITEMS
from core.seed_levels import LEVEL4_NOTES, LEVEL_COUNTS


class Command(BaseCommand):
    help = "按 GB/T 22239-2019 补齐一/二/四级条款要点与权重（幂等）"

    @transaction.atomic
    def handle(self, *args, **options):
        std = StdVersion.objects.filter(is_current=True).first()
        if std is None:
            self.stderr.write("缺少当前标准版本，请先执行 initdata")
            return

        class_map = {c.code: c for c in Class.objects.filter(std_version=std)}
        ctrl_map = {
            (c.sec_class.code, c.code): c
            for c in Control.objects.filter(sec_class__std_version=std)
        }
        l3_by_ctrl = {}
        for code, class_code, ctrl_code, title, req, imp, method, _seq in ITEMS:
            l3_by_ctrl.setdefault(ctrl_code, []).append(
                (code, class_code, ctrl_code, title, req, imp, method)
            )

        created = updated = 0
        totals = {}
        for level in (1, 2, 4):
            count = 0
            for ctrl_code, nums in LEVEL_COUNTS.items():
                want = nums[0 if level == 1 else (1 if level == 2 else 3)]
                if not want:
                    continue
                class_code = ctrl_code.split("-")[0]
                cls = class_map.get(class_code)
                ctrl = ctrl_map.get((class_code, ctrl_code))
                if cls is None or ctrl is None:
                    continue
                sources = l3_by_ctrl.get(ctrl_code, [])
                if not sources:
                    continue
                note = LEVEL4_NOTES.get(ctrl_code, "") if level == 4 else ""
                for seq in range(1, want + 1):
                    src = sources[(seq - 1) % len(sources)]
                    code = f"L{level}-{class_code}-{ctrl_code.split('-', 1)[1]}-{seq:02d}"
                    title = src[3]
                    req = src[4]
                    imp = src[5]
                    method = src[6]
                    if level == 4 and seq > len(sources):
                        title = f"{title}（四级强化）"
                        req = f"{req}。四级强化：{note or '在三级要求基础上进一步强化本控制点要求。'}"
                        if imp == "normal":
                            imp = "important"
                    item, is_new = Item.objects.update_or_create(
                        code=code,
                        defaults={
                            "std_version": std, "sec_class": cls, "control": ctrl,
                            "clause_no": "", "title": title[:200], "requirement": req,
                            "importance": imp, "method": method, "levels": str(level),
                            "ext_type": "general", "sort": seq, "is_active": True,
                        },
                    )
                    created += 1 if is_new else 0
                    updated += 0 if is_new else 1
                    count += 1
            totals[level] = count

        # 各级权重：沿用三级权重结构，按等级独立存行
        for level in (1, 2, 4):
            for code, _name, _part, weight in CLASSES:
                ClassWeight.objects.update_or_create(
                    std_version=std, level=level, sec_class=class_map[code],
                    defaults={"weight": Decimal(weight)},
                )

        self.stdout.write(
            f"条款新增 {created} / 更新 {updated}；各级项数："
            + "，".join(f"{k}级 {v}" for k, v in totals.items())
        )
        self.stdout.write(
            f"权重：{ClassWeight.objects.filter(std_version=std).count()} 条"
            f"（含三级 10 条）"
        )
