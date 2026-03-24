import json

OPERATOR_MAP = {
    "equal": "==",
    "not_equal": "!=",
    "in": "in",
    "not_in": "not in",
    "greater": ">",
    "less": "<",
    "greater_equal": ">=",
    "less_equal": "<="
}


class Rule:
    def __init__(self, rule_id, priority, condition_fn, action_fn):
        self.rule_id = rule_id
        self.priority = priority
        self.condition_fn = condition_fn
        self.action_fn = action_fn

    def apply(self, fact, result):
        if self.condition_fn(fact):
            self.action_fn(fact, result)
            return True
        return False


def build_condition(ir_conditions):

    items = ir_conditions["items"]

    def condition(fact):
        # print("当前fact数据：", fact)  # 查看缺失值的字段 （注释掉debug输出）
        results = []

        for item in items:
            field = item["field"]
            op = item["operator"]
            value = item["value"]

            fact_value = fact.get(field)

            # 处理缺失字段（None值）
            if fact_value is None:
                if op in ["greater", "less", "greater_equal", "less_equal"]:
                    results.append(False)
                elif op == "not_equal":
                    results.append(True)
                else:
                    results.append(False)
                continue

            if op == "equal":
                results.append(fact_value == value)

            elif op == "not_equal":
                results.append(fact_value != value)

            elif op == "in":
                results.append(fact_value in value)

            elif op == "not_in":
                results.append(fact_value not in value)

            elif op == "greater":
                results.append(fact_value > value)

            elif op == "less":
                results.append(fact_value < value)

            elif op == "greater_equal":
                results.append(fact_value >= value)

            elif op == "less_equal":
                results.append(fact_value <= value)

        return all(results)

    return condition


def build_action(effects):

    def action(fact, result):

        for effect in effects:

            field = effect["field"]
            action_type = effect["action"]
            value = effect["value"]

            if action_type == "set":
                result[field] = value

            elif action_type == "max_allowed":
                prev = result.get(field)

                if prev is None:
                    result[field] = value
                else:
                    result[field] = max(prev, value)

            elif action_type == "append":
                result.setdefault(field, []).append(value)

            elif action_type == "calculate":
                result[field] = eval(value, {}, result)

    return action


def compile_rules(ir_dataset):

    rules = []

    for item in ir_dataset:

        ir = item["ir"]

        condition_fn = build_condition(ir["conditions"])
        action_fn = build_action(ir["effects"])

        rule = Rule(
            rule_id=ir["rule_id"],
            priority=ir["priority"],
            condition_fn=condition_fn,
            action_fn=action_fn
        )

        rules.append(rule)

    rules.sort(key=lambda r: r.priority, reverse=True)

    return rules


def run_engine(rules, fact):

    result = {}

    # for rule in rules:
    #     rule.apply(fact, result)
    result = {}
    print(f"当前待处理的fact：{fact}")
    for idx, rule in enumerate(rules):
        print(f"正在执行第 {idx+1} 条规则：{rule}")  # 打印规则内容
        try:
            rule.apply(fact, result)
        except Exception as e:
            print(f"执行规则 {rule} 时出错：{str(e)}")
            raise  # 抛出异常，方便定位
    return result


def load_rules(json_path):

    with open(json_path, "r", encoding="utf8") as f:
        data = json.load(f)

    return compile_rules(data)