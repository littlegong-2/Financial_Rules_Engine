from verify import verify_fact_against_rules

# 测试场景：一类人员，教学科研出差，乘坐火车软座
fact = {
    "business_type": "teaching_research",
    "employee_level": "class_1",
    "transport_type": "train",
    "transport_class_train": "soft_seat"
}

# 验证此fact是否符合规则
result = verify_fact_against_rules("./nl2IR/dataset/raw/pku_domestic_travel_policy.json", fact)

# 打印最终结果
print(f"\n最终结论：{result['passed']}")
print(f"详细结果：{result}")

