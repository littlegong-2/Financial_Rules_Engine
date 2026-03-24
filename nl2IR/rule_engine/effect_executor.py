"""
Effect 执行器：根据 IR effect 节点执行具体的业务动作。
每种 action 类型对应一个独立的处理方法，便于扩展。
"""
from typing import Any, Dict, List, Optional

from .accommodation_standard import AccommodationStandardLoader, get_default_loader
from .enum_registry import EnumRegistry, default_registry
from .expression_evaluator import ExpressionEvaluator, default_evaluator
from .models import Claim, RuleResult, Violation


class EffectExecutor:
    """
    执行 IR effects 列表，将结果写入 RuleResult。
    """

    def __init__(
        self,
        enum_registry: EnumRegistry = default_registry,
        expr_evaluator: ExpressionEvaluator = default_evaluator,
        accommodation_loader: Optional[AccommodationStandardLoader] = None,
    ):
        self._enums = enum_registry
        self._expr = expr_evaluator
        self._accommodation_loader = accommodation_loader or get_default_loader()

    # ── 公共入口 ──────────────────────────────────────────────

    def execute(
        self,
        effects: List[dict],
        claim: Claim,
        rule_result: RuleResult,
        global_computed: Dict[str, Any],
    ) -> None:
        """
        依次执行 effects 列表。
        global_computed 是跨规则共享的计算结果字典（用于表达式中引用前序规则的计算值）。
        """
        for effect in effects:
            action = effect["action"]
            handler = self._HANDLERS.get(action)
            if handler is None:
                rule_result.computed["_warn"] = f"未知 action 类型: {action!r}"
                continue
            handler(self, effect, claim, rule_result, global_computed)

    # ── 各 action 处理方法 ────────────────────────────────────

    def _handle_max_allowed(
        self,
        effect: dict,
        claim: Claim,
        rule_result: RuleResult,
        global_computed: Dict[str, Any],
    ) -> None:
        """
        有序枚举上限校验。
        实际值 ≤ 上限值 → 通过；实际值 > 上限值 → 生成 Violation。
        """
        field: str = effect["field"]
        max_value: str = effect["value"]
        enum_ref: str = effect.get("enum_ref", field)
        on_violation: str = effect.get("on_violation", "reject")
        msg_template: str = effect.get(
            "violation_message",
            "实际{field}({actual_value})超出政策上限({max_value})，不予通过。",
        )

        actual_value: Optional[str] = claim.get(field)

        # 字段缺失：无法校验，记录警告
        if actual_value is None:
            rule_result.computed[f"{field}_max"] = max_value
            return

        cmp = self._enums.compare(enum_ref, actual_value, max_value)

        if cmp is None:
            # 枚举未定义或值不存在，记录警告
            rule_result.computed[f"_warn_{field}"] = (
                f"枚举 {enum_ref!r} 中找不到值 {actual_value!r} 或 {max_value!r}，跳过校验"
            )
            return

        rule_result.computed[f"{field}_max"] = max_value

        if cmp > 0:
            # 实际等级 > 上限等级 → 违规
            message = self._render_message(
                msg_template,
                field=field,
                actual_value=actual_value,
                max_value=max_value,
            )
            violation = Violation(
                rule_id=rule_result.rule_id,
                field=field,
                action="max_allowed",
                message=message,
                actual_value=actual_value,
                expected_value=max_value,
                severity=on_violation,
            )
            rule_result.violations.append(violation)
            rule_result.passed = False

    def _handle_set(
        self,
        effect: dict,
        claim: Claim,
        rule_result: RuleResult,
        global_computed: Dict[str, Any],
    ) -> None:
        """
        字段赋值。
        value_type:
          - constant  → 直接使用 value
          - field_ref → 从 claim 或 global_computed 中取值
          - expression → 表达式求值
        """
        field: str = effect["field"]
        value: Any = effect["value"]
        value_type: str = effect.get("value_type", "constant")

        resolved = self._resolve_value(value, value_type, claim, global_computed, rule_result)
        rule_result.computed[field] = resolved
        global_computed[field] = resolved

    def _handle_calculate(
        self,
        effect: dict,
        claim: Claim,
        rule_result: RuleResult,
        global_computed: Dict[str, Any],
    ) -> None:
        """表达式计算，结果写入 computed"""
        field: str = effect["field"]
        expr: str = effect["value"]

        # 构建求值上下文：claim 数据 + 已计算结果
        ctx = {**claim.data, **global_computed}
        try:
            result = self._expr.evaluate(expr, ctx)
        except ValueError as e:
            rule_result.computed[f"_error_{field}"] = str(e)
            return

        rule_result.computed[field] = result
        global_computed[field] = result

    def _handle_require(
        self,
        effect: dict,
        claim: Claim,
        rule_result: RuleResult,
        global_computed: Dict[str, Any],
    ) -> None:
        """
        必填字段校验。
        value 是字段名列表，检查 claim 中的 invoice_data（或直接在 claim.data）是否包含这些字段。
        """
        required_fields: List[str] = effect["value"]
        # 优先从 invoice_data 子字典中查找，其次从 claim 顶层查找
        invoice_data: dict = claim.get("invoice_data") or {}
        missing = [
            f for f in required_fields
            if not invoice_data.get(f) and not claim.get(f)
        ]

        if missing:
            message = f"发票缺少必要信息：{missing}"
            violation = Violation(
                rule_id=rule_result.rule_id,
                field=effect["field"],
                action="require",
                message=message,
                actual_value=None,
                expected_value=required_fields,
                severity="reject",
            )
            rule_result.violations.append(violation)
            rule_result.passed = False

    def _handle_deny(
        self,
        effect: dict,
        claim: Claim,
        rule_result: RuleResult,
        global_computed: Dict[str, Any],
    ) -> None:
        """
        直接拒绝，value 作为拒绝原因文本。
        """
        message: str = effect.get("value", "该申请不符合报销政策，已被拒绝。")
        violation = Violation(
            rule_id=rule_result.rule_id,
            field=effect["field"],
            action="deny",
            message=message,
            actual_value=None,
            expected_value=None,
            severity="reject",
        )
        rule_result.violations.append(violation)
        rule_result.passed = False

    def _handle_same_as(
        self,
        effect: dict,
        claim: Claim,
        rule_result: RuleResult,
        global_computed: Dict[str, Any],
    ) -> None:
        """
        字段引用赋值（same_as 是 set + field_ref 的语义糖）。
        """
        field: str = effect["field"]
        ref_field: str = effect["value"]
        ref_value = claim.get(ref_field) or global_computed.get(ref_field)
        rule_result.computed[field] = ref_value
        global_computed[field] = ref_value

    def _handle_append(
        self,
        effect: dict,
        claim: Claim,
        rule_result: RuleResult,
        global_computed: Dict[str, Any],
    ) -> None:
        """向列表字段追加一个值"""
        field: str = effect["field"]
        value: Any = effect["value"]
        existing = global_computed.get(field, [])
        if not isinstance(existing, list):
            existing = [existing]
        existing.append(value)
        rule_result.computed.setdefault(field, []).append(value)
        global_computed[field] = existing

    def _handle_lookup_standard(
        self,
        effect: dict,
        claim: Claim,
        rule_result: RuleResult,
        global_computed: Dict[str, Any],
    ) -> None:
        """
        住宿费标准查表。
        从 claim 中读取 destination_region / destination_city / employee_level / trip_month，
        查询 YAML 标准表，将结果写入 effect["field"]（通常为 standard_accommodation_fee）。

        effect 格式：
        {
            "field": "standard_accommodation_fee",
            "action": "lookup_standard",
            "standard_type": "accommodation",
            "region_field": "destination_region",   // 可选，默认 destination_region
            "city_field": "destination_city",        // 可选，默认 destination_city
            "level_field": "employee_level",         // 可选，默认 employee_level
            "month_field": "trip_month"               // 可选，默认 trip_month
        }
        """
        field: str = effect["field"]
        region_field: str = effect.get("region_field", "destination_region")
        city_field: str = effect.get("city_field", "destination_city")
        level_field: str = effect.get("level_field", "employee_level")
        month_field: str = effect.get("month_field", "trip_month")

        region: Optional[str] = claim.get(region_field) or global_computed.get(region_field)
        city: Optional[str] = claim.get(city_field) or global_computed.get(city_field)
        employee_level: Optional[str] = claim.get(level_field) or global_computed.get(level_field)
        trip_month: Optional[int] = claim.get(month_field) or global_computed.get(month_field)

        # 参数缺失检查
        missing = []
        if not region:
            missing.append(region_field)
        if not city:
            missing.append(city_field)
        if not employee_level:
            missing.append(level_field)
        if not trip_month:
            missing.append(month_field)

        if missing:
            rule_result.computed[f"_warn_{field}"] = f"住宿费查表缺少字段：{missing}，跳过查表"
            return

        standard = self._accommodation_loader.get_standard(
            region=region,
            city=city,
            employee_level=employee_level,
            month=int(trip_month),
        )

        if standard is None:
            rule_result.computed[f"_warn_{field}"] = (
                f"未找到 {region}/{city} 的住宿费标准，请人工核查"
            )
            return

        rule_result.computed[field] = standard
        global_computed[field] = standard

    # ── 工具方法 ──────────────────────────────────────────────

    def _resolve_value(
        self,
        value: Any,
        value_type: str,
        claim: Claim,
        global_computed: Dict[str, Any],
        rule_result: RuleResult,
    ) -> Any:
        """根据 value_type 解析 value"""
        if value_type == "constant":
            return value
        if value_type == "field_ref":
            # 先从 claim 取，再从 global_computed 取
            resolved = claim.get(str(value))
            if resolved is None:
                resolved = global_computed.get(str(value))
            return resolved
        if value_type == "expression":
            ctx = {**claim.data, **global_computed}
            try:
                return self._expr.evaluate(str(value), ctx)
            except ValueError as e:
                rule_result.computed["_error"] = str(e)
                return None
        # 未知 value_type，直接返回原值
        return value

    @staticmethod
    def _render_message(template: str, **kwargs) -> str:
        """替换消息模板中的占位符，如 {actual_value}、{max_value}"""
        try:
            return template.format(**kwargs)
        except KeyError:
            return template

    # ── action → handler 映射表 ───────────────────────────────
    _HANDLERS = {
        "max_allowed": _handle_max_allowed,
        "set": _handle_set,
        "calculate": _handle_calculate,
        "require": _handle_require,
        "deny": _handle_deny,
        "same_as": _handle_same_as,
        "append": _handle_append,
        "lookup_standard": _handle_lookup_standard,
    }
