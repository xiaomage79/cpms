"""条款编号：按《信息安全技术 网络安全等级保护基本要求》输出章节号。

标准结构（每一级独立成章）：6 第一级 / 7 第二级 / 8 第三级 / 9 第四级；
章下「安全类」为 x.1～x.10，类下「控制点」为 x.y.z，控制点内的条款按 a) b) c) 排列。

库里现有编码是自造的 ``L{等级}-{类}-{控制点}-{序号}``（用于排序与幂等导入）。
标准章节号按「等级 → 章、类顺序 → 节、控制点顺序 → 条」实时推导，**不落库、不改数据**，
前端一律展示章节号，自造编码只在导出与排查时保留。
"""

CHAPTER_BASE = {1: 6, 2: 7, 3: 8, 4: 9}
DEFAULT_LEVEL = 3


def chapter_of(level):
    """等级 → 章号：一级 6 / 二级 7 / 三级 8 / 四级 9（缺省按三级）。"""
    try:
        return CHAPTER_BASE.get(int(level), CHAPTER_BASE[DEFAULT_LEVEL])
    except (TypeError, ValueError):
        return CHAPTER_BASE[DEFAULT_LEVEL]


def letter_seq(index):
    """0 → ``a)``，25 → ``z)``；超过 26 条时退化为 ``27)`` 之类，避免出现怪字母。"""
    if 0 <= index < 26:
        return f"{chr(ord('a') + index)})"
    return f"{index + 1})"


def number_classes(std, level):
    """给安全类挂 ``disp_no``（如 8.1），顺序取「排序号 + 类编码」。"""
    from ..models import Class as SecClass

    ch = chapter_of(level)
    classes = list(SecClass.objects.filter(std_version=std).order_by("sort", "code"))
    for i, c in enumerate(classes, start=1):
        c.disp_no = f"{ch}.{i}"
    return classes


def build(std, level):
    """一次性算出一套标准编号，返回 ``(classes, controls_by_class, item_map)``。

    - 安全类 ``disp_no``：``8.1``
    - 控制点 ``disp_no``：``8.1.1``
    - 测评项 ``disp_no`` / ``letter_no``：``8.1.1 a)`` / ``a)``
    测评项只取当前等级适用的行（``levels`` 含该等级），与条款库计数口径一致。
    """
    from ..models import Control, Item

    classes = number_classes(std, level)
    class_by_id = {c.pk: c for c in classes}
    order = {c.pk: i for i, c in enumerate(classes)}

    controls = list(Control.objects.filter(sec_class__in=classes))
    controls.sort(key=lambda c: (order.get(c.sec_class_id, 99), c.sort, c.code))
    seq = {}
    for c in controls:
        n = seq.get(c.sec_class_id, 0) + 1
        seq[c.sec_class_id] = n
        base = class_by_id[c.sec_class_id].disp_no
        c.disp_no = f"{base}.{n}"
        c.items_list = []

    by_ctrl = {c.pk: c for c in controls}
    item_map = {}
    rows = (
        Item.objects.filter(control__in=controls, levels__contains=str(level))
        .order_by("control_id", "code")
    )
    for it in rows:
        ctrl = by_ctrl.get(it.control_id)
        if ctrl is None:
            continue
        it.letter_no = letter_seq(len(ctrl.items_list))
        it.disp_no = f"{ctrl.disp_no} {it.letter_no}"
        ctrl.items_list.append(it)
        item_map[it.pk] = it

    controls_by_class = {}
    for c in controls:
        controls_by_class.setdefault(c.sec_class_id, []).append(c)
    return classes, controls_by_class, item_map


def control_no_map(controls_by_class):
    """``{控制点 id: 章节号}``，供只拿到 control_id 的页面（如填报页分组）使用。"""
    return {c.pk: c.disp_no for lst in controls_by_class.values() for c in lst}


def apply_to_row(row, item_map):
    """把条款号挂到填报行（``AssessItem``）上：``disp_no`` / ``letter_no``。"""
    it = item_map.get(row.item_id)
    if it is None:
        row.disp_no = ""
        row.letter_no = ""
    else:
        row.disp_no = getattr(it, "disp_no", "")
        row.letter_no = getattr(it, "letter_no", "")
    return row
