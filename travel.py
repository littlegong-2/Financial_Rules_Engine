import json
from datetime import datetime
from dataclasses import dataclass
from typing import List, Dict, Optional

# ==========================================
# 1. 基础数据结构与配置 (Config & Schema)
# ==========================================

@dataclass
class UserProfile:
    user_id: str
    name: str
    level: str  # e.g., 'staff', 'manager', 'director'

@dataclass
class Trip:
    """标准化行程对象"""
    invoice_id: str
    user_name: str
    transport_type: str  # 'train', 'flight'
    seat_class: str      # '二等座', '经济舱'
    origin_city: str
    dest_city: str
    start_time: datetime
    amount: float
    raw_json: dict       # 保留原始数据以备查

# 业务规则配置
POLICY_CONFIG = {
    "levels": {
        "staff": {
            "train": ["二等座", "硬卧"],
            "flight": ["经济舱"]
        },
        "manager": {
            "train": ["一等座", "二等座"],
            "flight": ["经济舱", "公务舱"]
        }
    },
    # 城市归一化字典 (解决 "北京西" vs "北京" 的问题)
    "city_mapping": {
        "北京西": "Beijing", "北京南": "Beijing", "北京": "Beijing",
        "怀化南": "Huaihua", "怀化": "Huaihua",
        "上海虹桥": "Shanghai", "上海浦东": "Shanghai"
    }
}

# 核心归一化字典
CITY_MASTER_MAP = {
    # 北京
    "北京西": "BJ", "北京南": "BJ", "北京北": "BJ", "北京东": "BJ", "北京丰台": "BJ", "北京朝阳": "BJ", "北京": "BJ",
    "首都机场": "BJ", "大兴机场": "BJ", "PEK": "BJ", "PKX": "BJ", "NAY": "BJ",
    # 上海
    "上海虹桥": "SH", "上海南": "SH", "上海西": "SH", "上海": "SH", "虹桥机场": "SH", "浦东机场": "SH", 
    "SHA": "SH", "PVG": "SH",
    # 成都
    "成都东": "CD", "成都南": "CD", "成都西": "CD", "成都北": "CD", "天府机场": "CD", "双流机场": "CD",
    "CTU": "CD", "TFU": "CD",
    # 其它重点出差城市
    "广州南": "GZ", "广州东": "GZ", "广州白云": "GZ", "CAN": "GZ",
    "深圳北": "SZ", "福田": "SZ", "宝安机场": "SZ", "SZX": "SZ",
    "杭州东": "HZ", "萧山机场": "HZ", "HGH": "HZ",
    "怀化南": "HH", "怀化": "HH", "芷江机场": "HH"
}

# ==========================================
# 2. 算子定义 (Operators)
# ==========================================

class ReimbursementPipeline:
    def __init__(self, user: UserProfile):
        self.user = user
        self.trips: List[Trip] = []
        self.errors: List[str] = []

    def op_parse_invoice(self, json_data: dict):
        """
        算子1：数据清洗与标准化
        将复杂的验真JSON转换为标准的Trip对象
        """
        try:
            # 优先使用 merge_result (验真修正后的数据)，如果为空则回退到 raw_data
            details = json_data.get('details', {})
            raw = details.get('raw_data', {})
            merge = json_data.get('merge_result', {}).get('changes', {})
            
            # 提取详情列表中的第一条 (假设单张票据)
            detail_list = raw.get('detailList', [{}])[0]
            
            # 1. 解析时间 (优先取 updated_fields 中的 new 值)
            time_str = merge.get('departure_time', {}).get('new')
            if not time_str:
                # 组合 raw_data 中的日期和时间
                date_part = detail_list.get('boardDate') # 20251002
                time_part = detail_list.get('startTime') # 07:05
                time_str = f"{date_part} {time_part}"
                fmt = "%Y%m%d %H:%M"
            else:
                fmt = "%Y-%m-%d %H:%M"
            
            start_time = datetime.strptime(time_str, fmt)

            # 2. 解析金额 (优先取 ticket_price)
            amount_str = merge.get('ticket_price', {}).get('new', raw.get('all_valorem_tax'))
            amount = float(amount_str) if amount_str else 0.0

            # 3. 构建对象
            trip = Trip(
                invoice_id=json_data.get('details', {}).get('invoice_number', 'unknown'),
                user_name=detail_list.get('name'),
                transport_type="train" if detail_list.get('trainNum') else "flight", # 简单推断
                seat_class=detail_list.get('xb'), # "二等座"
                origin_city=detail_list.get('startStation'),
                dest_city=detail_list.get('endStation'),
                start_time=start_time,
                amount=amount,
                raw_json=json_data
            )
            
            self.trips.append(trip)
            print(f"[解析成功] 行程: {trip.origin_city} -> {trip.dest_city} ({trip.start_time})")
            return trip

        except Exception as e:
            self.errors.append(f"JSON解析失败: {str(e)}")
            return None

    def op_validate_identity(self, trip: Trip):
        """
        算子2：身份校验
        检查发票抬头人是否与报销申请人一致
        """
        if trip.user_name != self.user.name:
            self.errors.append(f"[身份不符] 发票人员为 {trip.user_name}，当前报销人为 {self.user.name}")
            return False
        return True

    def op_check_standard(self, trip: Trip):
        """
        算子:标准校验
        检查席别是否符合职级
        """
        allowed_seats = POLICY_CONFIG['levels'].get(self.user.level, {}).get(trip.transport_type, [])
        
        if trip.seat_class not in allowed_seats:
            self.errors.append(f"[超标预警] {self.user.level} 职级不可乘坐 {trip.seat_class}，允许列表: {allowed_seats}")
            return False
        return True

    # def op_check_chain_closed_loop(self):
    #     """
    #     算子4：闭环检测 (核心逻辑)
    #     检查行程链条是否连续
    #     """
    #     if not self.trips:
    #         return
        
    #     # 1. 按时间排序
    #     sorted_trips = sorted(self.trips, key=lambda x: x.start_time)
        
    #     # 2. 遍历检查断点
    #     for i in range(len(sorted_trips) - 1):
    #         curr_trip = sorted_trips[i]
    #         next_trip = sorted_trips[i+1]
            
    #         # 地点归一化 (Mapping)
    #         curr_end_std = POLICY_CONFIG['city_mapping'].get(curr_trip.dest_city, curr_trip.dest_city)
    #         next_start_std = POLICY_CONFIG['city_mapping'].get(next_trip.origin_city, next_trip.origin_city)
            
    #         if curr_end_std != next_start_std:
    #             self.errors.append(
    #                 f"[行程断点] 上一程结束于 {curr_trip.dest_city} ({curr_end_std})，"
    #                 f"下一程开始于 {next_trip.origin_city} ({next_start_std})。如果不连续，请补充说明。"
    #             )

    def op_check_chain_closed_loop(self):
        """
        算子4：闭环检测 (优化版)
        1. 检查中间行程是否连续
        2. 检查最终目的地是否回到初始出发地
        """
        if not self.trips:
            return
        
        # 1. 按时间排序
        sorted_trips = sorted(self.trips, key=lambda x: x.start_time)
        
        # 2. 遍历检查中间断点 (A->B, B->C)
        for i in range(len(sorted_trips) - 1):
            curr_trip = sorted_trips[i]
            next_trip = sorted_trips[i+1]
            
            # 地点归一化
            curr_end_std = POLICY_CONFIG['city_mapping'].get(curr_trip.dest_city, curr_trip.dest_city)
            next_start_std = POLICY_CONFIG['city_mapping'].get(next_trip.origin_city, next_trip.origin_city)
            
            if curr_end_std != next_start_std:
                self.errors.append(
                    f"[行程断点] 中间行程不连续：上一程到达 {curr_trip.dest_city}，"
                    f"下一程却从 {next_trip.origin_city} 开始。请补充缺失行程。"
                )

        # 3. 核心新增：首尾闭环校验 (最终目的地 vs 初始出发地)
        first_origin_raw = sorted_trips[0].origin_city
        last_dest_raw = sorted_trips[-1].dest_city
        
        # 归一化对比
        first_origin_std = POLICY_CONFIG['city_mapping'].get(first_origin_raw, first_origin_raw)
        last_dest_std = POLICY_CONFIG['city_mapping'].get(last_dest_raw, last_dest_raw)

        if first_origin_std != last_dest_std:
            self.errors.append(
                f"[首尾不闭环] 您从 {first_origin_raw} 出发，但最终行程结束于 {last_dest_raw}。"
                f"若已返回请补充回程票据，否则请上传说明。"
            )

    def op_calculate_trip_days(self):
        """
        算子5：计算行程天数
        根据第一程出发时间和最后一程到达时间计算出差天数
        """
        if not self.trips:
            return 0
        
        # 按时间排序
        sorted_trips = sorted(self.trips, key=lambda x: x.start_time)
        
        # 第一程出发时间，最后一程到达时间（假设到达时间为出发时间加上平均运输时间）
        start_datetime = sorted_trips[0].start_time
        end_datetime = sorted_trips[-1].start_time
        
        # 计算天数差（向上取整，包括出发日期）
        trip_days = (end_datetime - start_datetime).days + 1
        
        return trip_days

    def op_check_peak_season(self, trip: Trip, peak_season_config: Dict[str, List[tuple]]) -> bool:
        """
        算子6：判断是否为旺季
        
        Args:
            trip: 行程信息
            peak_season_config: 旺季配置字典，格式为:
                {
                    "BJ": [(4, 5), (9, 10)],  # 北京 5月、10月为旺季
                    "SH": [(3, 31), (7, 31)],  # 上海 3月、7月为旺季
                    ...
                }
        
        Returns:
            True 为旺季，False 为非旺季
        """
        # 获取城市代码
        dest_city_code = CITY_MASTER_MAP.get(trip.dest_city, trip.dest_city)
        
        # 获取目的地的旺季配置
        peak_months = peak_season_config.get(dest_city_code, [])
        
        if not peak_months:
            return False
        
        trip_month = trip.start_time.month
        
        # 检查出差月份是否在旺季范围内
        for peak_start_month, peak_end_month in peak_months:
            if peak_start_month <= trip_month <= peak_end_month:
                return True
        
        return False

    def op_calculate_accommodation_subsidy(self, 
                                          trip_days: int, 
                                          city: str,
                                          level: str,
                                          is_peak_season: bool,
                                          accommodation_config: Dict) -> float:
        """
        算子7：计算住宿费补助
        
        Args:
            trip_days: 出差天数
            city: 出差城市代码 (e.g., "BJ", "SH")
            level: 人员级别 (e.g., "staff", "manager", "director")
            is_peak_season: 是否为旺季
            accommodation_config: 住宿费标准表格，格式为:
                {
                    "BJ": {
                        "staff": {"normal": 150, "peak": 180},
                        "manager": {"normal": 250, "peak": 300},
                        "director": {"normal": 400, "peak": 480}
                    },
                    "SH": { ... },
                    ...
                }
        
        Returns:
            住宿费补助（元）
        """
        # 获取城市的住宿费标准
        city_config = accommodation_config.get(city, {})
        
        # 获取职级对应的标准
        level_config = city_config.get(level, {})
        
        # 根据是否旺季选择相应的日标准
        season_type = "peak" if is_peak_season else "normal"
        daily_rate = level_config.get(season_type, 0)
        
        # 计算总补助 (去掉最后一天，因为最后一天不计住宿)
        subsidy_days = max(0, trip_days - 1)
        total_subsidy = subsidy_days * daily_rate
        
        return total_subsidy

# ==========================================
# 3. 模拟执行流程 (Main Execution)
# ==========================================

# 1. 模拟用户 (L3 员工，名字要和发票一致)
current_user = UserProfile(user_id="U001", name="张治坤", level="staff")
pipeline = ReimbursementPipeline(current_user)

# 2. 输入数据：包含你提供的JSON (Trip A) 和 模拟的下一程 (Trip B)
# 注意：为了演示闭环，我模拟了第二张票
json_input_from_user = { 
    # ... 你提供的完整 JSON ... 
    "details": { "raw_data": { "invoice_number": "TicketA", "detailList": [{ "xb": "二等座", "name": "张治坤", "trainNum": "G75", "boardDate": "20251002", "startTime": "07:05", "startStation": "北京西", "endStation": "怀化南", "all_valorem_tax": "930.5" }] } },
    "merge_result": { "changes": { "departure_time": { "new": "2025-10-02 07:05" } } }
}

# 模拟第二张票 (故意制造一个断点：怀化 -> 长沙，而不是从怀化出发)
# 假设用户实际去的是 长沙->北京，中间缺了 怀化->长沙
json_mock_next_trip = {
    "details": { "raw_data": { "invoice_number": "TicketB", "detailList": [{ "xb": "二等座", "name": "张治坤", "trainNum": "G88", "boardDate": "20251005", "startTime": "10:00", "startStation": "怀化南", "endStation": "长沙南", "all_valorem_tax": "500.0" }] } },
    "merge_result": { "changes": { "departure_time": { "new": "2025-10-05 10:00" } } }
}

print("--- 开始处理 ---")

# 步骤 1: 解析第一张票 (你提供的数据)
trip1 = pipeline.op_parse_invoice(json_input_from_user)
if trip1:
    pipeline.op_validate_identity(trip1)
    pipeline.op_check_standard(trip1)

# 步骤 2: 解析第二张票 (模拟数据)
trip2 = pipeline.op_parse_invoice(json_mock_next_trip)
if trip2:
    pipeline.op_validate_identity(trip2)
    pipeline.op_check_standard(trip2)

# 步骤 3: 闭环校验 (全量)
pipeline.op_check_chain_closed_loop()

print("\n--- 校验结果 ---")
if pipeline.errors:
    print("❌ 发现以下问题:")
    for err in pipeline.errors:
        print(err)
else:
    print("✅ 所有校验通过，形成完美闭环。")

# ==========================================
# 4. 后处理流程 (Post-processing)
# ==========================================
print("\n--- 后处理流程 ---")

# 算子5：计算行程天数
trip_days = pipeline.op_calculate_trip_days()
print(f"✓ 行程天数: {trip_days} 天")

# 算子6 & 7：旺季判断与住宿费补助计算
# 旺季配置示例 (实际应来自数据库或配置文件)
PEAK_SEASON_CONFIG = {
    "BJ": [(4, 5), (9, 10)],           # 北京 5月、10月为旺季
    "SH": [(3, 3), (7, 8)],            # 上海 3月、7-8月为旺季
    "CD": [(4, 5), (9, 10)],           # 成都 5月、10月为旺季
    "HH": [(5, 8)],                    # 怀化 5-8月为旺季（夏季旅游高峰）
    "GZ": [(10, 11)],                  # 广州 10-11月为旺季
}

# 住宿费标准表格 (实际应来自HR系统或配置文件)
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
    }
}

# 遍历所有行程，计算旺季补助
for trip in sorted(pipeline.trips, key=lambda x: x.start_time):
    dest_city_code = CITY_MASTER_MAP.get(trip.dest_city, trip.dest_city)
    is_peak = pipeline.op_check_peak_season(trip, PEAK_SEASON_CONFIG)
    subsidy = pipeline.op_calculate_accommodation_subsidy(
        trip_days=trip_days,
        city=dest_city_code,
        level=current_user.level,
        is_peak_season=is_peak,
        accommodation_config=ACCOMMODATION_STANDARD
    )
    
    season_str = "旺季" if is_peak else "淡季"
    print(f"✓ {trip.origin_city} -> {trip.dest_city} ({trip.start_time.strftime('%Y-%m-%d')}) "
          f"[{season_str}] 住宿补助: ¥{subsidy:.2f}")