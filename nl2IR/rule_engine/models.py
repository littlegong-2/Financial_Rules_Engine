"""
数据模型：定义规则引擎的输入/输出数据结构
"""
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional


@dataclass
class Claim:
    """
    报销申请单 —— 规则引擎的输入。
    data 字段存放所有业务字段，例如：
        {
            "expense_type": "transport_intercity",
            "employee_level": "class_2",
            "business_type": "teaching_research",
            "transport_type": "airplane",
            "transport_class": "business_class",
            "trip_days": 5,
            "standard_accommodation_fee": 500,
            ...
        }
    """
    data: Dict[str, Any]

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def __contains__(self, key: str) -> bool:
        return key in self.data


@dataclass
class Violation:
    """单条违规信息"""
    rule_id: str          # 触发违规的规则 ID
    field: str            # 违规字段
    action: str           # 触发违规的 action 类型
    message: str          # 面向用户的提示文本（已完成占位符替换）
    actual_value: Any     # 实际值
    expected_value: Any   # 期望值（上限/要求值）
    severity: str = "reject"   # "reject" | "warn"


@dataclass
class RuleResult:
    """单条规则的执行结果"""
    rule_id: str
    rule_type: str                          # default / exception / validation
    priority: int
    source_text: str
    matched: bool                           # 条件是否命中
    passed: bool                            # effect 校验是否通过
    violations: List[Violation] = field(default_factory=list)
    computed: Dict[str, Any] = field(default_factory=dict)   # 计算/赋值结果


@dataclass
class EngineResult:
    """
    规则引擎总执行结果
    passed=True  表示所有命中规则均通过
    passed=False 表示存在至少一条 reject 级别违规
    """
    passed: bool
    summary: str                                        # 一句话总结
    applied_rules: List[RuleResult] = field(default_factory=list)   # 所有命中并执行的规则
    violations: List[Violation] = field(default_factory=list)       # 汇总所有违规
    computed: Dict[str, Any] = field(default_factory=dict)          # 汇总所有计算结果
    logs: List[str] = field(default_factory=list)                   # 执行日志

    def to_dict(self) -> dict:
        """序列化为普通字典，方便 JSON 输出"""
        return {
            "passed": self.passed,
            "summary": self.summary,
            "applied_rules": [
                {
                    "rule_id": r.rule_id,
                    "rule_type": r.rule_type,
                    "priority": r.priority,
                    "source_text": r.source_text,
                    "passed": r.passed,
                    "computed": r.computed,
                    "violations": [
                        {
                            "rule_id": v.rule_id,
                            "field": v.field,
                            "action": v.action,
                            "message": v.message,
                            "actual_value": v.actual_value,
                            "expected_value": v.expected_value,
                            "severity": v.severity,
                        }
                        for v in r.violations
                    ],
                }
                for r in self.applied_rules
            ],
            "violations": [
                {
                    "rule_id": v.rule_id,
                    "field": v.field,
                    "message": v.message,
                    "severity": v.severity,
                }
                for v in self.violations
            ],
            "computed": self.computed,
            "logs": self.logs,
        }
