import json
import re
from datetime import datetime
from dataclasses import dataclass
from typing import List, Dict, Any

# ==========================================
# 1. 基础配置 (Config)
# ==========================================

# 城市归一化核心库 (处理同城异名)
CITY_MASTER_MAP = {
    "北京西": "BJ", "北京南": "BJ", "北京北": "BJ", "北京东": "BJ", "北京丰台": "BJ", "北京朝阳": "BJ", "北京": "BJ",
    "首都机场": "BJ", "大兴机场": "BJ", "PEK": "BJ", "PKX": "BJ",
    "上海虹桥": "SH", "上海南": "SH", "上海西": "SH", "上海": "SH", "虹桥机场": "SH", "浦东机场": "SH", "SHA": "SH", "PVG": "SH",
    "广州南": "GZ", "广州东": "GZ", "广州": "GZ", "白云机场": "GZ", "CAN": "GZ",
    "怀化南": "HH", "怀化": "HH", "芷江机场": "HH",
    "长沙南": "CS", "长沙": "CS", "黄花机场": "CS"
}

# 职级差旅标准
POLICY_CONFIG = {
    "staff": {
        "train": ["二等座", "硬座", "硬卧"],
        "flight": ["经济舱"]
    },
    "manager": {
        "train": ["一等座", "二等座"],
        "flight": ["经济舱", "公务舱"]
    }
}

# ==========================================
# 2. 数据模型 (Data Models)
# ==========================================

@dataclass
class Trip:
    invoice_number: str
    passenger: str
    transport_type: str
    seat_class: str
    origin: str
    dest: str
    start_time: datetime
    amount: float
    origin_norm: str = "" # 归一化后的城市代码
    dest_norm: str = ""

# ==========================================
# 3. 核心算子工具 (Operators)
# ==========================================

class TravelEngine:
    def __init__(self, user_name: str, user_level: str):
        self.user_name = user_name
        self.user_level = user_level
        self.trips: List[Trip] = []
        self.report = {"status": "PASS", "warnings": [], "errors": []}

    def normalize_location(self, loc_string: str) -> str:
        """地点归一化算子：解决同城多站问题"""
        if not loc_string: return "UNKNOWN"
        # 清洗：去空格、去后缀
        loc = re.sub(r"(站|火车站|机场|国际机场)$", "", loc_string.strip())
        # 1. 查表
        if loc in CITY_MASTER_MAP: return CITY_MASTER_MAP[loc]
        # 2. 规则：剥离方位词 (XX南 -> XX)
        for suffix in ['南', '北', '东', '西']:
            if loc.endswith(suffix) and len(loc) > 2:
                return loc[:-1]
        return loc
    
    

    def add_invoice(self, invoice_json: Dict[str, Any]):
        """解析并校验单张发票算子"""
        try:
            details = invoice_json.get('details', {})
            raw = details.get('raw_data', {})
            merge = invoice_json.get('merge_result', {}).get('changes', {})
            detail_list = raw.get('detailList', [{}])[0]

            # 提取字段
            passenger = detail_list.get('name')
            seat = detail_list.get('xb')
            origin = detail_list.get('startStation')
            dest = detail_list.get('endStation')
            inv_num = details.get('invoice_number')

            # 时间解析：优先取 merge_result
            time_str = merge.get('departure_time', {}).get('new')
            if time_str:
                dt = datetime.strptime(time_str, "%Y-%m-%d %H:%M")
            else:
                dt = datetime.strptime(f"{detail_list.get('boardDate')} {detail_list.get('startTime')}", "%Y%m%d %H:%M")

            # 构建Trip对象并归一化地点
            trip = Trip(
                invoice_number=inv_num,
                passenger=passenger,
                transport_type="train" if detail_list.get('trainNum') else "flight",
                seat_class=seat,
                origin=origin,
                dest=dest,
                start_time=dt,
                amount=float(merge.get('ticket_price', {}).get('new', raw.get('all_valorem_tax'))),
                origin_norm=self.normalize_location(origin),
                dest_norm=self.normalize_location(dest)
            )

            # 立即进行单票校验
            self._validate_single_trip(trip)
            self.trips.append(trip)

        except Exception as e:
            self.report["errors"].append(f"发票解析失败: {str(e)}")

    def _validate_single_trip(self, trip: Trip):
        """单票合规性校验算子"""
        # 1. 身份验证
        if trip.passenger != self.user_name:
            self.report["errors"].append(f"【身份不符】单号{trip.invoice_number}: 乘车人 {trip.passenger} 与报销人不一致")
        
        # 2. 标准验证
        allowed = POLICY_CONFIG.get(self.user_level, {}).get(trip.transport_type, [])
        if trip.seat_class not in allowed:
            self.report["warnings"].append(f"【超标】单号{trip.invoice_number}: {self.user_level}职级不可乘坐 {trip.seat_class}")

    def run_chain_analysis(self):
        """行程闭环算子：全量行程链条分析"""
        if not self.trips:
            self.report["errors"].append("未检测到有效行程单据")
            return

        # 1. 按时间排序
        self.trips.sort(key=lambda x: x.start_time)

        # 2. 检查逻辑缺口
        for i in range(len(self.trips) - 1):
            curr = self.trips[i]
            nxt = self.trips[i+1]

            if curr.dest_norm != nxt.origin_norm:
                self.report["errors"].append(
                    f"【行程断点】{curr.start_time.date()} 抵达 {curr.dest}，但下段行程于 {nxt.start_time.date()} 从 {nxt.origin} 出发。请补充两地间交通凭证。"
                )

        # 3. 结果汇总
        if self.report["errors"]:
            self.report["status"] = "REJECTED"
        elif self.report["warnings"]:
            self.report["status"] = "WARNING"

# ==========================================
# 4. 执行入口 (Main)
# ==========================================

if __name__ == "__main__":
    # 1. 模拟验真后的 JSON 数据 (即你提供的格式)
    raw_json_data = {
        "result": "valid",
        "details": {
            "invoice_number": "25119121152005319784",
            "raw_data": {
                "detailList": [{
                    "name": "张治坤", "xb": "二等座", "trainNum": "G75",
                    "boardDate": "20251002", "startTime": "07:05",
                    "startStation": "北京西", "endStation": "怀化南",
                    "all_valorem_tax": "930.5"
                }]
            }
        },
        "merge_result": {
            "changes": {
                "departure_time": {"new": "2025-10-02 07:05"},
                "ticket_price": {"new": "930.5"}
            }
        }
    }

    # 模拟第二张发票（形成闭环）
    mock_json_2 = {
        "details": {
            "invoice_number": "TICKET_002",
            "raw_data": {
                "detailList": [{
                    "name": "张治坤", "xb": "二等座", "trainNum": "G88",
                    "boardDate": "20251005", "startTime": "14:00",
                    "startStation": "怀化", "endStation": "北京西",
                    "all_valorem_tax": "930.5"
                }]
            }
        },
        "merge_result": {"changes": {}}
    }

    # 2. 初始化引擎 (指定报销人张治坤，职级staff)
    engine = TravelEngine(user_name="张治坤", user_level="staff")

    # 3. 压入发票数据
    engine.add_invoice(raw_json_data)
    engine.add_invoice(mock_json_2)

    # 4. 执行全量闭环分析
    engine.run_chain_analysis()

    # 5. 输出最终报销结论
    print(f"=== 报销审核报告 ({engine.report['status']}) ===")
    if engine.report["errors"]:
        print("❌ 错误 (阻断报销):")
        for err in engine.report["errors"]: print(f"  - {err}")
    
    if engine.report["warnings"]:
        print("⚠️ 警告 (需人工核对):")
        for warn in engine.report["warnings"]: print(f"  - {warn}")

    if not engine.report["errors"] and not engine.report["warnings"]:
        print("✅ 审核通过，行程完美闭环且符合标准。")