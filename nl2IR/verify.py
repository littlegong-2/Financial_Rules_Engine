"""
规则验证引擎：验证 fact 是否符合 IR 规则的约束
"""
import json
from ir_to_rules import build_condition


def verify_fact_against_rules(json_path, fact):
    """
    验证 fact 是否符合所有适用规则的约束
    
    流程：
    1. 遍历 IR 规则
    2. 对每条规则，检查conditions是否满足
    3. 如果conditions满足，检查fact是否符合其effects约束
    4. 返回验证结果（是否通过、匹配的规则、违反的约束）
    
    :param json_path: IR 数据文件路径
    :param fact: 待验证的事实数据 dict
    :return: {
        "passed": bool,                # 整体是否通过验证
        "matched_rules": [
            {
                "rule_id": "...",
                "nl": "...",             # 自然语言描述
                "passed": True/False,
                "violations": [...]      # 如果不通过，列出违反的具体约束
            }
        ],
        "violations": [...]            # 所有违反的约束说明
    }
    """
    with open(json_path, "r", encoding="utf8") as f:
        ir_data = json.load(f)
    
    result = {
        "passed": True,
        "matched_rules": [],
        "violations": []
    }
    
    print(f"\n{'='*50}")
    print(f"开始验证 fact")
    print(f"待验证数据：{json.dumps(fact, ensure_ascii=False, indent=2)}")
    print(f"{'='*50}\n")
    
    for item in ir_data:
        ir = item["ir"]
        rule_id = ir["rule_id"]
        conditions = ir["conditions"]
        effects = ir["effects"]
        nl_text = item.get("nl", "")
        
        # 1. 检查conditions是否满足
        condition_fn = build_condition(conditions)
        
        if not condition_fn(fact):
            continue  # 此条规则的前置条件不满足，跳过
        
        print(f"[MATCH] 规则命中: {rule_id}")
        print(f"  描述: {nl_text}")
        
        # 2. 检查fact中的字段是否符合effect的约束
        rule_violations = []
        rule_passed = True
        
        for effect in effects:
            field = effect["field"]
            action_type = effect["action"]
            rule_value = effect["value"]
            fact_value = fact.get(field)
            
            # 根据不同的action类型检查约束
            if action_type == "max_allowed":
                # 最多允许的值/类型
                if fact_value == rule_value:
                    print(f"  [OK] {field} = {fact_value} (符合: {rule_value})")
                else:
                    print(f"  [FAIL] {field} = {fact_value} (应为: {rule_value})")
                    rule_violations.append(f"{field} 应为 {rule_value}，实际为 {fact_value}")
                    rule_passed = False
            
            elif action_type == "set":
                # 字段必须等于指定值
                if fact_value == rule_value:
                    print(f"  [OK] {field} = {fact_value} (符合)")
                else:
                    print(f"  [FAIL] {field} = {fact_value} (应为: {rule_value})")
                    rule_violations.append(f"{field} 必须为 {rule_value}，实际为 {fact_value}")
                    rule_passed = False
            
            elif action_type == "in":
                # 字段值必须在允许列表中
                if fact_value in rule_value:
                    print(f"  [OK] {field} = {fact_value} (在允许列表中)")
                else:
                    print(f"  [FAIL] {field} = {fact_value} (不在允许列表 {rule_value} 中)")
                    rule_violations.append(f"{field} 必须在 {rule_value} 中")
                    rule_passed = False
        
        # 保存此规则的验证结果
        matched_rule_info = {
            "rule_id": rule_id,
            "nl": nl_text,
            "passed": rule_passed,
            "violations": rule_violations
        }
        result["matched_rules"].append(matched_rule_info)
        
        # 如果该规则不通过，更新整体结果
        if not rule_passed:
            result["violations"].extend([f"[{rule_id}] {v}" for v in rule_violations])
            result["passed"] = False
        
        print()
    
    # 3. 总结结果
    if not result["matched_rules"]:
        result["passed"] = False
        result["violations"].append("未找到匹配的规则（conditions都不满足）")
    
    print(f"{'='*50}")
    print(f"验证结果汇总")
    print(f"{'='*50}")
    print(f"整体判定：{'[PASS] 通过' if result['passed'] else '[FAIL] 不通过'}")
    print(f"命中规则数：{len(result['matched_rules'])} 条")
    
    if result['matched_rules']:
        passed_count = sum(1 for r in result['matched_rules'] if r['passed'])
        print(f"  - 通过验证：{passed_count} 条")
        print(f"  - 未通过验证：{len(result['matched_rules']) - passed_count} 条")
    
    if result['violations']:
        print(f"\n违反的约束：")
        for v in result['violations']:
            print(f"  - {v}")
    
    print(f"{'='*50}\n")
    
    return result
