"""专业版服务的可选接入。

基础版发行树不含 ``core/services_pro``，导入即失败——此处退化为空实现：
制度 / 流程 / 人员 / 审批单的实时证据推导一律返回空列表，页面按「无补充材料」
渲染，报告相应章节自然省略。专业版 / 开发版则正常转发到真实实现。

这样基础侧代码不需要写 ``if has(...)`` 分支，裁剪发行树时只删目录、不改调用方。
"""


class _NoPro:
    """空实现：任何属性访问都得到一个返回空列表的函数。"""

    def __getattr__(self, name):
        def _empty(*args, **kwargs):
            return []

        return _empty


try:  # 专业版 / 开发版
    from ..services_pro import policies, processes, runs, staff
except ImportError:  # 基础版发行树
    policies = processes = runs = staff = _NoPro()


__all__ = ["policies", "processes", "runs", "staff"]
