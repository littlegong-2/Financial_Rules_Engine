"""
住宿费标准查询模块
解析 domestic_accommodation_standards.yaml，提供按目的地/月份/员工级别查询住宿费上限的接口。

查询优先级（从高到低）：
  1. 旺季标准（若当前月份在旺季区间内）
  2. 普通标准

城市匹配策略（从精确到模糊）：
  1. 精确匹配 city 字段中的某个城市名
  2. 匹配 "全市" / "全省"
  3. 匹配 "其他地区"（兜底）
"""
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

try:
    import yaml
except ImportError as e:
    raise ImportError("请先安装 PyYAML：pip install pyyaml") from e


# ── 月份区间解析 ──────────────────────────────────────────────

def _parse_month_ranges(period_str: str) -> List[Tuple[int, int]]:
    """
    将 period 字符串解析为月份区间列表。
    支持格式：
      "7-9月"          → [(7, 9)]
      "11-2月"         → [(11, 12), (1, 2)]  跨年
      "7-9月, 11-3月"  → [(7, 9), (11, 12), (1, 3)]
      "4-5月上旬"      → [(4, 5)]  忽略"上旬"等修饰词
    """
    ranges = []
    # 提取所有 "数字-数字" 片段
    for m in re.finditer(r'(\d+)\s*[-–]\s*(\d+)\s*月', period_str):
        start, end = int(m.group(1)), int(m.group(2))
        if start <= end:
            ranges.append((start, end))
        else:
            # 跨年：如 11-2 → (11,12) + (1,2)
            ranges.append((start, 12))
            ranges.append((1, end))
    return ranges


def _month_in_ranges(month: int, ranges: List[Tuple[int, int]]) -> bool:
    return any(start <= month <= end for start, end in ranges)


# ── 城市名拆分 ────────────────────────────────────────────────

def _split_cities(city_str: str) -> List[str]:
    """将 city 字段中的多城市字符串拆分为列表"""
    return [c.strip() for c in re.split(r'[、，,]', city_str) if c.strip()]


# ── 城市 → 省份映射（用于 region 传入城市名时的自动转换）────────
# 覆盖 YAML 中以旺季特例形式出现、没有独立 region 条目的城市
_CITY_TO_PROVINCE: Dict[str, str] = {
    # 河南
    "洛阳": "河南",
    # 广西
    "桂林": "广西",
    "北海": "广西",
    # 内蒙古
    "海拉尔": "内蒙古",
    "满洲里": "内蒙古",
    "阿尔山": "内蒙古",
    "二连浩特": "内蒙古",
    "额济纳旗": "内蒙古",
    # 黑龙江
    "牡丹江": "黑龙江",
    "伊春": "黑龙江",
    "黑河": "黑龙江",
    "佳木斯": "黑龙江",
    # 吉林
    "延边": "吉林",
    "长白山": "吉林",
    # 河北
    "张家口": "河北",
    "秦皇岛": "河北",
    "承德": "河北",
    # 海南
    "三亚": "海南",
    "琼海": "海南",
    "万宁": "海南",
    # 山东
    "烟台": "山东",
    "威海": "山东",
    "日照": "山东",
}


# ── 主查询类 ──────────────────────────────────────────────────

class AccommodationStandardLoader:
    """
    住宿费标准查询器。

    用法：
        loader = AccommodationStandardLoader("path/to/domestic_accommodation_standards.yaml")
        fee = loader.get_standard(region="北京", city="全市", employee_level="class_2", month=8)
        # → 650
    """

    def __init__(self, yaml_path: Union[str, Path]):
        with open(yaml_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
        self._standards: List[dict] = data.get("accommodation_standards", [])

    def get_standard(
        self,
        region: str,
        city: str,
        employee_level: str,
        month: int,
    ) -> Optional[int]:
        """
        查询住宿费标准（元/人·天）。

        :param region:         省/直辖市/计划单列市名称，如 "北京"、"广东"、"深圳"
                               也支持传入城市名，如 "洛阳"，会自动映射到对应省份 "河南"
        :param city:           具体城市/区县名称，如 "全市"、"石家庄"、"其他地区"
        :param employee_level: 员工级别，"class_1" / "class_2" / "class_3"
        :param month:          出差月份（1-12）
        :return:               住宿费上限（元），找不到时返回 None
        """
        return self.get_standard_with_peak_info(region, city, employee_level, month)["standard"]

    def get_standard_with_peak_info(
        self,
        region: str,
        city: str,
        employee_level: str,
        month: int,
    ) -> dict:
        """
        查询住宿费标准，同时返回是否命中旺季及旺季详情。

        :return: {
            "standard": int | None,       # 住宿费上限（元）
            "is_peak_season": bool,        # 是否命中旺季
            "peak_period": str | None,     # 旺季区间描述，如 "7-8月"
            "normal_standard": int | None, # 普通标准（未命中旺季时与 standard 相同）
        }
        """
        # 若 region 在 YAML 中找不到，尝试城市→省份映射
        region_entries = [e for e in self._standards if e["region"] == region]
        if not region_entries:
            mapped = _CITY_TO_PROVINCE.get(region)
            if mapped:
                region, city = mapped, region

        candidates = self._find_candidates(region, city)
        if not candidates:
            return {"standard": None, "is_peak_season": False, "peak_period": None, "normal_standard": None}

        # 查询普通标准
        normal_standard = None
        for entry in candidates:
            val = entry["standard"].get(employee_level)
            if val is not None:
                normal_standard = val
                break

        # 优先取旺季标准
        for entry in candidates:
            peak = entry.get("peak_season") or []
            for ps in peak:
                area_cities = _split_cities(ps.get("area", ""))
                area_match = (
                    city in area_cities
                    or "全市" in area_cities
                    or any(c in city for c in area_cities)
                    or any(city in c for c in area_cities)
                )
                if not area_match:
                    continue
                ranges = _parse_month_ranges(ps.get("period", ""))
                if _month_in_ranges(month, ranges):
                    peak_standard = ps["price"].get(employee_level)
                    return {
                        "standard": peak_standard,
                        "is_peak_season": True,
                        "peak_period": ps.get("period", ""),
                        "normal_standard": normal_standard,
                    }

        return {
            "standard": normal_standard,
            "is_peak_season": False,
            "peak_period": None,
            "normal_standard": normal_standard,
        }

    def _find_candidates(self, region: str, city: str) -> List[dict]:
        """
        按优先级返回匹配的标准条目列表：
          1. region 匹配 且 city 精确命中某个城市名
          2. region 匹配 且 city 为 "全市" / "全省"
          3. region 匹配 且 city 为 "其他地区"（兜底）
        """
        region_entries = [e for e in self._standards if e["region"] == region]
        if not region_entries:
            return []

        # 精确匹配
        exact = []
        fallback_all = []
        fallback_other = []

        for entry in region_entries:
            cities = _split_cities(entry["city"])
            if city in cities or any(city in c for c in cities):
                exact.append(entry)
            elif any(c in ("全市", "全省") for c in cities):
                fallback_all.append(entry)
            elif "其他地区" in cities:
                fallback_other.append(entry)

        if exact:
            return exact
        if fallback_all:
            return fallback_all
        return fallback_other


# ── 全局单例（延迟初始化）────────────────────────────────────

_default_loader: Optional[AccommodationStandardLoader] = None
_DEFAULT_YAML = Path(__file__).parent.parent / "domestic_accommodation_standards.yaml"


def get_default_loader() -> AccommodationStandardLoader:
    global _default_loader
    if _default_loader is None:
        _default_loader = AccommodationStandardLoader(_DEFAULT_YAML)
    return _default_loader
