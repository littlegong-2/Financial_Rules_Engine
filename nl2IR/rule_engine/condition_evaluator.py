"""
条件评估器：将 IR conditions 节点编译为可调用的谓词函数。
支持 AND / OR 逻辑，以及嵌套条件。
"""
from typing import Any, Callable, Dict

from .models import Claim


# ── 单个条件评估 ──────────────────────────────────────────────

def _eval_single(item: dict, claim: Claim) -> bool:
    """评估一个叶子条件节点"""
    field: str = item["field"]
    op: str = item["operator"]
    expected: Any = item["value"]
    actual: Any = claim.get(field)

    # 字段缺失时的默认行为
    if actual is None:
        if op in ("greater", "less", "greater_equal", "less_equal", "equal", "in"):
            return False
        if op in ("not_equal", "not_in"):
            return True
        return False

    if op == "equal":
        return actual == expected
    if op == "not_equal":
        return actual != expected
    if op == "in":
        return actual in expected
    if op == "not_in":
        return actual not in expected
    if op == "greater":
        return actual > expected
    if op == "greater_equal":
        return actual >= expected
    if op == "less":
        return actual < expected
    if op == "less_equal":
        return actual <= expected
    if op == "exists":
        return field in claim
    if op == "not_exists":
        return field not in claim

    # 未知操作符：保守返回 False
    return False


# ── 条件树编译 ────────────────────────────────────────────────

def compile_condition(ir_conditions: dict) -> Callable[[Claim], bool]:
    """
    将 IR conditions 节点编译为谓词函数。
    支持递归嵌套：每个 item 可以是叶子条件，也可以是带 logic/items 的子树。
    """
    logic: str = ir_conditions.get("logic", "AND").upper()
    items: list = ir_conditions.get("items", [])

    predicates = []
    for item in items:
        if "items" in item:
            # 嵌套条件子树
            predicates.append(compile_condition(item))
        else:
            # 叶子条件，捕获 item 的当前值
            captured = item
            predicates.append(lambda claim, c=captured: _eval_single(c, claim))

    if logic == "AND":
        def predicate(claim: Claim) -> bool:
            return all(p(claim) for p in predicates)
    else:  # OR
        def predicate(claim: Claim) -> bool:
            return any(p(claim) for p in predicates)

    return predicate
