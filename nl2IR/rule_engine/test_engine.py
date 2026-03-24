"""
规则引擎测试套件
覆盖：交通费上限校验、住宿费计算、伙食费计算、发票必填校验、直接拒绝、优先级覆盖等场景
"""
import json
import sys
from pathlib import Path

# 将项目根目录加入 sys.path，使 rule_engine 包可被导入
sys.path.insert(0, str(Path(__file__).parent.parent))

from nl2IR.rule_engine import RuleEngine

RULES_PATH = Path(__file__).parent.parent / "dataset/raw/pku_domestic_travel_policy.json"

# ── 测试工具 ──────────────────────────────────────────────────

def run_test(engine: RuleEngine, name: str, claim_data: dict, expected_pass: bool):
    tag = "预期通过" if expected_pass else "预期驳回"
    print(f"\n[{tag}] {name}")
    result = engine.evaluate(claim_data)
    icon = "✅" if result.passed else "❌"
    print(f"  结果：{icon} {'通过' if result.passed else '驳回'}")
    print(f"  摘要：{result.summary}")
    if result.computed:
        clean = {k: v for k, v in result.computed.items() if not k.startswith("_")}
        if clean:
            print(f"  计算：{clean}")
    if result.violations:
        for v in result.violations:
            print(f"  违规：[{v.severity}] {v.message}")
    assert result.passed == expected_pass, (
        f"断言失败！预期 {expected_pass}，实际 {result.passed}\n摘要：{result.summary}"
    )


# ── 测试用例 ──────────────────────────────────────────────────

def test_transport(engine):
    print("\n" + "=" * 60)
    print("【交通费】")
    print("=" * 60)

    # 场景 1：正好等于上限 → 通过
    run_test(engine, "二类人员·教学科研·飞机·公务舱（等于上限）", {
        "expense_type": "transport_intercity",
        "employee_level": "class_2",
        "business_type": "teaching_research",
        "transport_type": "airplane",
        "transport_class_airplane": "business_class",
    }, expected_pass=True)

    # 场景 2：低于上限 → 通过（向下兼容）
    run_test(engine, "二类人员·教学科研·飞机·经济舱（低于上限）", {
        "expense_type": "transport_intercity",
        "employee_level": "class_2",
        "business_type": "teaching_research",
        "transport_type": "airplane",
        "transport_class_airplane": "economy_class",
    }, expected_pass=True)

    # 场景 3：超出上限 → 驳回
    run_test(engine, "二类人员·教学科研·飞机·头等舱（超出上限）", {
        "expense_type": "transport_intercity",
        "employee_level": "class_2",
        "business_type": "teaching_research",
        "transport_type": "airplane",
        "transport_class_airplane": "first_class",
    }, expected_pass=False)

    # 场景 4：三类人员·高铁·二等座 → 通过
    run_test(engine, "三类人员·教学科研·高铁·二等座（等于上限）", {
        "expense_type": "transport_intercity",
        "employee_level": "class_3",
        "business_type": "teaching_research",
        "transport_type": "high_speed_train",
        "transport_class_high_speed_train": "second_class_seat",
    }, expected_pass=True)

    # 场景 5：三类人员·高铁·商务座 → 驳回
    run_test(engine, "三类人员·教学科研·高铁·商务座（超出上限）", {
        "expense_type": "transport_intercity",
        "employee_level": "class_3",
        "business_type": "teaching_research",
        "transport_type": "high_speed_train",
        "transport_class_high_speed_train": "business_seat",
    }, expected_pass=False)

    # 场景 6：夕发朝至特例（priority=20 覆盖 priority=10）
    run_test(engine, "三类人员·夕发朝至·软卧（特例覆盖）", {
        "expense_type": "transport_intercity",
        "employee_level": "class_3",
        "business_type": "teaching_research",
        "transport_type": "train",
        "transport_class_train": "soft_sleeper",
        "train_schedule_type": "overnight",
    }, expected_pass=True)

    # 场景 7：一类人员·随行人员同等级
    run_test(engine, "一类人员·随行一人·同等级交通", {
        "expense_type": "transport_intercity",
        "employee_level": "class_1",
        "business_type": "teaching_research",
        "transport_type": "airplane",
        "transport_class_airplane": "first_class",
        "companion_count": 1,
        "employee_transport_class": "first_class",
    }, expected_pass=True)


def test_lodging(engine):
    print("\n" + "=" * 60)
    print("【住宿费】")
    print("=" * 60)

    # 场景 8：教学科研·北京·二类·普通月份 → 标准650，上浮80% = 1170
    run_test(engine, "教学科研·北京·二类·普通月份（标准650×1.8=1170）", {
        "expense_type": "lodging",
        "business_type": "teaching_research",
        "destination_region": "北京",
        "destination_city": "全市",
        "employee_level": "class_2",
        "trip_month": 5,
        "invoice_data": {
            "stay_days": 3,
            "person_count_or_room_count": 1,
            "unit_price": 1000,
        },
    }, expected_pass=True)

    # 场景 9：其他业务·广州·三类·普通月份 → 标准450，严格按标准
    run_test(engine, "其他业务·广州·三类·普通月份（标准450）", {
        "expense_type": "lodging",
        "business_type": "other",
        "destination_region": "广东",
        "destination_city": "广州",
        "employee_level": "class_3",
        "trip_month": 6,
        "invoice_data": {
            "stay_days": 2,
            "person_count_or_room_count": 1,
            "unit_price": 400,
        },
    }, expected_pass=True)

    # 场景 10：教学科研·秦皇岛·三类·旺季7月 → 旺季标准500，上浮80% = 900
    run_test(engine, "教学科研·秦皇岛·三类·旺季7月（旺季500×1.8=900）", {
        "expense_type": "lodging",
        "business_type": "teaching_research",
        "destination_region": "河北",
        "destination_city": "秦皇岛",
        "employee_level": "class_3",
        "trip_month": 7,
        "invoice_data": {
            "stay_days": 3,
            "person_count_or_room_count": 1,
            "unit_price": 800,
        },
    }, expected_pass=True)

    # 场景 11：发票缺少必填字段 → 驳回
    run_test(engine, "住宿费·发票缺少单价 → 驳回", {
        "expense_type": "lodging",
        "business_type": "teaching_research",
        "destination_region": "北京",
        "destination_city": "全市",
        "employee_level": "class_2",
        "trip_month": 5,
        "invoice_data": {
            "stay_days": 3,
            "person_count_or_room_count": 1,
            # 故意缺少 unit_price
        },
    }, expected_pass=False)

    # 场景 12：会议指定酒店特例 → 实报实销
    run_test(engine, "会议指定酒店·实报实销特例", {
        "expense_type": "lodging",
        "business_type": "other",
        "trip_purpose": "conference",
        "hotel_designated_by_organizer": True,
        "actual_expense": 800,
        "destination_region": "上海",
        "destination_city": "全市",
        "employee_level": "class_3",
        "trip_month": 3,
        "invoice_data": {
            "stay_days": 2,
            "person_count_or_room_count": 1,
            "unit_price": 400,
        },
    }, expected_pass=True)

    # 场景 13：三亚·旺季（10月）·一类 → 旺季标准1200
    run_test(engine, "其他业务·三亚·一类·旺季10月（旺季标准1200）", {
        "expense_type": "lodging",
        "business_type": "other",
        "destination_region": "海南",
        "destination_city": "三亚",
        "employee_level": "class_1",
        "trip_month": 10,
        "invoice_data": {
            "stay_days": 2,
            "person_count_or_room_count": 1,
            "unit_price": 1200,
        },
    }, expected_pass=True)


def test_meal_allowance(engine):
    print("\n" + "=" * 60)
    print("【伙食补助费】")
    print("=" * 60)

    # 场景 12：普通地区·100元/天
    run_test(engine, "普通地区·5天·伙食补助计算", {
        "expense_type": "meal_allowance",
        "destination_province": "Beijing",
        "trip_days": 5,
    }, expected_pass=True)

    # 场景 13：西藏·120元/天（高原地区特例）
    run_test(engine, "西藏·5天·高原地区伙食补助计算", {
        "expense_type": "meal_allowance",
        "destination_province": "Tibet",
        "trip_days": 5,
    }, expected_pass=True)

    # 场景 14：新疆·120元/天
    run_test(engine, "新疆·3天·高原地区伙食补助计算", {
        "expense_type": "meal_allowance",
        "destination_province": "Xinjiang",
        "trip_days": 3,
    }, expected_pass=True)

    # 场景 15：校外单位已负担伙食费 → 直接拒绝
    run_test(engine, "校外单位已负担伙食费 → 拒绝重复领取", {
        "expense_type": "meal_allowance",
        "destination_province": "Beijing",
        "trip_days": 3,
        "meal_provided_by_external_org": True,
    }, expected_pass=False)


# ── 主入口 ────────────────────────────────────────────────────

if __name__ == "__main__":
    print("初始化规则引擎...")
    engine = RuleEngine(RULES_PATH, debug=False)
    print(f"已加载 {len(engine._compiled)} 条规则")

    test_transport(engine)
    test_lodging(engine)
    test_meal_allowance(engine)

    print("\n" + "=" * 60)
    print("✅ 所有测试通过！")
    print("=" * 60)
