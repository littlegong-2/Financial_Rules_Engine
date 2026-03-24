"""
枚举注册表：管理所有有序枚举定义（座位等级、职务级别等）。
枚举值的顺序即为等级顺序，索引越大等级越高。
"""
from typing import Dict, List, Optional


# ── 内置枚举定义 ──────────────────────────────────────────────
_BUILTIN_ENUMS: Dict[str, List[str]] = {
    # 普通火车
    "transport_class_train": [
        "hard_seat",        # 硬座（最低）
        "soft_seat",        # 软座
        "hard_sleeper",     # 硬卧
        "soft_sleeper",     # 软卧（最高）
    ],
    # 高铁/动车
    "transport_class_high_speed_train": [
        "second_class_seat",    # 二等座（最低）
        "first_class_seat",     # 一等座
        "business_seat",        # 商务座（最高）
    ],
    # 全列软席列车
    "transport_class_soft_train": [
        "second_class_soft_seat",   # 二等软座（最低）
        "first_class_soft_seat",    # 一等软座（最高）
    ],
    # 轮船
    "transport_class_ship": [
        "third_class_cabin",    # 三等舱（最低）
        "second_class_cabin",   # 二等舱
        "first_class_cabin",    # 一等舱（最高）
    ],
    # 飞机
    "transport_class_airplane": [
        "economy_class",    # 经济舱（最低）
        "business_class",   # 公务舱
        "first_class",      # 头等舱（最高）
    ],
    # 员工级别（用于条件比较）
    "employee_level": [
        "class_3",  # 三类（最低）
        "class_2",  # 二类
        "class_1",  # 一类（最高）
    ],
}


class EnumRegistry:
    """
    有序枚举注册表。
    支持：
    - 内置枚举（启动时自动加载）
    - 运行时动态注册自定义枚举
    - 等级比较（get_rank / compare）
    """

    def __init__(self):
        self._enums: Dict[str, Dict[str, int]] = {}
        # 加载内置枚举
        for name, values in _BUILTIN_ENUMS.items():
            self.register(name, values)

    def register(self, name: str, ordered_values: List[str]) -> None:
        """
        注册一个有序枚举。
        ordered_values 从低到高排列，索引即为等级（从 1 开始）。
        """
        self._enums[name] = {v: idx + 1 for idx, v in enumerate(ordered_values)}

    def get_rank(self, enum_name: str, value: str) -> Optional[int]:
        """
        获取枚举值的等级。
        找不到枚举定义或值时返回 None。
        """
        enum = self._enums.get(enum_name)
        if enum is None:
            return None
        return enum.get(value)

    def compare(self, enum_name: str, value_a: str, value_b: str) -> Optional[int]:
        """
        比较两个枚举值的等级。
        返回：
          正数  → value_a 等级更高
          0     → 等级相同
          负数  → value_a 等级更低
          None  → 无法比较（枚举未定义或值不存在）
        """
        rank_a = self.get_rank(enum_name, value_a)
        rank_b = self.get_rank(enum_name, value_b)
        if rank_a is None or rank_b is None:
            return None
        return rank_a - rank_b

    def has_enum(self, name: str) -> bool:
        return name in self._enums

    def list_values(self, name: str) -> Optional[List[str]]:
        """按等级从低到高返回枚举值列表"""
        enum = self._enums.get(name)
        if enum is None:
            return None
        return sorted(enum.keys(), key=lambda v: enum[v])


# 全局单例，供引擎直接使用
default_registry = EnumRegistry()
