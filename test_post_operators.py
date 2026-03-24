"""
后处理类算子演示脚本
展示三个新增的后处理算子：
1. 计算行程天数
2. 判断是否为旺季
3. 计算住宿费补助
"""

from datetime import datetime
from travel import ReimbursementPipeline, UserProfile, CITY_MASTER_MAP

# ==========================================
# 配置信息
# ==========================================

# 旺季配置
PEAK_SEASON_CONFIG = {
    "BJ": [(4, 5), (9, 10)],           # 北京 5月、10月为旺季
    "SH": [(3, 3), (7, 8)],            # 上海 3月、7-8月为旺季
    "CD": [(4, 5), (9, 10)],           # 成都 5月、10月为旺季
    "HH": [(5, 8)],                    # 怀化 5-8月为旺季（夏季旅游高峰）
    "GZ": [(10, 11)],                  # 广州 10-11月为旺季
}

# 住宿费标准表格 (按城市、职级、淡旺季)
ACCOMMODATION_STANDARD = {
    "BJ": {
        "staff": {"normal": 150, "peak": 180},
        "manager": {"normal": 250, "peak": 300},
        "director": {"normal": 400, "peak": 480}
    },
    "SH": {
        "staff": {"normal": 180, "peak": 220},
        "manager": {"normal": 300, "peak": 360},
        "director": {"normal": 450, "peak": 540}
    },
    "CD": {
        "staff": {"normal": 120, "peak": 150},
        "manager": {"normal": 200, "peak": 250},
        "director": {"normal": 350, "peak": 420}
    },
    "HH": {
        "staff": {"normal": 100, "peak": 130},
        "manager": {"normal": 150, "peak": 200},
        "director": {"normal": 250, "peak": 320}
    },
    "GZ": {
        "staff": {"normal": 140, "peak": 180},
        "manager": {"normal": 220, "peak": 280},
        "director": {"normal": 380, "peak": 480}
    }
}

# ==========================================
# 测试用例 1: 北京出差 (淡季)
# ==========================================
print("=" * 60)
print("测试用例 1: 北京出差 (淡季) - 3天")
print("=" * 60)

user1 = UserProfile(user_id="U001", name="李明", level="staff")
pipeline1 = ReimbursementPipeline(user1)

# 添加单程行程（北京 2月份 = 淡季）
json_bj = {
    "details": {
        "raw_data": {
            "invoice_number": "BJ001",
            "detailList": [{
                "xb": "二等座",
                "name": "李明",
                "trainNum": "G101",
                "boardDate": "20250201",
                "startTime": "08:00",
                "startStation": "北京西",
                "endStation": "上海虹桥",
                "all_valorem_tax": "580.0"
            }]
        }
    },
    "merge_result": {"changes": {"departure_time": {"new": "2025-02-01 08:00"}}}
}

trip1_bj = pipeline1.op_parse_invoice(json_bj)

# 后处理
days = pipeline1.op_calculate_trip_days()
print(f"\n[出差天数] {days} 天")

# 计算住宿费
trip_bj = pipeline1.trips[0]
dest_code = CITY_MASTER_MAP.get(trip_bj.dest_city, trip_bj.dest_city)
is_peak_bj = pipeline1.op_check_peak_season(trip_bj, PEAK_SEASON_CONFIG)
subsidy_bj = pipeline1.op_calculate_accommodation_subsidy(
    trip_days=days,
    city=dest_code,
    level=user1.level,
    is_peak_season=is_peak_bj,
    accommodation_config=ACCOMMODATION_STANDARD
)

print(f"[出发地] {trip_bj.origin_city} -> [目的地] {trip_bj.dest_city}")
print(f"[出发时间] {trip_bj.start_time.strftime('%Y-%m-%d')}")
print(f"[季节判断] {'旺季' if is_peak_bj else '淡季'} (2月份属非高峰期)")
print(f"[住宿标准] staff 职级：淡季 ¥150/天")
print(f"[住宿补助] ({days} 天 - 1天) × ¥150 = ¥{subsidy_bj:.2f}")

# ==========================================
# 测试用例 2: 怀化出差 (旺季)
# ==========================================
print("\n" + "=" * 60)
print("测试用例 2: 怀化出差 (旺季) - 5天")
print("=" * 60)

user2 = UserProfile(user_id="U002", name="王芳", level="manager")
pipeline2 = ReimbursementPipeline(user2)

# 添加多程行程（北京->怀化->北京，7月份 = 旺季）
json_hh_1 = {
    "details": {
        "raw_data": {
            "invoice_number": "HH001",
            "detailList": [{
                "xb": "一等座",
                "name": "王芳",
                "trainNum": "G75",
                "boardDate": "20250715",
                "startTime": "07:30",
                "startStation": "北京西",
                "endStation": "怀化南",
                "all_valorem_tax": "950.0"
            }]
        }
    },
    "merge_result": {"changes": {"departure_time": {"new": "2025-07-15 07:30"}}}
}

json_hh_2 = {
    "details": {
        "raw_data": {
            "invoice_number": "HH002",
            "detailList": [{
                "xb": "一等座",
                "name": "王芳",
                "trainNum": "G88",
                "boardDate": "20250720",
                "startTime": "16:00",
                "startStation": "怀化南",
                "endStation": "北京西",
                "all_valorem_tax": "960.0"
            }]
        }
    },
    "merge_result": {"changes": {"departure_time": {"new": "2025-07-20 16:00"}}}
}

trip_hh_1 = pipeline2.op_parse_invoice(json_hh_1)
trip_hh_2 = pipeline2.op_parse_invoice(json_hh_2)

# 后处理
days_hh = pipeline2.op_calculate_trip_days()
print(f"\n[出差天数] {days_hh} 天 (7月15日-7月20日)")

# 计算到怀化的住宿费
trip_hh = pipeline2.trips[0]
dest_code_hh = CITY_MASTER_MAP.get(trip_hh.dest_city, trip_hh.dest_city)
is_peak_hh = pipeline2.op_check_peak_season(trip_hh, PEAK_SEASON_CONFIG)
subsidy_hh = pipeline2.op_calculate_accommodation_subsidy(
    trip_days=days_hh,
    city=dest_code_hh,
    level=user2.level,
    is_peak_season=is_peak_hh,
    accommodation_config=ACCOMMODATION_STANDARD
)

print(f"\n[出发地] {trip_hh.origin_city} -> [目的地] {trip_hh.dest_city}")
print(f"[出发时间] {trip_hh.start_time.strftime('%Y-%m-%d')}")
print(f"[季节判断] {'旺季' if is_peak_hh else '淡季'} (7月份属夏季旺季)")
print(f"[住宿标准] manager 职级：旺季 ¥200/天")
print(f"[住宿补助] ({days_hh} 天 - 1天) × ¥200 = ¥{subsidy_hh:.2f}")

# ==========================================
# 测试用例 3: 多城市出差 (混合季节)
# ==========================================
print("\n" + "=" * 60)
print("测试用例 3: 成都出差 (淡季) + 上海出差 (旺季) - 7天")
print("=" * 60)

user3 = UserProfile(user_id="U003", name="张晓强", level="director")
pipeline3 = ReimbursementPipeline(user3)

# 3月份上海之行（旺季）、4月份成都之行（旺季但成都4月不算旺季）
json_sh = {
    "details": {
        "raw_data": {
            "invoice_number": "SH001",
            "detailList": [{
                "xb": "公务舱",
                "name": "张晓强",
                "trainNum": "MU5211",
                "boardDate": "20250320",
                "startTime": "09:00",
                "startStation": "北京",
                "endStation": "上海浦东",
                "all_valorem_tax": "2800.0"
            }]
        }
    },
    "merge_result": {"changes": {"departure_time": {"new": "2025-03-20 09:00"}}}
}

json_cd = {
    "details": {
        "raw_data": {
            "invoice_number": "CD001",
            "detailList": [{
                "xb": "公务舱",
                "name": "张晓强",
                "trainNum": "CA8852",
                "boardDate": "20250324",
                "startTime": "13:30",
                "startStation": "上海虹桥",
                "endStation": "成都天府",
                "all_valorem_tax": "2300.0"
            }]
        }
    },
    "merge_result": {"changes": {"departure_time": {"new": "2025-03-24 13:30"}}}
}

json_bj_return = {
    "details": {
        "raw_data": {
            "invoice_number": "CD002",
            "detailList": [{
                "xb": "公务舱",
                "name": "张晓强",
                "trainNum": "CA8813",
                "boardDate": "20250326",
                "startTime": "15:00",
                "startStation": "成都天府",
                "endStation": "北京",
                "all_valorem_tax": "2350.0"
            }]
        }
    },
    "merge_result": {"changes": {"departure_time": {"new": "2025-03-26 15:00"}}}
}

trip3_sh = pipeline3.op_parse_invoice(json_sh)
trip3_cd = pipeline3.op_parse_invoice(json_cd)
trip3_bj = pipeline3.op_parse_invoice(json_bj_return)

# 后处理
days_multi = pipeline3.op_calculate_trip_days()
print(f"\n[总出差天数] {days_multi} 天 (3月20日-3月26日)")

print("\n[分段住宿补助计算]")
for trip_item in sorted(pipeline3.trips, key=lambda x: x.start_time):
    dest_code_item = CITY_MASTER_MAP.get(trip_item.dest_city, trip_item.dest_city)
    is_peak_item = pipeline3.op_check_peak_season(trip_item, PEAK_SEASON_CONFIG)
    subsidy_item = pipeline3.op_calculate_accommodation_subsidy(
        trip_days=days_multi,
        city=dest_code_item,
        level=user3.level,
        is_peak_season=is_peak_item,
        accommodation_config=ACCOMMODATION_STANDARD
    )
    
    season_str = "旺季" if is_peak_item else "淡季"
    rate_info = "¥450/天" if is_peak_item else "¥400/天"
    print(f"  {trip_item.origin_city} -> {trip_item.dest_city} ({trip_item.start_time.strftime('%Y-%m-%d')})")
    print(f"    [{season_str}] director 职级: {rate_info}")
    print(f"    补助: ({days_multi} - 1) × ({rate_info.split('/')[0]}) = ¥{subsidy_item:.2f}\n")

print("=" * 60)
print("演示完毕")
print("=" * 60)
