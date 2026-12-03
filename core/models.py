"""
CPMS 数据模型（19 张业务表 + 扩展用户表）。

表名不加项目前缀，全部显式 db_table；定级对象表定名 graded_system（SYSTEM 为 MySQL 保留字）。
与外键列名对齐说明书 4.3：class_id / control_id / system_id 等用 db_column 指定。
"""
from decimal import Decimal

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models


# ---------------------------------------------------------------- 枚举常量
ROLE_CHOICES = [
    ("admin", "管理员"),
    ("assessor", "测评员"),
    ("reviewer", "复核员"),
]

IMPORTANCE_CHOICES = [
    ("key", "关键"),
    ("important", "重要"),
    ("normal", "一般"),
]

EXT_TYPE_CHOICES = [
    ("general", "通用"),
    ("cloud", "云计算"),
    ("mobile", "移动互联"),
    ("iot", "物联网"),
    ("ics", "工业控制"),
    ("bigdata", "大数据"),
]

RESULT_CHOICES = [
    ("conform", "符合"),
    ("partial", "部分符合"),
    ("nonconform", "不符合"),
    ("na", "不适用"),
]

REVIEW_STATE_CHOICES = [
    ("draft", "填报中"),
    ("submitted", "待复核"),
    ("passed", "已通过"),
    ("returned", "已退回"),
]

ASSESS_STATUS_CHOICES = [
    ("draft", "草稿"),
    ("filling", "填报中"),
    ("reviewing", "复核中"),
    ("done", "已完成"),
    ("archived", "已归档"),
]

ASSESS_TYPE_CHOICES = [
    ("initial", "首次测评"),
    ("annual", "年度测评"),
    ("retest", "复测"),
]

EVIDENCE_CATEGORY_CHOICES = [
    ("policy", "制度文件"),
    ("config", "配置截图"),
    ("log", "日志记录"),
    ("interview", "访谈记录"),
    ("report", "测试报告"),
    ("change", "变更记录"),
    ("other", "其他"),
]

GAP_RISK_CHOICES = [
    ("high", "高"),
    ("medium", "中"),
    ("low", "低"),
]

GAP_STATUS_CHOICES = [
    ("pending", "待整改"),
    ("doing", "整改中"),
    ("done", "已整改"),
    ("to_review", "待复核"),
    ("verified", "已复核"),
    ("waived", "不整改"),
]

CONCLUSION_CHOICES = [
    ("excellent", "优"),
    ("good", "良"),
    ("medium", "中"),
    ("poor", "差"),
]

SCOPE_TYPE_CHOICES = [
    ("class", "安全类"),
    ("control", "控制点"),
    ("total", "综合"),
]

METHOD_LABELS = {
    "interview": "访谈",
    "check": "检查",
    "test": "测试",
    "访": "访谈",
    "查": "检查",
    "测": "测试",
}


class TimeStampedModel(models.Model):
    """带创建 / 更新时间的抽象基类。"""

    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        abstract = True


# ---------------------------------------------------------------- 用户
class User(AbstractUser):
    """扩展 Django 用户：真实姓名、角色、所属单位、锁定标记。"""

    real_name = models.CharField("真实姓名", max_length=50, blank=True, default="")
    role = models.CharField("角色", max_length=20, choices=ROLE_CHOICES, default="assessor")
    unit = models.ForeignKey(
        "OrgUnit", verbose_name="所属单位", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="users", db_column="unit_id",
    )
    is_locked = models.BooleanField("是否锁定", default=False)

    class Meta:
        db_table = "auth_user"
        verbose_name = "用户"
        verbose_name_plural = "用户"

    def display_name(self):
        return self.real_name or self.username

    @property
    def is_admin(self):
        return self.role == "admin" or self.is_superuser

    @property
    def is_assessor(self):
        return self.role in ("admin", "assessor") or self.is_superuser

    @property
    def is_reviewer(self):
        return self.role in ("admin", "reviewer") or self.is_superuser


# ---------------------------------------------------------------- 单位与定级对象
class OrgUnit(TimeStampedModel):
    """被测单位，平铺台账，不设上下级。"""

    name = models.CharField("单位名称", max_length=200, unique=True)
    code = models.CharField("单位编码", max_length=50, unique=True)
    contact = models.CharField("联系人", max_length=100, blank=True, default="")
    phone = models.CharField("联系电话", max_length=30, blank=True, default="")
    status = models.SmallIntegerField("状态", default=1, help_text="1 启用 / 0 停用")
    description = models.TextField("备注", blank=True, default="")
    is_deleted = models.BooleanField("逻辑删除", default=False)

    class Meta:
        db_table = "org_unit"
        verbose_name = "单位"
        verbose_name_plural = "单位"
        indexes = [models.Index(fields=["status"], name="idx_org_unit_status")]

    def __str__(self):
        return self.name

    @property
    def status_label(self):
        return "启用" if self.status == 1 else "停用"


class BizApp(TimeStampedModel):
    """应用：单位下承载具体业务的软件应用，定级对象在单位之下再选应用。

    应用是比定级对象更细的一层——一个单位可有多个应用，一个应用对应一个定级对象；
    应用编码由管理员维护，定级对象与管理制度都按它对齐归属。
    """

    STATUS_CHOICES = [("running", "运行中"), ("building", "在建"), ("stopped", "已下线")]

    unit = models.ForeignKey(
        OrgUnit, verbose_name="所属单位", on_delete=models.PROTECT,
        related_name="apps", db_column="unit_id",
    )
    name = models.CharField("应用名称", max_length=200)
    code = models.CharField("应用编码", max_length=50, unique=True)
    owner = models.CharField("应用负责人", max_length=100, blank=True, default="")
    owner_phone = models.CharField("负责人电话", max_length=30, blank=True, default="")
    status = models.CharField("运行状态", max_length=20, choices=STATUS_CHOICES, default="running")
    description = models.TextField("应用简介", blank=True, default="")
    is_deleted = models.BooleanField("逻辑删除", default=False)

    class Meta:
        db_table = "biz_app"
        verbose_name = "应用"
        verbose_name_plural = "应用"
        ordering = ["unit__name", "name"]
        indexes = [
            models.Index(fields=["unit"], name="idx_biz_app_unit"),
            models.Index(fields=["status"], name="idx_biz_app_status"),
        ]

    def __str__(self):
        return f"{self.name}（{self.code}）"

    @property
    def status_label(self):
        return dict(self.STATUS_CHOICES).get(self.status, self.status)


class GradedSystem(TimeStampedModel):
    """定级对象（被测信息系统）。"""

    NET_TYPE_CHOICES = [("non_secret", "非涉密"), ("secret", "涉密（不纳入）")]
    STATUS_CHOICES = [("building", "在建"), ("running", "运行"), ("stopped", "停用")]

    unit = models.ForeignKey(
        OrgUnit, verbose_name="所属单位", on_delete=models.PROTECT,
        related_name="systems", db_column="unit_id",
    )
    app = models.ForeignKey(
        BizApp, verbose_name="所属应用", on_delete=models.PROTECT,
        related_name="systems", db_column="app_id",
        null=True, blank=True,
        help_text="应用挂在单位下；保存时校验二者一致，历史数据可为空",
    )
    name = models.CharField("系统名称", max_length=200)
    code = models.CharField("系统编码", max_length=50, unique=True)
    level = models.SmallIntegerField("安全保护等级", default=3)
    filing_no = models.CharField("备案证明编号", max_length=100, blank=True, default="")
    industry = models.CharField("行业类别", max_length=50, blank=True, default="")
    supervisor = models.CharField("主管部门", max_length=200, blank=True, default="")
    net_type = models.CharField("网络性质", max_length=20, choices=NET_TYPE_CHOICES, default="non_secret")
    extension_types = models.CharField(
        "扩展要求类型", max_length=100, blank=True, default="",
        help_text="逗号分隔：cloud,mobile,iot,ics,bigdata；空表示仅通用要求",
    )
    owner = models.CharField("系统负责人", max_length=100, blank=True, default="")
    owner_phone = models.CharField("负责人电话", max_length=30, blank=True, default="")
    graded_at = models.DateField("定级日期", null=True, blank=True)
    filed_at = models.DateField("备案日期", null=True, blank=True)
    assess_cycle = models.IntegerField("测评周期(月)", default=12)
    status = models.CharField("运行状态", max_length=20, choices=STATUS_CHOICES, default="running")
    description = models.TextField("系统边界与组成说明", blank=True, default="")
    is_deleted = models.BooleanField("逻辑删除", default=False)

    class Meta:
        db_table = "graded_system"
        verbose_name = "定级对象"
        verbose_name_plural = "定级对象"
        indexes = [
            models.Index(fields=["unit"], name="idx_system_unit"),
            models.Index(fields=["app"], name="idx_system_app"),
            models.Index(fields=["level"], name="idx_system_level"),
        ]

    def __str__(self):
        return self.name

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.app_id and self.unit_id and self.app.unit_id != self.unit_id:
            raise ValidationError({"app": "应用与定级对象的所属单位不一致"})

    @property
    def ext_list(self):
        return [x for x in (self.extension_types or "").split(",") if x]

    @staticmethod
    def _add_months(value, months):
        if value is None:
            return None
        month = value.month - 1 + months
        year = value.year + month // 12
        month = month % 12 + 1
        import calendar
        day = min(value.day, calendar.monthrange(year, month)[1])
        return value.replace(year=year, month=month, day=day)

    @property
    def next_assess_due(self):
        """下次测评到期日：最近一次测评结束日期 + 周期，否则备案日期 + 周期。"""
        from datetime import date
        last = self.assessments.exclude(end_date=None).order_by("-end_date").first()
        base = last.end_date if last else self.filed_at
        if base is None:
            return None
        if isinstance(base, date) is False:
            base = getattr(base, "date", lambda: None)()
        return self._add_months(base, self.assess_cycle or 12)

    @property
    def due_state(self):
        """expired / soon / normal / unknown，按到期日与今天比较。"""
        from datetime import date
        due = self.next_assess_due
        if due is None:
            return "unknown"
        today = date.today()
        if due < today:
            return "expired"
        if (due - today).days <= 30:
            return "soon"
        return "normal"

    @property
    def due_label(self):
        return {"expired": "已超期", "soon": "即将到期", "normal": "正常", "unknown": "未定"} \
            .get(self.due_state, "未定")

    @property
    def level_label(self):
        return f"第{['', '一', '二', '三', '四', '五'][self.level]}级"


class FilingMaterial(TimeStampedModel):
    """定级对象备案材料清单（V3.2）：按对象逐项登记、上传与状态跟踪。"""

    TYPE_CHOICES = [
        ("report", "定级报告"),
        ("table", "备案表"),
        ("expert", "专家评审意见"),
        ("cert", "备案证明"),
        ("other", "其他材料"),
    ]
    STATUS_CHOICES = [
        ("pending", "待提交"),
        ("submitted", "已提交"),
        ("accepted", "已受理"),
        ("returned", "退回补正"),
    ]

    system = models.ForeignKey(
        GradedSystem, verbose_name="定级对象", on_delete=models.CASCADE,
        related_name="filing_materials", db_column="system_id",
    )
    name = models.CharField("材料名称", max_length=200)
    material_type = models.CharField("材料类型", max_length=20, choices=TYPE_CHOICES, default="other")
    doc_no = models.CharField("文号 / 编号", max_length=100, blank=True, default="")
    due_date = models.DateField("提交期限", null=True, blank=True)
    status = models.CharField("状态", max_length=20, choices=STATUS_CHOICES, default="pending")
    remark = models.TextField("备注", blank=True, default="")
    document_path = models.CharField("附件路径", max_length=300, blank=True, default="")
    document_name = models.CharField("附件文件名", max_length=300, blank=True, default="")
    document_size = models.IntegerField("附件大小(字节)", default=0)
    document_uploaded_at = models.DateTimeField("附件上传时间", null=True, blank=True)

    class Meta:
        db_table = "filing_material"
        verbose_name = "备案材料"
        verbose_name_plural = "备案材料"
        ordering = ["system_id", "material_type", "id"]
        indexes = [
            models.Index(fields=["system"], name="idx_filing_system"),
            models.Index(fields=["status"], name="idx_filing_status"),
        ]

    def __str__(self):
        return f"{self.system.name} - {self.name}"

    @property
    def status_label(self):
        return dict(self.STATUS_CHOICES).get(self.status, self.status)

    @property
    def type_label(self):
        return dict(self.TYPE_CHOICES).get(self.material_type, self.material_type)

    @property
    def has_document(self):
        return bool(self.document_path)


# ---------------------------------------------------------------- 条款库
class StdVersion(TimeStampedModel):
    """标准版本（V3.2 起支持版本状态与承继关系）。"""

    STATUS_CHOICES = [
        ("draft", "草稿"),
        ("current", "现行"),
        ("archived", "历史归档"),
    ]

    std_no = models.CharField("标准号", max_length=50, unique=True)
    name = models.CharField("标准名称", max_length=200)
    publish_date = models.DateField("发布日期", null=True, blank=True)
    effect_date = models.DateField("实施日期", null=True, blank=True)
    is_current = models.BooleanField("是否当前版本", default=False)
    status = models.CharField("版本状态", max_length=20, choices=STATUS_CHOICES, default="current")
    supersedes = models.ForeignKey(
        "self", verbose_name="承继版本", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="superseded_by", db_column="supersedes_id",
        help_text="本版本替代的上一版本；新旧版本条款通过 Item.supersedes 对应",
    )
    description = models.TextField("说明", blank=True, default="")

    class Meta:
        db_table = "std_version"
        verbose_name = "标准版本"
        verbose_name_plural = "标准版本"

    def __str__(self):
        return f"{self.std_no} {self.name}"


class Class(models.Model):
    """安全类（10 类）。表名 class。"""

    PART_CHOICES = [("tech", "技术"), ("mgmt", "管理")]

    std_version = models.ForeignKey(
        StdVersion, verbose_name="标准版本", on_delete=models.CASCADE,
        related_name="classes", db_column="std_version_id",
    )
    code = models.CharField("类编码", max_length=10)
    name = models.CharField("类名称", max_length=100)
    part = models.CharField("所属部分", max_length=10, choices=PART_CHOICES, default="tech")
    sort = models.IntegerField("排序", default=0)
    description = models.TextField("说明", blank=True, default="")

    class Meta:
        db_table = "class"
        verbose_name = "安全类"
        verbose_name_plural = "安全类"
        unique_together = [("std_version", "code")]
        ordering = ["sort", "code"]

    def __str__(self):
        return f"{self.code} {self.name}"

    @property
    def part_label(self):
        return "技术" if self.part == "tech" else "管理"


class Control(models.Model):
    """控制点（71 个）。"""

    sec_class = models.ForeignKey(
        Class, verbose_name="安全类", on_delete=models.CASCADE,
        related_name="controls", db_column="class_id",
    )
    code = models.CharField("控制点编码", max_length=20)
    name = models.CharField("控制点名称", max_length=100)
    sort = models.IntegerField("排序", default=0)
    description = models.TextField("说明", blank=True, default="")

    class Meta:
        db_table = "control"
        verbose_name = "控制点"
        verbose_name_plural = "控制点"
        unique_together = [("sec_class", "code")]
        ordering = ["code"]

    def __str__(self):
        return f"{self.code} {self.name}"


class Item(TimeStampedModel):
    """测评项（条款）。量最大的基础表。"""

    std_version = models.ForeignKey(
        StdVersion, verbose_name="标准版本", on_delete=models.CASCADE,
        related_name="items", db_column="std_version_id",
    )
    sec_class = models.ForeignKey(
        Class, verbose_name="安全类", on_delete=models.CASCADE,
        related_name="items", db_column="class_id",
    )
    control = models.ForeignKey(
        Control, verbose_name="控制点", on_delete=models.CASCADE,
        related_name="items", db_column="control_id",
    )
    code = models.CharField("测评项编号", max_length=40, unique=True)
    clause_no = models.CharField("原文条款号", max_length=40, blank=True, default="")
    title = models.CharField("测评项简称", max_length=200)
    requirement = models.TextField("要求要点")
    method = models.CharField("测评方式", max_length=30, default="check")
    importance = models.CharField("重要程度", max_length=10, choices=IMPORTANCE_CHOICES, default="normal")
    levels = models.CharField("适用等级", max_length=20, default="3")
    ext_type = models.CharField("扩展类型", max_length=20, choices=EXT_TYPE_CHOICES, default="general")
    sort = models.IntegerField("排序", default=0)
    is_active = models.BooleanField("是否启用", default=True)
    supersedes = models.ForeignKey(
        "self", verbose_name="承继自条款", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="superseded_by", db_column="supersedes_id",
        help_text="新版本条款对应旧版本条款；同版本内一般为空",
    )

    class Meta:
        db_table = "item"
        verbose_name = "测评项"
        verbose_name_plural = "测评项"
        ordering = ["code"]
        indexes = [
            models.Index(fields=["sec_class", "control", "sort"], name="idx_item_scope"),
            models.Index(fields=["levels"], name="idx_item_levels"),
            models.Index(fields=["ext_type"], name="idx_item_ext"),
        ]

    def __str__(self):
        return f"{self.code} {self.title}"

    @property
    def importance_label(self):
        return {"key": "关键", "important": "重要", "normal": "一般"}.get(self.importance, self.importance)

    @property
    def method_label(self):
        parts = [p.strip() for p in (self.method or "").split(",") if p.strip()]
        return "+".join(METHOD_LABELS.get(p, p) for p in parts)

    @property
    def method_codes(self):
        """规范化为 interview/check/test 列表。"""
        parts = [p.strip() for p in (self.method or "").split(",") if p.strip()]
        mapping = {"访": "interview", "查": "check", "测": "test"}
        return [mapping.get(p, p) for p in parts]

    @property
    def ext_label(self):
        return dict(EXT_TYPE_CHOICES).get(self.ext_type, self.ext_type)


class ClassWeight(models.Model):
    """安全类权重，按 (标准版本, 等级) 分行。"""

    std_version = models.ForeignKey(
        StdVersion, verbose_name="标准版本", on_delete=models.CASCADE,
        related_name="weights", db_column="std_version_id",
    )
    level = models.SmallIntegerField("等级", default=3)
    sec_class = models.ForeignKey(
        Class, verbose_name="安全类", on_delete=models.CASCADE,
        related_name="weights", db_column="class_id",
    )
    weight = models.DecimalField("权重", max_digits=6, decimal_places=4, default=Decimal("0.0000"))
    updated_at = models.DateTimeField("修改时间", auto_now=True)

    class Meta:
        db_table = "class_weight"
        verbose_name = "安全类权重"
        verbose_name_plural = "安全类权重"
        unique_together = [("std_version", "level", "sec_class")]

    def __str__(self):
        return f"{self.sec_class.code} L{self.level} {self.weight}"


# ---------------------------------------------------------------- 测评任务
class Assessment(TimeStampedModel):
    """测评任务。"""

    code = models.CharField("任务编号", max_length=40, unique=True, default="")
    system = models.ForeignKey(
        GradedSystem, verbose_name="定级对象", on_delete=models.PROTECT,
        related_name="assessments", db_column="system_id",
    )
    std_version = models.ForeignKey(
        StdVersion, verbose_name="标准版本", on_delete=models.PROTECT,
        related_name="assessments", db_column="std_version_id",
    )
    level = models.SmallIntegerField("本次测评等级", default=3)
    level_override_reason = models.CharField("等级覆盖原因", max_length=200, blank=True, default="")
    extension_types = models.CharField("纳入的扩展要求", max_length=100, blank=True, default="")
    assess_type = models.CharField("测评类型", max_length=20, choices=ASSESS_TYPE_CHOICES, default="initial")
    agency = models.CharField("测评机构", max_length=200, blank=True, default="")
    start_date = models.DateField("开始日期", null=True, blank=True)
    end_date = models.DateField("结束日期", null=True, blank=True)
    status = models.CharField("状态", max_length=20, choices=ASSESS_STATUS_CHOICES, default="draft")
    total_items = models.IntegerField("测评项总数", default=0)
    score_rate = models.DecimalField("综合得分率", max_digits=6, decimal_places=4, null=True, blank=True)
    conclusion = models.CharField("结论", max_length=10, choices=CONCLUSION_CHOICES, blank=True, default="")
    created_by = models.ForeignKey(
        User, verbose_name="创建人", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="created_assessments", db_column="created_by",
    )

    class Meta:
        db_table = "assessment"
        verbose_name = "测评任务"
        verbose_name_plural = "测评任务"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["system"], name="idx_assess_system"),
            models.Index(fields=["status"], name="idx_assess_status"),
        ]

    def __str__(self):
        return f"{self.code} {self.system.name}"

    @property
    def status_label(self):
        return dict(ASSESS_STATUS_CHOICES).get(self.status, self.status)

    @property
    def conclusion_label(self):
        return dict(CONCLUSION_CHOICES).get(self.conclusion, "—")

    @property
    def score_percent(self):
        if self.score_rate is None:
            return None
        return round(float(self.score_rate) * 100, 2)


class AssessmentMember(models.Model):
    """任务成员授权：测评员 / 复核员。"""

    assessment = models.ForeignKey(
        Assessment, verbose_name="测评任务", on_delete=models.CASCADE,
        related_name="members", db_column="assessment_id",
    )
    user = models.ForeignKey(
        User, verbose_name="用户", on_delete=models.CASCADE,
        related_name="memberships", db_column="user_id",
    )
    role = models.CharField(
        "角色", max_length=20,
        choices=[("assessor", "测评员"), ("reviewer", "复核员")], default="assessor",
    )
    created_at = models.DateTimeField("授权时间", auto_now_add=True)

    class Meta:
        db_table = "assessment_member"
        verbose_name = "任务成员"
        verbose_name_plural = "任务成员"
        unique_together = [("assessment", "user")]

    def __str__(self):
        return f"{self.assessment_id}-{self.user_id}-{self.role}"


class AssessItem(TimeStampedModel):
    """测评项填报行。数据量最大、读写最频繁。"""

    assessment = models.ForeignKey(
        Assessment, verbose_name="测评任务", on_delete=models.CASCADE,
        related_name="rows", db_column="assessment_id",
    )
    item = models.ForeignKey(
        Item, verbose_name="测评项", on_delete=models.PROTECT,
        related_name="assess_rows", db_column="item_id",
    )
    sec_class = models.ForeignKey(
        Class, verbose_name="安全类", on_delete=models.PROTECT,
        related_name="assess_rows", db_column="class_id",
    )
    control = models.ForeignKey(
        Control, verbose_name="控制点", on_delete=models.PROTECT,
        related_name="assess_rows", db_column="control_id",
    )
    is_applicable = models.BooleanField("是否适用", default=True)
    na_reason = models.CharField("不适用理由", max_length=500, blank=True, default="")
    result = models.CharField("判定", max_length=20, choices=RESULT_CHOICES, blank=True, default="")
    score = models.DecimalField("得分", max_digits=4, decimal_places=2, null=True, blank=True)
    measure_text = models.TextField("安全措施文字", blank=True, default="")
    evidence_desc = models.TextField("证据说明", blank=True, default="")
    gap_desc = models.TextField("差距描述", blank=True, default="")
    rectify_suggestion = models.TextField("整改建议", blank=True, default="")
    review_state = models.CharField("复核状态", max_length=20, choices=REVIEW_STATE_CHOICES, default="draft")
    review_note = models.CharField("复核意见", max_length=500, blank=True, default="")
    filled_by = models.ForeignKey(
        User, verbose_name="填报人", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="filled_rows", db_column="filled_by",
    )
    filled_at = models.DateTimeField("填报时间", null=True, blank=True)
    reviewed_by = models.ForeignKey(
        User, verbose_name="复核人", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="reviewed_rows", db_column="reviewed_by",
    )
    reviewed_at = models.DateTimeField("复核时间", null=True, blank=True)

    class Meta:
        db_table = "assess_item"
        verbose_name = "测评项填报"
        verbose_name_plural = "测评项填报"
        unique_together = [("assessment", "item")]
        indexes = [
            models.Index(fields=["assessment", "sec_class"], name="idx_ai_class"),
            models.Index(fields=["assessment", "review_state"], name="idx_ai_review"),
            models.Index(fields=["assessment", "result"], name="idx_ai_result"),
        ]

    def __str__(self):
        return f"{self.assessment_id}-{self.item.code}"

    @property
    def result_label(self):
        return dict(RESULT_CHOICES).get(self.result, "未判定") if self.result else "未判定"

    @property
    def result_css(self):
        return {
            "conform": "ok",
            "partial": "warn",
            "nonconform": "bad",
            "na": "na",
        }.get(self.result, "todo")

    @property
    def review_state_label(self):
        return dict(REVIEW_STATE_CHOICES).get(self.review_state, self.review_state)


# ---------------------------------------------------------------- 证据
class Evidence(TimeStampedModel):
    """证据材料主档，编号自动生成。"""

    SENSITIVITY_CHOICES = [("normal", "普通"), ("sensitive", "敏感")]
    STATUS_CHOICES = [("active", "有效"), ("void", "已作废")]

    evidence_no = models.CharField("证据编号", max_length=40, unique=True)
    assessment = models.ForeignKey(
        Assessment, verbose_name="测评任务", on_delete=models.CASCADE,
        related_name="evidences", db_column="assessment_id",
    )
    sec_class = models.ForeignKey(
        Class, verbose_name="主安全类", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="evidences", db_column="class_id",
    )
    name = models.CharField("证据名称", max_length=300)
    category = models.CharField("材料类别", max_length=30, choices=EVIDENCE_CATEGORY_CHOICES, default="policy")
    form_date = models.DateField("材料形成日期", null=True, blank=True)
    owner_dept = models.CharField("持有部门", max_length=200, blank=True, default="")
    sensitivity = models.CharField("敏感度", max_length=20, choices=SENSITIVITY_CHOICES, default="normal")
    status = models.CharField("状态", max_length=20, choices=STATUS_CHOICES, default="active")
    void_reason = models.CharField("作废理由", max_length=300, blank=True, default="")
    remark = models.TextField("备注", blank=True, default="")
    created_by = models.ForeignKey(
        User, verbose_name="创建人", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="created_evidences", db_column="created_by",
    )

    class Meta:
        db_table = "evidence"
        verbose_name = "证据材料"
        verbose_name_plural = "证据材料"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["assessment", "sec_class"], name="idx_ev_assess_class"),
            models.Index(fields=["name"], name="idx_ev_name"),
            models.Index(fields=["status"], name="idx_ev_status"),
        ]

    def __str__(self):
        return f"{self.evidence_no} {self.name}"

    @property
    def category_label(self):
        return dict(EVIDENCE_CATEGORY_CHOICES).get(self.category, self.category)

    @property
    def status_label(self):
        return dict(self.STATUS_CHOICES).get(self.status, self.status)

    @property
    def file_count(self):
        return self.files.filter(is_deleted=False).count()

    @property
    def link_count(self):
        return self.links.count()


class EvidenceFile(models.Model):
    """证据附件，1 证据 : N 附件。"""

    evidence = models.ForeignKey(
        Evidence, verbose_name="证据", on_delete=models.CASCADE,
        related_name="files", db_column="evidence_id",
    )
    file_path = models.CharField("相对路径", max_length=500)
    original_name = models.CharField("原始文件名", max_length=300)
    file_size = models.BigIntegerField("字节数", default=0)
    mime = models.CharField("MIME", max_length=100, blank=True, default="")
    sha256 = models.CharField("文件哈希", max_length=64, blank=True, default="")
    is_primary = models.BooleanField("是否主件", default=False)
    is_deleted = models.BooleanField("逻辑删除", default=False)
    uploaded_by = models.ForeignKey(
        User, verbose_name="上传人", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="uploaded_files", db_column="uploaded_by",
    )
    uploaded_at = models.DateTimeField("上传时间", auto_now_add=True)

    class Meta:
        db_table = "evidence_file"
        verbose_name = "证据附件"
        verbose_name_plural = "证据附件"

    def __str__(self):
        return self.original_name

    @property
    def size_kb(self):
        return round(self.file_size / 1024, 1)


class EvidenceLink(models.Model):
    """证据与测评项填报行关联（M : N）。"""

    evidence = models.ForeignKey(
        Evidence, verbose_name="证据", on_delete=models.CASCADE,
        related_name="links", db_column="evidence_id",
    )
    assess_item = models.ForeignKey(
        AssessItem, verbose_name="测评项填报", on_delete=models.CASCADE,
        related_name="evidence_links", db_column="assess_item_id",
    )
    note = models.CharField("关联说明", max_length=300, blank=True, default="")
    created_by = models.ForeignKey(
        User, verbose_name="建立人", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="created_links", db_column="created_by",
    )
    created_at = models.DateTimeField("建立时间", auto_now_add=True)

    class Meta:
        db_table = "evidence_link"
        verbose_name = "证据关联"
        verbose_name_plural = "证据关联"
        unique_together = [("evidence", "assess_item")]
        indexes = [models.Index(fields=["assess_item"], name="idx_link_assess_item")]

    def __str__(self):
        return f"{self.evidence_id}->{self.assess_item_id}"

    def clean(self):
        """证据只能挂本测评任务下的测评项，禁止跨任务。"""
        super().clean()
        if not self.evidence_id or not self.assess_item_id:
            return
        evidence_task = Evidence.objects.filter(pk=self.evidence_id).values_list(
            "assessment_id", flat=True
        ).first()
        item_task = AssessItem.objects.filter(pk=self.assess_item_id).values_list(
            "assessment_id", flat=True
        ).first()
        if evidence_task and item_task and evidence_task != item_task:
            raise ValidationError(
                "证据与测评项必须属于同一测评任务，不允许跨任务关联"
            )

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)


# ---------------------------------------------------------------- 差距
class Gap(TimeStampedModel):
    """差距项（自动生成 + 手工补录）。"""

    SOURCE_CHOICES = [("auto", "自动生成"), ("manual", "手工补录")]

    gap_no = models.CharField("差距编号", max_length=40, unique=True)
    assessment = models.ForeignKey(
        Assessment, verbose_name="测评任务", on_delete=models.CASCADE,
        related_name="gaps", db_column="assessment_id",
    )
    assess_item = models.ForeignKey(
        AssessItem, verbose_name="测评项填报", on_delete=models.CASCADE,
        related_name="gaps", db_column="assess_item_id",
    )
    source = models.CharField("来源", max_length=20, choices=SOURCE_CHOICES, default="auto")
    risk_level = models.CharField("风险等级", max_length=10, choices=GAP_RISK_CHOICES, default="medium")
    description = models.TextField("差距描述", blank=True, default="")
    suggestion = models.TextField("整改建议", blank=True, default="")
    owner_unit = models.ForeignKey(
        OrgUnit, verbose_name="责任单位", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="gaps", db_column="owner_unit_id",
    )
    owner_name = models.CharField("责任人", max_length=100, blank=True, default="")
    plan_date = models.DateField("计划完成日期", null=True, blank=True)
    status = models.CharField("状态", max_length=20, choices=GAP_STATUS_CHOICES, default="pending")
    waive_reason = models.CharField("不整改理由", max_length=300, blank=True, default="")
    close_evidence = models.ForeignKey(
        Evidence, verbose_name="整改佐证", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="closed_gaps", db_column="close_evidence_id",
    )
    verified_by = models.ForeignKey(
        User, verbose_name="复核人", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="verified_gaps", db_column="verified_by",
    )
    verified_at = models.DateTimeField("复核时间", null=True, blank=True)
    closed_at = models.DateTimeField("关闭时间", null=True, blank=True)

    class Meta:
        db_table = "gap"
        verbose_name = "差距项"
        verbose_name_plural = "差距项"
        unique_together = [("assessment", "assess_item", "source")]
        ordering = ["gap_no"]

    def __str__(self):
        return self.gap_no

    @property
    def risk_label(self):
        return dict(GAP_RISK_CHOICES).get(self.risk_level, self.risk_level)

    @property
    def status_label(self):
        return dict(GAP_STATUS_CHOICES).get(self.status, self.status)

    @property
    def is_open(self):
        return self.status not in ("verified", "waived")

    def clean(self):
        """差距与整改佐证必须属于同一测评任务。"""
        super().clean()
        if not self.close_evidence_id or not self.assessment_id:
            return
        ev_task = Evidence.objects.filter(pk=self.close_evidence_id).values_list(
            "assessment_id", flat=True
        ).first()
        if ev_task and ev_task != self.assessment_id:
            raise ValidationError("整改佐证必须来自本测评任务的证据，不允许跨任务引用")

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)


class ScoreSnapshot(models.Model):
    """得分快照：当前态覆盖写，不堆版本。"""

    assessment = models.ForeignKey(
        Assessment, verbose_name="测评任务", on_delete=models.CASCADE,
        related_name="snapshots", db_column="assessment_id",
    )
    scope_type = models.CharField("口径", max_length=20, choices=SCOPE_TYPE_CHOICES)
    scope_id = models.BigIntegerField("口径 ID", default=0)
    applicable_count = models.IntegerField("适用数", default=0)
    conform_count = models.IntegerField("符合数", default=0)
    partial_count = models.IntegerField("部分符合数", default=0)
    nonconform_count = models.IntegerField("不符合数", default=0)
    na_count = models.IntegerField("不适用数", default=0)
    score_rate = models.DecimalField("得分率", max_digits=6, decimal_places=4, default=Decimal("0.0000"))
    computed_at = models.DateTimeField("计算时间", auto_now=True)

    class Meta:
        db_table = "score_snapshot"
        verbose_name = "得分快照"
        verbose_name_plural = "得分快照"
        unique_together = [("assessment", "scope_type", "scope_id")]

    def __str__(self):
        return f"{self.assessment_id}-{self.scope_type}-{self.scope_id}"

    @property
    def percent(self):
        return round(float(self.score_rate) * 100, 2)


class ItemLog(models.Model):
    """判定变更留痕，只记 4 个关键字段。"""

    assess_item = models.ForeignKey(
        AssessItem, verbose_name="测评项填报", on_delete=models.CASCADE,
        related_name="logs", db_column="assess_item_id",
    )
    field = models.CharField("变更字段", max_length=30)
    old_value = models.TextField("旧值", blank=True, default="")
    new_value = models.TextField("新值", blank=True, default="")
    operator = models.ForeignKey(
        User, verbose_name="操作人", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="item_logs", db_column="operator_id",
    )
    created_at = models.DateTimeField("时间", auto_now_add=True)

    class Meta:
        db_table = "item_log"
        verbose_name = "判定留痕"
        verbose_name_plural = "判定留痕"
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.assess_item_id}-{self.field}"


class NoSequence(models.Model):
    """编号序列，行锁取号，避免并发重号。"""

    scope_key = models.CharField("序列键", max_length=50, unique=True)
    current_value = models.IntegerField("当前值", default=0)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        db_table = "no_sequence"
        verbose_name = "编号序列"
        verbose_name_plural = "编号序列"

    def __str__(self):
        return f"{self.scope_key}={self.current_value}"


class OperationLog(models.Model):
    """操作日志。"""

    user = models.ForeignKey(
        User, verbose_name="操作人", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="operation_logs", db_column="user_id",
    )
    username = models.CharField("操作人快照", max_length=100, blank=True, default="")
    module = models.CharField("模块", max_length=50, blank=True, default="")
    action = models.CharField("动作", max_length=50, blank=True, default="")
    target = models.CharField("对象", max_length=200, blank=True, default="")
    detail = models.TextField("详情", blank=True, default="")
    ip = models.CharField("来源 IP", max_length=50, blank=True, default="")
    result = models.CharField("结果", max_length=20, default="成功")
    created_at = models.DateTimeField("时间", auto_now_add=True)

    class Meta:
        db_table = "operation_log"
        verbose_name = "操作日志"
        verbose_name_plural = "操作日志"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["created_at"], name="idx_log_created"),
            models.Index(fields=["user", "created_at"], name="idx_log_user"),
            models.Index(fields=["module", "created_at"], name="idx_log_module"),
        ]

    def __str__(self):
        return f"{self.username} {self.module} {self.action}"


class SystemConfig(models.Model):
    """系统配置，单行（pk=1）。"""

    system_name = models.CharField("系统展示名", max_length=100, default="网络安全等级保护管理系统")
    brand_name = models.CharField(
        "品牌名称", max_length=100, blank=True, default="",
        help_text="留空则使用系统展示名；品牌设置页与 system_name 同步写入",
    )
    brand_logo = models.CharField(
        "品牌 logo 文件名", max_length=120, blank=True, default="",
        help_text="落盘 media/branding/ 下，空表示用名称首字方块",
    )
    agency_name = models.CharField("测评机构名称", max_length=200, blank=True, default="")
    evidence_prefix = models.CharField("证据编号前缀", max_length=10, default="EV")
    evidence_digits = models.IntegerField("证据流水位数", default=4)
    gap_prefix = models.CharField("差距编号前缀", max_length=10, default="GAP")
    conform_threshold = models.DecimalField("符合下界", max_digits=4, decimal_places=2, default=Decimal("0.90"))
    basic_threshold = models.DecimalField("基本符合下界", max_digits=4, decimal_places=2, default=Decimal("0.60"))
    conclusion_excellent = models.DecimalField("优下界", max_digits=4, decimal_places=2, default=Decimal("0.90"))
    conclusion_good = models.DecimalField("良下界", max_digits=4, decimal_places=2, default=Decimal("0.80"))
    conclusion_medium = models.DecimalField("中下界", max_digits=4, decimal_places=2, default=Decimal("0.70"))
    veto_on_key_item = models.BooleanField("关键项一票否决", default=True)
    upload_max_size = models.IntegerField("单文件上限(MB)", default=20)
    upload_ext_whitelist = models.CharField(
        "扩展名白名单", max_length=500,
        default="pdf,doc,docx,xls,xlsx,ppt,pptx,txt,csv,png,jpg,jpeg,gif,zip,rar,7z",
    )
    watermark_text = models.CharField("报告水印", max_length=100, blank=True, default="")
    updated_by = models.ForeignKey(
        User, verbose_name="修改人", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="config_updates", db_column="updated_by",
    )
    updated_at = models.DateTimeField("修改时间", auto_now=True)

    class Meta:
        db_table = "system_config"
        verbose_name = "系统配置"
        verbose_name_plural = "系统配置"

    def __str__(self):
        return self.system_name

    @classmethod
    def get_solo(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def ext_list(self):
        return [x.strip().lower() for x in (self.upload_ext_whitelist or "").split(",") if x.strip()]


# ---------------------------------------------------------------- 信息中心
LAW_TYPE_CHOICES = [
    ("law", "法律"),
    ("admin_reg", "行政法规"),
    ("dept_rule", "部门规章"),
    ("norm_doc", "规范性文件"),
    ("local_reg", "地方性法规"),
]

LAW_STATUS_CHOICES = [
    ("effective", "现行有效"),
    ("pending", "即将施行"),
    ("amended", "已修订"),
    ("repealed", "已废止"),
]

STANDARD_STATUS_CHOICES = [
    ("current", "现行"),
    ("upcoming", "即将实施"),
    ("abolished", "已废止"),
]

STANDARD_TOPIC_CHOICES = [
    ("grading", "定级"),
    ("baseline", "基本要求"),
    ("evaluation", "测评评价"),
    ("design", "安全设计"),
    ("crypto", "密码应用"),
    ("risk", "风险评估"),
    ("management", "安全管理"),
    ("data", "数据安全"),
    ("other", "其他"),
]


class LawRegulation(TimeStampedModel):
    """法律法规：按文号与效力维护，与"行业标准"分开。"""

    name = models.CharField("法规名称", max_length=200)
    doc_no = models.CharField("文号", max_length=100, blank=True, default="")
    law_type = models.CharField("类型", max_length=20, choices=LAW_TYPE_CHOICES, default="law")
    issuer = models.CharField("发布机关", max_length=200, blank=True, default="")
    publish_date = models.DateField("发布日期", null=True, blank=True)
    effective_date = models.DateField("施行日期", null=True, blank=True)
    status = models.CharField("效力状态", max_length=20, choices=LAW_STATUS_CHOICES, default="effective")
    summary = models.TextField("要点摘要", blank=True, default="")
    relation = models.TextField("与等级保护的关系", blank=True, default="")
    source_url = models.CharField("官方来源链接", max_length=300, blank=True, default="")
    need_verify = models.BooleanField("需人工核对", default=True)

    document_path = models.CharField("原文路径", max_length=300, blank=True, default="")
    document_name = models.CharField("原文文件名", max_length=300, blank=True, default="")
    document_size = models.IntegerField("原文大小(字节)", default=0)
    document_uploaded_at = models.DateTimeField("原文上传时间", null=True, blank=True)

    is_deleted = models.BooleanField("逻辑删除", default=False)

    class Meta:
        db_table = "law_regulation"
        verbose_name = "法律法规"
        verbose_name_plural = "法律法规"
        ordering = ["-publish_date", "name"]
        indexes = [
            models.Index(fields=["law_type"], name="idx_law_type"),
            models.Index(fields=["status"], name="idx_law_status"),
        ]

    def __str__(self):
        return self.name

    @property
    def type_label(self):
        return dict(LAW_TYPE_CHOICES).get(self.law_type, self.law_type)

    @property
    def status_label(self):
        return dict(LAW_STATUS_CHOICES).get(self.status, self.status)

    @property
    def has_document(self):
        return bool(self.document_path)


class IndustryStandard(TimeStampedModel):
    """行业标准：按标准编号与主题维护。"""

    code = models.CharField("标准编号", max_length=60, unique=True)
    name = models.CharField("标准名称", max_length=200)
    topic = models.CharField("主题分类", max_length=20, choices=STANDARD_TOPIC_CHOICES, default="baseline")
    issuer = models.CharField("发布机构", max_length=200, blank=True, default="")
    publish_date = models.DateField("发布日期", null=True, blank=True)
    effective_date = models.DateField("实施日期", null=True, blank=True)
    status = models.CharField("状态", max_length=20, choices=STANDARD_STATUS_CHOICES, default="current")
    relation = models.TextField("与等级保护的关系", blank=True, default="")
    tags = models.CharField("标签", max_length=200, blank=True, default="")
    source_url = models.CharField("官方来源链接", max_length=300, blank=True, default="")
    need_verify = models.BooleanField("需人工核对", default=True)

    document_path = models.CharField("原文路径", max_length=300, blank=True, default="")
    document_name = models.CharField("原文文件名", max_length=300, blank=True, default="")
    document_size = models.IntegerField("原文大小(字节)", default=0)
    document_uploaded_at = models.DateTimeField("原文上传时间", null=True, blank=True)

    is_deleted = models.BooleanField("逻辑删除", default=False)

    class Meta:
        db_table = "industry_standard"
        verbose_name = "行业标准"
        verbose_name_plural = "行业标准"
        ordering = ["code"]
        indexes = [
            models.Index(fields=["topic"], name="idx_std_topic"),
            models.Index(fields=["status"], name="idx_std_status"),
        ]

    def __str__(self):
        return f"{self.code} {self.name}"

    @property
    def topic_label(self):
        return dict(STANDARD_TOPIC_CHOICES).get(self.topic, self.topic)

    @property
    def status_label(self):
        return dict(STANDARD_STATUS_CHOICES).get(self.status, self.status)

    @property
    def has_document(self):
        return bool(self.document_path)


# ---------------------------------------------------------------- 管理制度
POLICY_STATUS_CHOICES = [
    ("draft", "未编制"),
    ("compiling", "编写中"),
    ("published", "已发布"),
    ("obsolete", "已废止"),
]


class PolicyDoc(TimeStampedModel):
    """管理制度台账：一主题一份制度，一本制度可覆盖多条测评项。"""

    code = models.CharField("制度编号", max_length=20, unique=True)
    name = models.CharField("制度名称", max_length=200)
    theme = models.CharField("制度主题", max_length=30, default="")
    status = models.CharField(
        "编制状态", max_length=20, choices=POLICY_STATUS_CHOICES, default="draft"
    )
    version = models.CharField("版本号", max_length=30, blank=True, default="")
    owner_dept = models.CharField("责任部门", max_length=200, blank=True, default="")
    owner_name = models.CharField("责任人", max_length=100, blank=True, default="")
    publish_date = models.DateField("发布日期", null=True, blank=True)
    revise_date = models.DateField("最近修订日期", null=True, blank=True)
    remark = models.TextField("备注", blank=True, default="")

    unit = models.ForeignKey(
        OrgUnit, verbose_name="所属单位", on_delete=models.PROTECT,
        related_name="policies", db_column="unit_id",
        null=True, blank=True,
        help_text="单位级必填；历史台账未归属时为空",
    )
    app = models.ForeignKey(
        BizApp, verbose_name="适用应用", on_delete=models.PROTECT,
        related_name="policies", db_column="app_id",
        null=True, blank=True,
        help_text="仅在制度只约束某个具体应用时填写",
    )

    # 编写完成的制度正文（与参考模板分开存放）
    document_path = models.CharField("正文路径", max_length=300, blank=True, default="")
    document_name = models.CharField("正文文件名", max_length=300, blank=True, default="")
    document_size = models.IntegerField("正文大小(字节)", default=0)
    document_uploaded_at = models.DateTimeField("正文上传时间", null=True, blank=True)

    class Meta:
        db_table = "policy_doc"
        verbose_name = "管理制度"
        verbose_name_plural = "管理制度"
        ordering = ["code"]
        indexes = [
            models.Index(fields=["status"], name="idx_policy_status"),
            models.Index(fields=["theme"], name="idx_policy_theme"),
            models.Index(fields=["unit"], name="idx_policy_unit"),
        ]

    def __str__(self):
        return f"{self.code} {self.name}"

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.app_id and self.unit_id and self.app.unit_id != self.unit_id:
            raise ValidationError({"app": "适用应用不属于该单位"})

    @property
    def has_document(self):
        return bool(self.document_path)

    @property
    def status_label(self):
        return dict(POLICY_STATUS_CHOICES).get(self.status, self.status)

    @property
    def is_published(self):
        return self.status == "published"

    @property
    def item_count(self):
        return self.item_links.count()


class PolicyItem(models.Model):
    """制度与测评项（条款）的对应关系。"""

    policy = models.ForeignKey(
        PolicyDoc, verbose_name="制度", on_delete=models.CASCADE,
        related_name="item_links", db_column="policy_id",
    )
    item = models.ForeignKey(
        "Item", verbose_name="测评项", on_delete=models.CASCADE,
        related_name="policy_links", db_column="item_id",
    )
    note = models.CharField("对应说明", max_length=300, blank=True, default="")

    class Meta:
        db_table = "policy_item"
        verbose_name = "制度条款对应"
        verbose_name_plural = "制度条款对应"
        unique_together = [("policy", "item")]
        indexes = [models.Index(fields=["item"], name="idx_policy_item_item")]

    def __str__(self):
        return f"{self.policy_id}->{self.item_id}"


# ---------------------------------------------------------------- 人员中心（V2.8）
STAFF_RECORD_CHOICES = [
    ("background", "背景调查"),
    ("skill", "技能考核"),
    ("confidential", "保密协议"),
    ("responsibility", "岗位责任协议"),
]


class StaffRecord(TimeStampedModel):
    """人员中心材料：背景调查 / 技能考核 / 保密协议，按单位 + 应用 + 人员维度登记。

    一条记录一份附件（重传即覆盖）；匹配口径与制度证据一致——
    有附件 + 单位与任务单位一致 + （应用为空或与任务应用一致），实时推导、不写证据库。
    """

    unit = models.ForeignKey(
        OrgUnit, verbose_name="所属单位", on_delete=models.PROTECT,
        related_name="staff_records", db_column="unit_id",
    )
    app = models.ForeignKey(
        BizApp, verbose_name="适用应用", on_delete=models.PROTECT,
        related_name="staff_records", db_column="app_id",
        null=True, blank=True,
        help_text="仅当材料只针对某个具体应用的人员时填写",
    )
    type = models.CharField("材料类型", max_length=20, choices=STAFF_RECORD_CHOICES)
    person_name = models.CharField("人员姓名", max_length=100)
    title = models.CharField("事项名称", max_length=200)
    record_date = models.DateField("记录日期", null=True, blank=True)
    remark = models.TextField("备注", blank=True, default="")

    document_path = models.CharField("附件路径", max_length=300, blank=True, default="")
    document_name = models.CharField("附件文件名", max_length=300, blank=True, default="")
    document_size = models.IntegerField("附件大小(字节)", default=0)
    document_uploaded_at = models.DateTimeField("附件上传时间", null=True, blank=True)

    class Meta:
        db_table = "staff_record"
        verbose_name = "人员中心材料"
        verbose_name_plural = "人员中心材料"
        ordering = ["-record_date", "-id"]
        indexes = [
            models.Index(fields=["type"], name="idx_staff_type"),
            models.Index(fields=["unit"], name="idx_staff_unit"),
            models.Index(fields=["person_name"], name="idx_staff_person"),
        ]

    def __str__(self):
        return f"{self.person_name} {self.type_label} {self.title}"

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.app_id and self.unit_id and self.app.unit_id != self.unit_id:
            raise ValidationError({"app": "适用应用不属于该单位"})

    @property
    def type_label(self):
        return dict(STAFF_RECORD_CHOICES).get(self.type, self.type)

    @property
    def has_document(self):
        return bool(self.document_path)


# ---------------------------------------------------------------- 流程中心（V2.1）
PROCESS_STATUS_CHOICES = [
    ("draft", "未建立"),
    ("compiling", "梳理中"),
    ("published", "已发布"),
    ("obsolete", "已废止"),
]


class ProcessDef(TimeStampedModel):
    """业务流程定义：一条流程覆盖多条「要求流程支撑」的测评项。

    制度说「要做什么、谁负责」，流程说「按什么顺序、在哪个节点谁批、留什么记录」，
    两者是配套关系（`policy` 指向主责制度）。节点定义存 JSON，页面直接渲染流程图。
    """

    code = models.CharField("流程编号", max_length=20, unique=True)
    name = models.CharField("流程名称", max_length=200)
    theme = models.CharField("流程主题", max_length=30, blank=True, default="")
    status = models.CharField(
        "建立状态", max_length=20, choices=PROCESS_STATUS_CHOICES, default="draft"
    )
    trigger = models.CharField("触发条件", max_length=300, blank=True, default="")
    version = models.CharField("版本号", max_length=30, blank=True, default="")
    owner_dept = models.CharField("主责部门", max_length=200, blank=True, default="")
    owner_name = models.CharField("流程责任人", max_length=100, blank=True, default="")
    publish_date = models.DateField("发布日期", null=True, blank=True)
    revise_date = models.DateField("最近修订日期", null=True, blank=True)
    remark = models.TextField("备注", blank=True, default="")

    unit = models.ForeignKey(
        OrgUnit, verbose_name="所属单位", on_delete=models.PROTECT,
        related_name="processes", db_column="unit_id",
        null=True, blank=True,
        help_text="单位级必填；历史台账未归属时为空",
    )
    app = models.ForeignKey(
        BizApp, verbose_name="适用应用", on_delete=models.PROTECT,
        related_name="processes", db_column="app_id",
        null=True, blank=True,
        help_text="仅在流程只适用于某个具体应用时填写",
    )
    policy = models.ForeignKey(
        PolicyDoc, verbose_name="配套制度", on_delete=models.SET_NULL,
        related_name="processes", db_column="policy_id",
        null=True, blank=True,
        help_text="流程所落地的制度；制度废止不连带删除流程",
    )

    # 节点定义：[{no, name, role, action, output, sla, gate}]
    # gate=True 表示该节点为审批关卡（必须留审批记录）
    steps = models.JSONField("节点定义", default=list, blank=True)
    forms = models.JSONField("记录表单", default=list, blank=True)

    class Meta:
        db_table = "process_def"
        verbose_name = "业务流程"
        verbose_name_plural = "业务流程"
        ordering = ["code"]
        indexes = [
            models.Index(fields=["status"], name="idx_process_status"),
            models.Index(fields=["theme"], name="idx_process_theme"),
            models.Index(fields=["unit"], name="idx_process_unit"),
        ]

    def __str__(self):
        return f"{self.code} {self.name}"

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.app_id and self.unit_id and self.app.unit_id != self.unit_id:
            raise ValidationError({"app": "适用应用不属于该单位"})

    @property
    def status_label(self):
        return dict(PROCESS_STATUS_CHOICES).get(self.status, self.status)

    @property
    def is_published(self):
        return self.status == "published"

    @property
    def step_count(self):
        return len(self.steps or [])

    @property
    def gate_count(self):
        return len([s for s in (self.steps or []) if s.get("gate")])

    @property
    def item_count(self):
        return self.item_links.count()


class ProcessItem(models.Model):
    """流程与测评项（条款）的对应关系。"""

    process = models.ForeignKey(
        ProcessDef, verbose_name="流程", on_delete=models.CASCADE,
        related_name="item_links", db_column="process_id",
    )
    item = models.ForeignKey(
        "Item", verbose_name="测评项", on_delete=models.CASCADE,
        related_name="process_links", db_column="item_id",
    )
    note = models.CharField("对应说明", max_length=300, blank=True, default="")

    class Meta:
        db_table = "process_item"
        verbose_name = "流程条款对应"
        verbose_name_plural = "流程条款对应"
        unique_together = [("process", "item")]
        indexes = [models.Index(fields=["item"], name="idx_process_item_item")]


# ---------------------------------------------------------------- 流程审批运行时（V2.9）
PROCESS_RUN_STATUS_CHOICES = [
    ("running", "进行中"),
    ("finished", "已办结"),
    ("returned", "已退回"),
    ("canceled", "已作废"),
]

PROCESS_STEP_STATUS_CHOICES = [
    ("pending", "待处理"),
    ("passed", "已通过"),
    ("returned", "已退回"),
]


class ProcessInstance(TimeStampedModel):
    """审批流程实例（流程单）：一次具体审批从发起 to 办结的全程记录。

    环节顺序取自流程定义（ProcessDef.steps JSON）；每环节的处理留痕
    （经手人 / 时间 / 意见 / 附件）在 ProcessStep 上，已办结的流程单
    按单位 + 应用口径实时推导为测评任务的补充证据（不写证据库）。
    """

    process = models.ForeignKey(
        ProcessDef, verbose_name="所属流程", on_delete=models.PROTECT,
        related_name="instances", db_column="process_id",
    )
    unit = models.ForeignKey(
        OrgUnit, verbose_name="所属单位", on_delete=models.PROTECT,
        related_name="process_runs", db_column="unit_id",
    )
    app = models.ForeignKey(
        BizApp, verbose_name="适用应用", on_delete=models.PROTECT,
        related_name="process_runs", db_column="app_id",
        null=True, blank=True,
        help_text="仅当本次审批只针对某个具体应用时填写",
    )
    title = models.CharField("流程单标题", max_length=200)
    person_name = models.CharField("涉及人员", max_length=100, blank=True, default="")
    status = models.CharField(
        "状态", max_length=20, choices=PROCESS_RUN_STATUS_CHOICES, default="running"
    )
    current_seq = models.CharField("当前环节序号", max_length=10, blank=True, default="")
    created_by = models.CharField("发起人", max_length=100, blank=True, default="")
    remark = models.TextField("备注", blank=True, default="")
    finished_at = models.DateTimeField("办结时间", null=True, blank=True)

    class Meta:
        db_table = "process_instance"
        verbose_name = "审批流程单"
        verbose_name_plural = "审批流程单"
        ordering = ["-id"]
        indexes = [
            models.Index(fields=["status"], name="idx_run_status"),
            models.Index(fields=["unit"], name="idx_run_unit"),
            models.Index(fields=["process"], name="idx_run_process"),
        ]

    def __str__(self):
        return f"{self.title}（{self.status_label}）"

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.app_id and self.unit_id and self.app.unit_id != self.unit_id:
            raise ValidationError({"app": "适用应用不属于该单位"})

    @property
    def status_label(self):
        return dict(PROCESS_RUN_STATUS_CHOICES).get(self.status, self.status)

    @property
    def current_step(self):
        return self.steps.filter(seq=self.current_seq).first() if self.current_seq else None


class ProcessStep(models.Model):
    """审批环节留痕：每个环节的通过/退回、经手人、意见与过程附件。

    环节附件可按默认映射自动归档到人员中心对应二级菜单（归档类目在
    处理时可改选），归档生成独立的 StaffRecord 记录。
    """

    instance = models.ForeignKey(
        ProcessInstance, verbose_name="流程单", on_delete=models.CASCADE,
        related_name="steps", db_column="instance_id",
    )
    seq = models.CharField("环节序号", max_length=10)
    name = models.CharField("环节名称", max_length=100)
    role = models.CharField("环节角色", max_length=200, blank=True, default="")
    status = models.CharField(
        "状态", max_length=20, choices=PROCESS_STEP_STATUS_CHOICES, default="pending"
    )
    handler = models.CharField("经手人", max_length=100, blank=True, default="")
    acted_at = models.DateTimeField("处理时间", null=True, blank=True)
    comment = models.TextField("处理意见", blank=True, default="")

    document_path = models.CharField("附件路径", max_length=300, blank=True, default="")
    document_name = models.CharField("附件文件名", max_length=300, blank=True, default="")
    document_size = models.IntegerField("附件大小(字节)", default=0)
    document_uploaded_at = models.DateTimeField("附件上传时间", null=True, blank=True)

    class Meta:
        db_table = "process_step"
        verbose_name = "审批环节留痕"
        verbose_name_plural = "审批环节留痕"
        ordering = ["seq"]
        unique_together = [("instance", "seq")]
        indexes = [models.Index(fields=["status"], name="idx_pstep_status")]

    def __str__(self):
        return f"{self.instance_id}-{self.seq} {self.name}"

    @property
    def status_label(self):
        return dict(PROCESS_STEP_STATUS_CHOICES).get(self.status, self.status)

    @property
    def has_document(self):
        return bool(self.document_path)

    def __str__(self):
        return f"{self.process_id}->{self.item_id}"


# ---------------------------------------------------------------- 许可证管理（V3.1）
LICENSE_EDITION_CHOICES = [
    ("base", "基础版"),
    ("professional", "专业版"),
]
LICENSE_SOURCE_CHOICES = [
    ("manual", "手工登记"),
    ("signed", "机器码签发"),
    ("imported", "授权导入"),
]


class SystemLicense(models.Model):
    """CPMS 自身软件许可台账（只校验不拦截，不做功能门禁）。

    机器码 = 安装 ID + MAC + 主机名 经 HMAC-SHA256 派生；授权码由签发端
    用同一密钥对载荷签名生成，部署端导入时校验签名、机器码与有效期。
    """
    license_key = models.CharField("授权码短码", max_length=32, unique=True)
    customer = models.CharField("授权客户", max_length=200, blank=True, default="")
    edition = models.CharField(
        "授权类型", max_length=20, choices=LICENSE_EDITION_CHOICES, default="base"
    )
    source = models.CharField(
        "来源", max_length=20, choices=LICENSE_SOURCE_CHOICES, default="manual"
    )
    issue_date = models.DateField("签发日期")
    validity_years = models.IntegerField("有效期(年)", default=3)
    expire_date = models.DateField("到期日期")
    max_users = models.IntegerField("用户数上限", default=0)
    max_systems = models.IntegerField("定级对象数上限", default=0)
    installation_id = models.CharField("安装 ID", max_length=100, blank=True, default="")
    machine_code = models.CharField("机器码", max_length=100, blank=True, default="")
    payload = models.TextField("授权载荷", blank=True, default="")
    remark = models.TextField("备注", blank=True, default="")
    verified_at = models.DateTimeField("最近校验时间", null=True, blank=True)
    created_at = models.DateTimeField("登记时间", auto_now_add=True)

    class Meta:
        db_table = "system_license"
        verbose_name = "软件许可"
        verbose_name_plural = "软件许可"
        ordering = ["-issue_date", "-pk"]
        indexes = [
            models.Index(fields=["license_key"], name="idx_license_key"),
            models.Index(fields=["expire_date"], name="idx_license_expire"),
        ]

    def __str__(self):
        return f"{self.license_key} {self.customer or self.get_edition_display()}"

    @property
    def is_expired(self):
        from datetime import date
        return self.expire_date < date.today()

    @property
    def source_label(self):
        return dict(LICENSE_SOURCE_CHOICES).get(self.source, self.source)
