"""dbcheck：在当前生效数据库后端上跑代表性查询，验证双后端一致性。

用法：python manage.py dbcheck [--json]
"""
import json

from django.core.management.base import BaseCommand
from django.db import connection
from django.db.models import Count, Q

from core.models import FilingMaterial, GradedSystem, Item, OrgUnit, StdVersion, SystemLicense


class Command(BaseCommand):
    help = "在当前数据库后端上执行代表性查询自检"

    def add_arguments(self, parser):
        parser.add_argument("--json", action="store_true", dest="as_json")

    def handle(self, *args, **opts):
        results = []

        def check(name, fn):
            try:
                value = fn()
                results.append({"name": name, "ok": True, "value": str(value)[:120]})
            except Exception as exc:
                results.append({"name": name, "ok": False, "value": f"{type(exc).__name__}: {exc}"})

        check("后端引擎", lambda: connection.vendor)
        check("数据库连接", lambda: connection.cursor() and "ok")
        check("迁移状态", lambda: len(connection.introspection.table_names()))
        check("单位计数", lambda: OrgUnit.objects.count())
        check("定级对象计数", lambda: GradedSystem.objects.count())
        check("条款计数", lambda: Item.objects.count())
        check("分级条款计数", lambda: {lv: Item.objects.filter(levels=str(lv)).count()
                                 for lv in (1, 2, 3, 4)})
        check("版本状态字段", lambda: list(StdVersion.objects.values_list("std_no", "status")[:3]))
        check("备案材料表", lambda: FilingMaterial.objects.count())
        check("许可证计数", lambda: SystemLicense.objects.count())
        check("分组聚合", lambda: list(OrgUnit.objects.values("status").annotate(n=Count("id"))[:3]))
        check("Q 组合过滤", lambda: Item.objects.filter(Q(code__startswith="L3") | Q(code__startswith="L2")).count())
        check("__in 查询", lambda: Item.objects.filter(pk__in=[1, 2, 3]).count())
        check("模糊检索", lambda: Item.objects.filter(title__icontains="安全").count())
        check("事务回滚", self._tx_rollback)
        check("唯一约束", lambda: "introspection" if connection.introspection.get_constraints(
            connection.cursor(), SystemLicense._meta.db_table
        ) else "none")

        failed = [r for r in results if not r["ok"]]
        if opts["as_json"]:
            self.stdout.write(json.dumps(results, ensure_ascii=False, indent=2))
        else:
            for r in results:
                self.stdout.write(f"{'[OK]' if r['ok'] else '[FAIL]'} {r['name']}: {r['value']}")
            self.stdout.write(f"\n{len(results) - len(failed)}/{len(results)} 项通过 · 后端 {connection.vendor}")
        if failed:
            raise SystemExit(1)

    @staticmethod
    def _tx_rollback():
        from django.db import transaction
        before = OrgUnit.objects.count()
        try:
            with transaction.atomic():
                OrgUnit.objects.create(name="dbcheck-probe-rollback")
                raise RuntimeError("rollback")
        except RuntimeError:
            pass
        assert OrgUnit.objects.count() == before, "事务回滚失败"
        return "rolled back"
