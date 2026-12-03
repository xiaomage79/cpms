"""角色管理：固定三角色的权限矩阵卡片（只读）。

不做角色自定义——等保要求填报与复核分离，角色一旦可自由增删，
「谁不能复核自己填的项」这条规则就会变成配置出来的漏洞（见说明书 9.4）。
本页只呈现每个角色能看到什么、能做什么、当前有多少账号。
"""
from django.db.models import Count
from django.shortcuts import render

from edition.menu import NAV

from ..models import User
from ..permissions import admin_required

# 三个角色的说明：可见范围、数据范围、关键约束
ROLE_META = {
    "admin": {
        "title": "管理员",
        "scope": "全部单位与全部任务",
        "duty": "用户、单位、条款库、权重、系统配置的维护；可代填、可复核，但复核他人填报项时才留痕为管理员复核",
        "limits": "唯一可以删除单位 / 定级对象、修改权重与阈值的角色",
    },
    "assessor": {
        "title": "测评员",
        "scope": "被指派的测评任务",
        "duty": "逐条填安全措施、挂证据、给符合性判定、提交复核；可维护单位与定级对象台账",
        "limits": "不能复核自己填报的项；不能关闭差距；不能改条款库权重与系统配置",
    },
    "reviewer": {
        "title": "复核员",
        "scope": "被指派的测评任务",
        "duty": "逐条通过 / 退回填报结果（退回必填意见）；确认差距关闭或标记不整改",
        "limits": "不能修改判定与措施文字，只能给复核意见；不能改条款库与系统配置",
    },
}


@admin_required
def role_list(request):
    counts = dict(
        User.objects.filter(is_active=True).values_list("role").annotate(n=Count("id"))
    )
    cards = []
    for code, label in User._meta.get_field("role").choices:
        menus = [item[1] for item in NAV if code in item[3]]
        meta = ROLE_META.get(code, {})
        cards.append({
            "code": code,
            "label": label,
            "title": meta.get("title", label),
            "scope": meta.get("scope", ""),
            "duty": meta.get("duty", ""),
            "limits": meta.get("limits", ""),
            "menus": menus,
            "user_count": counts.get(code, 0),
        })
    return render(request, "role_list.html", {
        "cards": cards,
        "total_users": sum(counts.values()),
        "locked": User.objects.filter(is_locked=True).count(),
    })
