"""V3.11：以定级对象取代应用系统。

顺序：先为 4 张台账表加 system_id 并回填，再删各表 app_id，最后删 biz_app 表。
制度 / 人员 / 流程 / 流程单原有的「适用应用」按同 app_id 的定级对象平移为「适用定级对象」；
找不到对应定级对象的历史行置空，即按全单位适用，不丢数据。
"""
import django.db.models.deletion
from django.db import migrations, models

SCOPE_HELP = {
    "policydoc": "仅在制度只约束某个具体定级对象时填写；为空表示全单位适用",
    "staffrecord": "仅当材料只针对某个具体定级对象的人员时填写；为空表示全单位适用",
    "processdef": "仅在流程只适用于某个具体定级对象时填写；为空表示全单位适用",
    "processinstance": "仅当本次审批只针对某个具体定级对象时填写；为空表示全单位适用",
}
RELATED = {
    "policydoc": "policies",
    "staffrecord": "staff_records",
    "processdef": "process_defs",
    "processinstance": "process_runs",
}


def copy_app_scope_to_system(apps, schema_editor):
    GradedSystem = apps.get_model("core", "GradedSystem")
    mapping = {}
    for s in GradedSystem.objects.exclude(app_id=None):
        if s.app_id and s.app_id not in mapping:
            mapping[s.app_id] = s.pk
    for model_name in ("PolicyDoc", "StaffRecord", "ProcessDef", "ProcessInstance"):
        M = apps.get_model("core", model_name)
        rows = list(M.objects.exclude(app_id=None).values_list("pk", "app_id"))
        for pk, app_id in rows:
            sid = mapping.get(app_id)
            if sid:
                M.objects.filter(pk=pk).update(system_id=sid)


class Migration(migrations.Migration):

    dependencies = [("core", "0010_v3_2_versions_filing")]

    operations = [
        migrations.AddField(
            model_name="policydoc",
            name="system",
            field=models.ForeignKey(
                blank=True, db_column="system_id",
                help_text=SCOPE_HELP["policydoc"], null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name=RELATED["policydoc"], to="core.gradedsystem",
                verbose_name="适用定级对象",
            ),
        ),
        migrations.AddField(
            model_name="staffrecord",
            name="system",
            field=models.ForeignKey(
                blank=True, db_column="system_id",
                help_text=SCOPE_HELP["staffrecord"], null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name=RELATED["staffrecord"], to="core.gradedsystem",
                verbose_name="适用定级对象",
            ),
        ),
        migrations.AddField(
            model_name="processdef",
            name="system",
            field=models.ForeignKey(
                blank=True, db_column="system_id",
                help_text=SCOPE_HELP["processdef"], null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name=RELATED["processdef"], to="core.gradedsystem",
                verbose_name="适用定级对象",
            ),
        ),
        migrations.AddField(
            model_name="processinstance",
            name="system",
            field=models.ForeignKey(
                blank=True, db_column="system_id",
                help_text=SCOPE_HELP["processinstance"], null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name=RELATED["processinstance"], to="core.gradedsystem",
                verbose_name="适用定级对象",
            ),
        ),
        migrations.RunPython(copy_app_scope_to_system, migrations.RunPython.noop),
        migrations.RemoveField(model_name="policydoc", name="app"),
        migrations.RemoveField(model_name="staffrecord", name="app"),
        migrations.RemoveField(model_name="processdef", name="app"),
        migrations.RemoveField(model_name="processinstance", name="app"),
        migrations.RemoveIndex(model_name="gradedsystem", name="idx_system_app"),
        migrations.RemoveField(model_name="gradedsystem", name="app"),
        migrations.DeleteModel(name="BizApp"),
    ]
