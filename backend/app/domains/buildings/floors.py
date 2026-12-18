"""楼层号的归一化与排序。

现场楼层叫法很杂：J 层、Z 层、3A、夹层、设备层都可能出现。这里不限制
字符集，只做三件事：

1. 去首尾空白，字母统一大写（中文不受影响）
2. 纯数字楼层保留数值语义并校验 -20..200（地下层用负数），其余原样存
3. 提供统一的排序键：数字楼层按数值升序在前，其他按字符串升序在后

单独成模块是为了让 schemas 与 service 都能引用，避免循环导入。
"""

from __future__ import annotations

import re

MAX_FLOOR_NO_LENGTH = 16
NUMERIC_FLOOR_PATTERN = re.compile(r"^-?[0-9]+$")

MIN_NUMERIC_FLOOR = -20
MAX_NUMERIC_FLOOR = 200


def normalize_floor_no(value: str | int) -> str:
    """把楼层号归一成存储形态。

    纯数字走数值范围校验；任何其他写法（J、Z、3A、夹层、设备层）原样保留。
    """
    text = str(value).strip().upper()
    if not text:
        raise ValueError("floor number is required")
    if len(text) > MAX_FLOOR_NO_LENGTH:
        raise ValueError(
            f"floor number must be at most {MAX_FLOOR_NO_LENGTH} characters"
        )
    if NUMERIC_FLOOR_PATTERN.match(text):
        number = int(text)
        if number == 0 or number < MIN_NUMERIC_FLOOR or number > MAX_NUMERIC_FLOOR:
            raise ValueError(
                f"numeric floor must be within {MIN_NUMERIC_FLOOR}..{MAX_NUMERIC_FLOOR} and not 0"
            )
        return str(number)
    return text


def is_numeric_floor(floor_no: str) -> bool:
    return bool(NUMERIC_FLOOR_PATTERN.match(floor_no))


def floor_sort_key(floor_no: str) -> tuple[int, int, str]:
    """数字楼层在前按数值升序，其他楼层在后按字符串升序。"""
    if is_numeric_floor(floor_no):
        return (0, int(floor_no), "")
    return (1, 0, floor_no)


def floor_label(floor_no: str | int) -> str:
    """展示用标签：地下层写成 B1，其余原样。"""
    text = str(floor_no)
    if is_numeric_floor(text):
        number = int(text)
        return f"B{abs(number)}" if number < 0 else str(number)
    return text


def room_display_name(floor_no: str | int, room_no: str) -> str:
    return f"{floor_label(floor_no)}-{room_no}"
