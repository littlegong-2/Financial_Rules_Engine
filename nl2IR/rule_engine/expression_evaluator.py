"""
表达式求值器：安全地执行 IR 中的 expression 类型 value。
使用白名单变量解析，不依赖 eval()，避免安全风险。
"""
import ast
import operator
from typing import Any, Dict


# ── 支持的运算符白名单 ────────────────────────────────────────
_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
}


class ExpressionEvaluator:
    """
    安全的算术表达式求值器。
    支持：数字字面量、变量引用、四则运算、括号。
    不支持：函数调用、属性访问、比较/逻辑运算（这些由条件评估器处理）。
    """

    def evaluate(self, expr: str, context: Dict[str, Any]) -> Any:
        """
        求值表达式字符串。
        context 包含可引用的变量（来自 claim.data 和已计算的 computed 字典）。

        示例：
            evaluate("1.8 * standard_accommodation_fee", {"standard_accommodation_fee": 500})
            → 900.0
        """
        try:
            tree = ast.parse(expr, mode="eval")
            return self._eval_node(tree.body, context)
        except (ValueError, TypeError, KeyError) as e:
            raise ValueError(f"表达式求值失败 [{expr!r}]: {e}") from e
        except SyntaxError as e:
            raise ValueError(f"表达式语法错误 [{expr!r}]: {e}") from e

    def _eval_node(self, node: ast.AST, ctx: Dict[str, Any]) -> Any:
        # 数字字面量
        if isinstance(node, ast.Constant):
            if not isinstance(node.value, (int, float)):
                raise ValueError(f"不支持的字面量类型: {type(node.value)}")
            return node.value

        # 变量引用
        if isinstance(node, ast.Name):
            if node.id not in ctx:
                raise KeyError(f"未定义的变量: {node.id!r}")
            return ctx[node.id]

        # 二元运算
        if isinstance(node, ast.BinOp):
            op_type = type(node.op)
            if op_type not in _SAFE_OPS:
                raise ValueError(f"不支持的运算符: {op_type.__name__}")
            left = self._eval_node(node.left, ctx)
            right = self._eval_node(node.right, ctx)
            return _SAFE_OPS[op_type](left, right)

        # 一元运算
        if isinstance(node, ast.UnaryOp):
            op_type = type(node.op)
            if op_type not in _SAFE_OPS:
                raise ValueError(f"不支持的一元运算符: {op_type.__name__}")
            operand = self._eval_node(node.operand, ctx)
            return _SAFE_OPS[op_type](operand)

        raise ValueError(f"不支持的 AST 节点类型: {type(node).__name__}")


# 全局单例
default_evaluator = ExpressionEvaluator()
