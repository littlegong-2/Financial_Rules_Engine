"""
规则引擎核心：加载 IR 规则，执行条件匹配与 effect 处理，返回结构化结果。
"""
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from .condition_evaluator import compile_condition
from .effect_executor import EffectExecutor
from .enum_registry import EnumRegistry, default_registry
from .expression_evaluator import ExpressionEvaluator, default_evaluator
from .models import Claim, EngineResult, RuleResult, Violation

logger = logging.getLogger(__name__)


class RuleEngine:
    """
    财务审核规则引擎。

    使用方式：
        engine = RuleEngine("path/to/rules.json")
        result = engine.evaluate({"expense_type": "transport_intercity", ...})
        print(result.to_dict())

    支持的 IR action 类型：
        max_allowed / set / calculate / require / deny / same_as / append
    """

    def __init__(
        self,
        rules_source: Union[str, Path, List[dict]],
        enum_registry: Optional[EnumRegistry] = None,
        expr_evaluator: Optional[ExpressionEvaluator] = None,
        debug: bool = False,
    ):
        """
        :param rules_source: IR 规则文件路径（str/Path）或已解析的规则列表
        :param enum_registry: 自定义枚举注册表，默认使用内置注册表
        :param expr_evaluator: 自定义表达式求值器，默认使用内置求值器
        :param debug: 是否输出详细调试日志
        """
        self._debug = debug
        self._enums = enum_registry or default_registry
        self._executor = EffectExecutor(
            enum_registry=self._enums,
            expr_evaluator=expr_evaluator or default_evaluator,
        )

        # 加载规则
        if isinstance(rules_source, (str, Path)):
            self._raw_rules = self._load_json(rules_source)
        else:
            self._raw_rules = rules_source

        # 编译条件谓词（预编译，避免每次执行重复解析）
        self._compiled: List[dict] = self._compile_rules(self._raw_rules)

        logger.info("规则引擎初始化完成，共加载 %d 条规则", len(self._compiled))

    # ── 公共 API ──────────────────────────────────────────────

    def evaluate(self, claim_data: Union[Dict[str, Any], Claim]) -> EngineResult:
        """
        执行规则引擎，返回 EngineResult。

        :param claim_data: 报销申请数据（dict 或 Claim 对象）
        """
        claim = claim_data if isinstance(claim_data, Claim) else Claim(claim_data)
        logs: List[str] = []
        global_computed: Dict[str, Any] = {}

        expense_type = claim.get("expense_type")
        self._log(logs, f"开始审核，expense_type={expense_type!r}")

        # ── Step 1：过滤出当前费用类型的规则 ──────────────────
        applicable = [
            r for r in self._compiled
            if r["ir"]["expense_type"] == expense_type
        ]
        self._log(logs, f"适用规则数：{len(applicable)}")

        if not applicable:
            return EngineResult(
                passed=False,
                summary="未找到适用的报销政策，请转人工审核。",
                logs=logs,
            )

        # ── Step 2：条件匹配 ───────────────────────────────────
        matched: List[dict] = []
        for compiled_rule in applicable:
            predicate = compiled_rule["_predicate"]
            if predicate(claim):
                matched.append(compiled_rule)
                self._log(logs, f"命中规则: {compiled_rule['ir']['rule_id']}")
            else:
                self._log(logs, f"未命中: {compiled_rule['ir']['rule_id']}")

        if not matched:
            return EngineResult(
                passed=False,
                summary="未找到匹配的报销政策（所有条件均不满足），请转人工审核。",
                logs=logs,
            )

        # ── Step 3：优先级排序（高优先级先执行）────────────────
        matched.sort(key=lambda r: r["ir"].get("priority", 0), reverse=True)

        # ── Step 4：冲突解决 ───────────────────────────────────
        # 策略：若存在 exception 规则（priority=20），它会覆盖对应的 default 规则。
        # 具体做法：找出所有 exception 规则声明的 exception_of 列表，
        # 将被覆盖的 default 规则从执行列表中移除。
        overridden_ids = set()
        for r in matched:
            exception_of = r["ir"].get("exception_of") or []
            overridden_ids.update(exception_of)

        to_execute = [
            r for r in matched
            if r["ir"]["rule_id"] not in overridden_ids
        ]
        self._log(
            logs,
            f"冲突解决后执行规则数：{len(to_execute)}（跳过被覆盖规则：{overridden_ids}）",
        )

        # ── Step 5：执行 effects ───────────────────────────────
        applied_rules: List[RuleResult] = []
        all_violations: List[Violation] = []

        for compiled_rule in to_execute:
            ir = compiled_rule["ir"]
            rule_result = RuleResult(
                rule_id=ir["rule_id"],
                rule_type=ir.get("rule_type", "default"),
                priority=ir.get("priority", 0),
                source_text=ir.get("source_text", ""),
                matched=True,
                passed=True,
            )

            self._log(logs, f"执行规则 [{ir['rule_id']}]：{ir.get('source_text', '')}")

            self._executor.execute(
                effects=ir["effects"],
                claim=claim,
                rule_result=rule_result,
                global_computed=global_computed,
            )

            applied_rules.append(rule_result)
            all_violations.extend(rule_result.violations)

            for v in rule_result.violations:
                self._log(logs, f"  ⚠ 违规 [{v.severity}] {v.field}: {v.message}")

        # ── Step 6：汇总结果 ───────────────────────────────────
        reject_violations = [v for v in all_violations if v.severity == "reject"]
        passed = len(reject_violations) == 0

        if passed:
            summary = "审核通过。"
            if global_computed:
                summary += " 计算结果：" + "；".join(
                    f"{k}={v}" for k, v in global_computed.items()
                    if not k.startswith("_")
                )
        else:
            reasons = "；".join(v.message for v in reject_violations)
            summary = f"审核驳回：{reasons}"

        self._log(logs, f"审核完成，结果：{'通过' if passed else '驳回'}")

        return EngineResult(
            passed=passed,
            summary=summary,
            applied_rules=applied_rules,
            violations=all_violations,
            computed=global_computed,
            logs=logs,
        )

    def reload_rules(self, rules_source: Union[str, Path, List[dict]]) -> None:
        """热重载规则，无需重启引擎"""
        if isinstance(rules_source, (str, Path)):
            self._raw_rules = self._load_json(rules_source)
        else:
            self._raw_rules = rules_source
        self._compiled = self._compile_rules(self._raw_rules)
        logger.info("规则已重载，共 %d 条", len(self._compiled))

    # ── 内部方法 ──────────────────────────────────────────────

    @staticmethod
    def _load_json(path: Union[str, Path]) -> List[dict]:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    @staticmethod
    def _compile_rules(raw_rules: List[dict]) -> List[dict]:
        """预编译条件谓词，返回带 _predicate 字段的规则列表"""
        compiled = []
        for item in raw_rules:
            ir = item["ir"]
            predicate = compile_condition(ir["conditions"])
            compiled.append({**item, "_predicate": predicate})
        return compiled

    def _log(self, logs: List[str], msg: str) -> None:
        logs.append(msg)
        if self._debug:
            logger.debug(msg)
