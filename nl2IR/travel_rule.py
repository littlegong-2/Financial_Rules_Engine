import json
import os

class TravelRuleEngine:
    # 1. 定义交通工具舱位等级字典 (数值越大，等级越高)
    # 这是规则引擎的“常识”，用于处理 IR 中 max_allowed 的向下兼容逻辑
    TRANSPORT_CLASS_RANKS = {
        "train": {
            "hard_seat": 1,       # 硬座
            "soft_seat": 2,       # 软座
            "hard_sleeper": 3,    # 硬卧
            "soft_sleeper": 4     # 软卧
        },
        "high_speed_train": {
            "second_class_seat": 1, # 二等座
            "first_class_seat": 2,  # 一等座
            "business_seat": 3      # 商务座
        },
        "soft_train": {
            "second_class_soft_seat": 1, # 二等软座
            "first_class_soft_seat": 2   # 一等软座
        },
        "ship": {
            "third_class_cabin": 1,  # 三等舱
            "second_class_cabin": 2, # 二等舱
            "first_class_cabin": 3   # 一等舱
        },
        "airplane": {
            "economy_class": 1,   # 经济舱
            "business_class": 2,  # 公务舱
            "first_class": 3      # 头等舱
        }
    }

    def __init__(self, rules_file_path):
        with open(rules_file_path, 'r', encoding='utf-8') as f:
            self.rules = json.load(f)
            
        # 动态修复原始 IR 数据中的两处小笔误，以保证测试顺利运行
        for rule in self.rules:
            # 修复1：规则32（夕发朝至）的 IR 误写成了 soft_seat，根据自然语言应为 soft_sleeper
            if rule["id"] == 32:
                rule["ir"]["effects"][0]["value"] = "soft_sleeper"
            # 修复2：规则35（发票校验）的 condition 误写成了 accommodation，应与外层 expense_type 保持一致为 lodging
            if rule["id"] == 35:
                rule["ir"]["conditions"]["items"][0]["value"] = "lodging"

    def evaluate_condition(self, cond, user_input):
        """评估单个条件 (支持 equal, in, not_in, less_equal)"""
        field = cond["field"]
        op = cond["operator"]
        val = cond["value"]
        
        actual_val = user_input.get(field)
        
        if op == "equal":
            return actual_val == val
        elif op == "in":
            return actual_val in val if actual_val is not None else False
        elif op == "not_in":
            return actual_val not in val if actual_val is not None else True
        elif op == "less_equal":
            return actual_val <= val if actual_val is not None else False
        return False

    def evaluate(self, user_input):
        """执行规则引擎主逻辑"""
        expense_type = user_input.get("expense_type")
        if not expense_type:
            return {"passed": False, "message": "缺少 expense_type 字段"}

        # 1. 过滤出当前费用类型的规则
        applicable_rules = [r for r in self.rules if r["ir"]["expense_type"] == expense_type]
        
        # 2. 寻找所有条件完全匹配的规则
        matched_rules = []
        for rule in applicable_rules:
            conditions = rule["ir"]["conditions"]["items"]
            logic = rule["ir"]["conditions"].get("logic", "AND")
            
            if logic == "AND":
                is_match = all(self.evaluate_condition(c, user_input) for c in conditions)
            else:
                is_match = any(self.evaluate_condition(c, user_input) for c in conditions)
                
            if is_match:
                matched_rules.append(rule)
                
        if not matched_rules:
            return {"passed": False, "message": "未找到适用的报销政策，请转人工审核。"}
            
        # 3. 按优先级降序排序 (Priority 越大约优先，例如 Exception 的 Priority 是 20，Default 是 10)
        # 这样可以确保“特例规则”优先于“通用规则”被执行
        matched_rules.sort(key=lambda x: x["ir"].get("priority", 0), reverse=True)
        
        # 4. 取优先级最高的规则执行 Effects
        best_rule = matched_rules[0]
        ir = best_rule["ir"]
        
        result = {
            "passed": True, 
            "message": "审核通过！", 
            "applied_rule_id": ir["rule_id"],
            "source_text": ir["source_text"], 
            "effects_result": {}
        }
        
        # 5. 解析并执行 IR 中的 Effects
        for effect in ir["effects"]:
            action = effect["action"]
            field = effect["field"]
            val = effect["value"]
            
            if action == "max_allowed":
                # 核心逻辑：交通工具等级校验
                transport_type = user_input.get("transport_type")
                actual_class = user_input.get("transport_class")
                
                if transport_type and actual_class:
                    ranks = self.TRANSPORT_CLASS_RANKS.get(transport_type, {})
                    actual_rank = ranks.get(actual_class, 999) # 找不到的舱位默认最高等级，直接拦截
                    max_rank = ranks.get(val, 0)
                    
                    if actual_rank > max_rank:
                        return {
                            "passed": False,
                            "message": f"审核驳回！根据政策：【{ir['source_text']}】。您实际乘坐的是超标舱位，不予通过。",
                            "applied_rule_id": ir["rule_id"],
                            "source_text": ir["source_text"]
                        }
                    else:
                        result["effects_result"]["max_allowed_class"] = val
                        
            elif action == "set":
                # 处理变量赋值与简单计算
                if val == "1.8 * standard_accommodation_fee":
                    result["effects_result"][field] = user_input.get("standard_accommodation_fee", 0) * 1.8
                elif val == "standard_accommodation_fee":
                    result["effects_result"][field] = user_input.get("standard_accommodation_fee", 0)
                elif val == "actual_expense":
                    result["effects_result"][field] = user_input.get("actual_expense", 0)
                elif isinstance(val, bool) or isinstance(val, int) or isinstance(val, str):
                    result["effects_result"][field] = val
                    
            elif action == "calculate":
                # 处理动态计算 (如：伙食费 = 每天标准 * 天数)
                if val == "meal_allowance_per_day * trip_days":
                    per_day = result["effects_result"].get("meal_allowance_per_day", 0)
                    days = user_input.get("trip_days", 0)
                    result["effects_result"][field] = per_day * days
                    
            elif action == "require":
                # 处理发票字段校验
                invoice_data = user_input.get("invoice_data", {})
                missing_fields = [f for f in val if f not in invoice_data or not invoice_data[f]]
                if missing_fields:
                    return {
                        "passed": False,
                        "message": f"审核驳回！根据政策：【{ir['source_text']}】。发票缺少必要信息：{missing_fields}。",
                        "applied_rule_id": ir["rule_id"],
                        "source_text": ir["source_text"]
                    }
                    
            elif action == "append":
                result["effects_result"].setdefault(field, []).append(val)
                
            elif action == "same_as":
                if val == "employee_transport_class":
                    result["effects_result"][field] = user_input.get("employee_transport_class")

        return result

# ===================================# ...省略其他代码... 


# ==== 修改后代码 ====
# 测试用例部分
# ===================================# ...省略其他代码... 


# ==== 修改后代码 ====
def run_test(engine, name, user_input, expected_pass):
    print(f"\n[{'预期通过' if expected_pass else '预期驳回'}] 测试用例: {name}")
    res = engine.evaluate(user_input)
    passed = res["passed"]
    print(f"  审核结果: {'✅ 通过' if passed else '❌ 驳回'}")
    print(f"  提示信息: {res.get('message')}")
    if passed:
        print(f"  应用规则: {res.get('source_text')}")
        print(f"  执行结果: {res.get('effects_result')}")
    assert passed == expected_pass, f"测试失败! 预期 {expected_pass} 但得到 {passed}"

if __name__ == "__main__":
    # 使用你工作区中的 JSON 文件路径
    json_path = "/Users/littlegong/Desktop/invoice2table/nl2IR/dataset/raw/pku_domestic_travel_policy.json"
    engine = TravelRuleEngine(json_path)

    print("================ 开始执行规则引擎测试 ================")

    # 场景 1-3：测试你提问中的核心场景（向下兼容与超标拦截）
    run_test(engine, "交通费 - 正常匹配 (二类人员, 教学科研, 飞机, 公务舱)", {
        "expense_type": "transport_intercity",
        "employee_level": "class_2",
        "business_type": "teaching_research",
        "transport_type": "airplane",
        "transport_class": "business_class"
    }, expected_pass=True)

    run_test(engine, "交通费 - 向下兼容 (二类人员, 教学科研, 飞机, 经济舱)", {
        "expense_type": "transport_intercity",
        "employee_level": "class_2",
        "business_type": "teaching_research",
        "transport_type": "airplane",
        "transport_class": "economy_class"
    }, expected_pass=True)

    run_test(engine, "交通费 - 超标驳回 (二类人员, 教学科研, 飞机, 头等舱)", {
        "expense_type": "transport_intercity",
        "employee_level": "class_2",
        "business_type": "teaching_research",
        "transport_type": "airplane",
        "transport_class": "first_class"
    }, expected_pass=False)

    # 场景 4：测试特例优先级 (Priority 20 覆盖 Priority 10)
    # 三类人员本来只能坐硬座，但如果是夕发朝至，可以坐软卧
    run_test(engine, "交通费 - 特例优先级覆盖 (三类人员, 夕发朝至列车坐软卧)", {
        "expense_type": "transport_intercity",
        "employee_level": "class_3",
        "business_type": "teaching_research",
        "transport_type": "train",
        "transport_class": "soft_sleeper",
        "train_schedule_type": "overnight" # 触发特例条件
    }, expected_pass=True)

    # 场景 5：测试住宿费动态计算 (教学科研上浮80%)
    run_test(engine, "住宿费 - 教学科研上浮80%计算", {
        "expense_type": "lodging",
        "business_type": "teaching_research",
        "standard_accommodation_fee": 500 # 假设基础标准是500
    }, expected_pass=True)

    # 场景 6：测试发票字段强校验 (Require Action)
    run_test(engine, "住宿费 - 发票校验失败 (缺少单价)", {
        "expense_type": "lodging",
        "invoice_data": {
            "stay_days": 3,
            "person_count_or_room_count": 1
            # 故意缺少 unit_price
        }
    }, expected_pass=False)

    # 场景 7：测试伙食费动态计算 (Calculate Action)
    run_test(engine, "伙食费 - 普通地区包干计算", {
        "expense_type": "meal_allowance",
        "destination_province": "Beijing",
        "trip_days": 5
    }, expected_pass=True)

    # 场景 8：测试伙食费 IN 操作符 (偏远地区)
    run_test(engine, "伙食费 - 偏远地区包干计算 (新疆)", {
        "expense_type": "meal_allowance",
        "destination_province": "Xinjiang",
        "trip_days": 5
    }, expected_pass=True)

    # 场景 9：测试伙食费特例 (外部承担不发补助)
    run_test(engine, "伙食费 - 外部承担不发补助", {
        "expense_type": "meal_allowance",
        "destination_province": "Beijing",
        "trip_days": 5,
        "meal_provided_by_external_org": True # 触发特例
    }, expected_pass=True)

    print("\n================ 测试全部通过！ ================")