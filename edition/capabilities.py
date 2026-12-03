"""能力表：版本差异由能力开关驱动，未登记的能力一律视为关闭（V3.4）。

拆分口径（用户确认）：
- 基础版 = 单单位、全等级、手工证据的合规自查工具：
  测评任务 / 填报 / 复核 / 差距 / 简版报告 / 法规标准 / 条款浏览（1~4 级）；
- 专业版 = 在上述之上增加「管理中心八模块（自动匹配证据）」+ 完整版报告 +
  证据包 + 合规看板 + 备案管理 + 条款维护 + 品牌；
- 开发版 = 专业版 + 许可证签发 + 会话切版。

原则：条款等级不再作为付费点，标准内容是公共能力；分层卖的是
「证据自动化的程度」与「交付物的正式程度」。
"""
from . import current_edition

# capability -> 开放版本集合
CAPABILITIES = {
    # —— 三版本均开放：自查闭环 ——
    "assess_core": {"base", "pro", "dev"},        # 任务 / 填报 / 复核 / 复测对比（1~4 级）
    "evidence_manual": {"base", "pro", "dev"},    # 证据库手工上传与关联
    "gap_core": {"base", "pro", "dev"},           # 差距生成 / 待复核 / 关闭
    "report_simple": {"base", "pro", "dev"},      # 简版报告（页面 / Word / PDF）
    "doc_library": {"base", "pro", "dev"},        # 法规标准台账与原文
    "clause_read": {"base", "pro", "dev"},        # 条款库浏览（1~4 级）
    "license_import": {"base", "pro", "dev"},     # 机器码与授权导入
    # —— 专业版起：交付能力 ——
    "management_hub": {"pro", "dev"},             # 管理中心八模块（含证据自动匹配来源）
    "report_full": {"pro", "dev"},                # 完整版 GB/T 28448 报告
    "evidence_package": {"pro", "dev"},           # 证据 ZIP
    "compliance_dashboard": {"pro", "dev"},       # 合规看板
    "filing_manage": {"pro", "dev"},              # 备案材料清单与流转
    "clause_admin": {"pro", "dev"},               # 权重编辑 / 版本维护 / 条款导入
    "brand": {"pro", "dev"},                      # 品牌设置
    # —— 开发版专属 ——
    "license_admin": {"dev"},                     # 许可证台账与签发
    "edition_switch": {"dev"},                    # 会话级切版
}

# 基础版能力说明（版本信息页展示；与 CAPABILITIES 保持一致，勿手写夸大）
ALWAYS_ON = [
    "测评任务创建、逐项填报、复核与复测对比（一至四级）",
    "证据库手工上传与测评项关联",
    "差距项自动生成、待复核与关闭",
    "简版测评报告（页面 / Word / PDF）",
    "条款库浏览：一级 59 / 二级 137 / 三级 211 / 四级 230 项",
    "定级对象台账与测评到期提醒",
    "法律法规与行业标准台账及原文下载",
    "操作日志、用户与系统配置",
]

# 专业版相对基础版的能力（版本页展示用）
PRO_ONLY = [
    "管理中心八模块：制度 / 流程 / 培训 / 审计 / 应急 / 安全 / 人员 / 采购",
    "制度、流程、人员材料作为证据的自动匹配",
    "完整版测评报告（GB/T 28448 章节结构）",
    "一键导出证据包（ZIP）",
    "合规态势与趋势看板",
    "备案材料清单与到期预警台账",
    "条款权重编辑、版本维护与 Excel 导入",
    "品牌设置（机构名称与 LOGO）",
]

# 版本排序：高版本授权可覆盖低版本运行
EDITION_RANK = {"base": 1, "pro": 2, "dev": 3}


def has(cap, edition=None):
    if cap not in CAPABILITIES:
        return False
    return (edition or current_edition()) in CAPABILITIES[cap]


def matrix(edition=None):
    """返回 [(cap, 是否开放, 开放版本文本)] 供版本信息页展示。"""
    e = edition or current_edition()
    return [
        (cap, e in versions, " / ".join(sorted(versions)))
        for cap, versions in CAPABILITIES.items()
    ]


def snapshot(edition=None):
    """模板用：{cap: bool}，便于 {% if caps.report_full %}。"""
    e = edition or current_edition()
    return {cap: e in versions for cap, versions in CAPABILITIES.items()}
