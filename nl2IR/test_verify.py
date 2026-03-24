from verify import verify_fact_against_rules

# 测试场景：一类人员的完整出差信息全部符合规则
complete_fact = {
    "business_type": "teaching_research",
    "employee_level": "class_1",
    "transport_type": "train",
    "transport_class_train": "soft_seat",
    "max_accommodation_fee": 1000  # 补充住宿费信息
}

print("\n" + "="*60)
print("测试：完整的fact（应该全部通过）")
print("="*60)
result = verify_fact_against_rules("./nl2IR/dataset/raw/pku_domestic_travel_policy.json", complete_fact)
print(f"\n✓ 最终结论：{'整体通过' if result['passed'] else '存在违规'}")

print("\n" + "="*60)
print("测试：不符合的fact（违反规则）")
print("="*60)

violation_fact = {
    "business_type": "teaching_research",
    "employee_level": "class_1",
    "transport_type": "train",
    "transport_class_train": "soft_seat", 
}

violation_fact = {
    "business_type": "teaching_research",
    "employee_level": "class_2",
    "transport_type": "train",
    "transport_class_train": "soft_seat", 
}

result = verify_fact_against_rules("./nl2IR/dataset/raw/pku_domestic_travel_policy.json", violation_fact)
print(f"\n✗ 最终结论：{'整体通过' if result['passed'] else '存在违规'}")
