"""
财务审核规则引擎 · Flask API 服务

启动方式（在 invoice2table/ 根目录下）：
    python3 -m nl2IR.api

    接口：
    POST /api/evaluate          → 执行规则引擎审核
    POST /api/trip/analyze      → 行程分析（闭环检测 + 天数计算 + 费用估算）
    POST /api/trip/llm-analyze  → LLM 智能行程分析（合理性评估 + 风险识别）
    GET  /api/enums             → 获取所有枚举定义（供前端下拉选项使用）
    GET  /api/health            → 健康检查
"""
import json
import os
import re
import sys
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

import requests as req_lib
from dotenv import load_dotenv
load_dotenv()

# 将项目根目录加入 sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    from flask import Flask, request, jsonify
    from flask_cors import CORS
except ImportError:
    print("请先安装依赖：pip install flask flask-cors")
    sys.exit(1)

from nl2IR.rule_engine import RuleEngine
from nl2IR.rule_engine.enum_registry import default_registry
from nl2IR.rule_engine.accommodation_standard import get_default_loader
from nl2IR.trip_llm_analyzer import analyze_trip_with_llm

# ── 初始化 ────────────────────────────────────────────────────

FRONTEND_DIR = Path(__file__).parent / "frontend"
app = Flask(__name__, static_folder=str(FRONTEND_DIR), static_url_path="")
CORS(app)  # 允许跨域，方便前端本地开发

RULES_PATH = Path(__file__).parent / "dataset/raw/pku_domestic_travel_policy.json"
engine = RuleEngine(RULES_PATH, debug=False)

print(f"✅ 规则引擎已启动，共加载 {len(engine._compiled)} 条规则")


# ── 接口定义 ──────────────────────────────────────────────────

@app.route("/")
def index():
    """返回前端首页"""
    return app.send_static_file("index.html")


@app.route("/rules")
def rules_viewer():
    """返回规则库可视化页面"""
    return app.send_static_file("rules_viewer.html")


@app.route("/api/rules", methods=["GET"])
def get_rules():
    """返回完整规则库 JSON 数据，供规则库可视化页面使用"""
    try:
        with open(RULES_PATH, encoding="utf-8") as f:
            rules = json.load(f)
        return jsonify(rules)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── 规则更新相关接口 ──────────────────────────────────────────

# 暂存待审核的规则修改（内存中，不持久化）
_pending_update: dict = {}


@app.route("/api/rules/nl2ir-update", methods=["POST"])
def nl2ir_update():
    """
    第一步：财务人员输入自然语言描述，大模型将其转换为对规则库的修改建议（不保存）。

    请求体（JSON）：
    {
        "instruction": "将一类人员乘坐飞机的最高等级改为公务舱",
        "rule_id": "TRANS_001"   // 可选，指定要修改的规则 ID
    }

    响应体（JSON）：
    {
        "session_id": "xxx",          // 本次修改会话 ID，确认时需要传回
        "original_rule": {...},       // 原始规则 JSON
        "proposed_rule": {...},       // 修改后的规则 JSON
        "nl_explanation": "...",      // 大模型对修改后规则的自然语言解释（供审核人员阅读）
        "diff_summary": "..."         // 修改摘要
    }
    """
    try:
        body = request.get_json(force=True)
        if not body:
            return jsonify({"error": "请求体不能为空"}), 400

        instruction = body.get("instruction", "").strip()
        rule_id = body.get("rule_id", "").strip()

        if not instruction:
            return jsonify({"error": "instruction 不能为空"}), 400

        # 读取当前规则库
        with open(RULES_PATH, encoding="utf-8") as f:
            all_rules = json.load(f)

        # 找到目标规则（如果指定了 rule_id）
        original_rule = None
        if rule_id:
            for item in all_rules:
                if item.get("ir", {}).get("rule_id") == rule_id:
                    original_rule = item
                    break
            if not original_rule:
                return jsonify({"error": f"未找到 rule_id 为 {rule_id} 的规则"}), 404

        # 构造 Prompt：让大模型根据自然语言指令修改规则
        if original_rule:
            prompt = f"""你是差旅费报销规则库的维护专家。请根据财务人员的修改指令，对指定的规则进行修改。

## 修改指令
{instruction}

## 当前规则（JSON格式）
```json
{json.dumps(original_rule, ensure_ascii=False, indent=2)}
```

## 要求
1. 严格按照修改指令修改规则，不要改动无关字段；
2. 保持 JSON 结构完整，所有字段名称不变；
3. 只输出修改后的完整规则 JSON，不要有任何额外说明；
4. 输出必须是合法的 JSON，可以直接被 json.loads() 解析。

请直接输出修改后的规则 JSON："""
        else:
            # 没有指定 rule_id，让大模型根据指令修改整个规则库
            prompt = f"""你是差旅费报销规则库的维护专家。请根据财务人员的修改指令，对规则库进行修改。

## 修改指令
{instruction}

## 当前完整规则库（JSON格式）
```json
{json.dumps(all_rules, ensure_ascii=False, indent=2)}
```

## 要求
1. 严格按照修改指令修改相关规则，不要改动无关规则；
2. 保持 JSON 结构完整，所有字段名称不变；
3. 只输出修改后的完整规则库 JSON 数组，不要有任何额外说明；
4. 输出必须是合法的 JSON 数组，可以直接被 json.loads() 解析。

请直接输出修改后的规则库 JSON："""

        # 调用大模型
        api_key = os.getenv("LLM_API_KEY")
        base_url = os.getenv("LLM_BASE_URL")
        model = os.getenv("LLM_MODEL", "glm-4-plus")

        if not api_key or not base_url:
            return jsonify({"error": "未配置大模型 API（LLM_API_KEY / LLM_BASE_URL）"}), 500

        llm_resp = req_lib.post(
            url=base_url,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.1,
                "max_tokens": 4096,
            },
            timeout=60,
        )
        llm_resp.raise_for_status()
        raw_output = llm_resp.json()["choices"][0]["message"]["content"].strip()

        # 提取 JSON（大模型可能包裹在 ```json ... ``` 中）
        import re
        json_match = re.search(r"```(?:json)?\s*([\s\S]+?)\s*```", raw_output)
        json_str = json_match.group(1) if json_match else raw_output
        proposed = json.loads(json_str)

        # 确定修改后的规则和原始规则
        if original_rule:
            proposed_rule = proposed
            new_all_rules = [proposed if item.get("ir", {}).get("rule_id") == rule_id else item for item in all_rules]
        else:
            proposed_rule = proposed
            new_all_rules = proposed

        # 生成自然语言解释（让大模型解释修改后的规则）
        explain_target = proposed_rule if original_rule else proposed_rule
        explain_prompt = f"""你是企业财务报销规则解读专家。请将以下修改后的差旅费报销规则，用财务人员易理解的自然语言进行解释，用于审核人员验证修改是否符合预期。

## 修改后的规则
```json
{json.dumps(explain_target, ensure_ascii=False, indent=2)}
```

## 要求
1. 语言通俗、正式，面向财务审核人员；
2. 清晰说明：适用人员范围、触发条件、报销限额/等级；
3. 如有特例规则，需特别标注；
4. 直接输出自然语言解释，无需开场白。"""

        explain_resp = req_lib.post(
            url=base_url,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
            json={
                "model": model,
                "messages": [{"role": "user", "content": explain_prompt}],
                "temperature": 0.1,
                "max_tokens": 1024,
            },
            timeout=60,
        )
        explain_resp.raise_for_status()
        nl_explanation = explain_resp.json()["choices"][0]["message"]["content"].strip()

        # 生成修改摘要
        diff_summary = _build_diff_summary(original_rule, proposed_rule if original_rule else None, instruction)

        # 暂存到内存（等待审核确认）
        session_id = str(uuid.uuid4())
        _pending_update[session_id] = {
            "new_all_rules": new_all_rules,
            "instruction": instruction,
            "rule_id": rule_id,
        }

        return jsonify({
            "session_id": session_id,
            "original_rule": original_rule,
            "proposed_rule": proposed_rule if original_rule else None,
            "proposed_rules_count": len(new_all_rules) if isinstance(new_all_rules, list) else None,
            "nl_explanation": nl_explanation,
            "diff_summary": diff_summary,
        })

    except json.JSONDecodeError as e:
        return jsonify({"error": f"大模型返回的 JSON 格式有误：{e}"}), 500
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/rules/confirm-update", methods=["POST"])
def confirm_update():
    """
    第二步：审核人员确认修改，保存规则库并热重载规则引擎。

    请求体（JSON）：
    {
        "session_id": "xxx",   // nl2ir-update 返回的会话 ID
        "approved": true       // true=确认保存，false=拒绝（不做任何修改）
    }

    响应体（JSON）：
    {
        "success": true,
        "message": "规则已更新并重载",
        "rules_count": 39
    }
    """
    try:
        body = request.get_json(force=True)
        session_id = body.get("session_id", "")
        approved = body.get("approved", False)

        if session_id not in _pending_update:
            return jsonify({"error": "无效的 session_id，或会话已过期"}), 400

        pending = _pending_update.pop(session_id)

        if not approved:
            return jsonify({"success": True, "message": "已拒绝修改，规则库未发生变化"})

        # 保存新规则库到文件
        new_rules = pending["new_all_rules"]
        with open(RULES_PATH, "w", encoding="utf-8") as f:
            json.dump(new_rules, f, ensure_ascii=False, indent=2)

        # 热重载规则引擎
        engine.reload_rules(new_rules)

        # 同步刷新伙食补助标准和住宿费上浮系数（从更新后的规则库重新解析）
        global _MEAL_ALLOWANCE_STANDARDS, _MEAL_ALLOWANCE_DEFAULT, _LODGING_UPLIFT_RATIO
        _MEAL_ALLOWANCE_STANDARDS, _MEAL_ALLOWANCE_DEFAULT = _load_meal_allowance_from_rules(RULES_PATH)
        _LODGING_UPLIFT_RATIO = _load_lodging_uplift_from_rules(RULES_PATH)

        return jsonify({
            "success": True,
            "message": f"规则已更新并重载，共 {len(engine._compiled)} 条规则",
            "rules_count": len(engine._compiled),
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


def _build_diff_summary(original: dict, proposed: dict, instruction: str) -> str:
    """生成简单的修改摘要文本"""
    if not original or not proposed:
        return f"根据指令「{instruction}」对规则库进行了修改"
    orig_ir = original.get("ir", {})
    prop_ir = proposed.get("ir", {})
    changes = []
    for key in set(list(orig_ir.keys()) + list(prop_ir.keys())):
        if orig_ir.get(key) != prop_ir.get(key):
            changes.append(f"字段 `{key}` 发生变化")
    if changes:
        return f"根据指令「{instruction}」，{'; '.join(changes)}"
    return f"根据指令「{instruction}」进行了修改（结构未变化）"


@app.route("/api/health", methods=["GET"])
def health():
    """健康检查"""
    return jsonify({"status": "ok", "rules_count": len(engine._compiled)})


@app.route("/api/enums", methods=["GET"])
def get_enums():
    """
    返回所有枚举定义，供前端下拉选项使用。
    格式：{ "enum_name": ["value1", "value2", ...] }（按等级从低到高）
    """
    result = {}
    enum_names = [
        "transport_class_airplane",
        "transport_class_high_speed_train",
        "transport_class_train",
        "transport_class_soft_train",
        "transport_class_ship",
        "employee_level",
    ]
    for name in enum_names:
        values = default_registry.list_values(name)
        if values:
            result[name] = values
    return jsonify(result)


@app.route("/api/evaluate", methods=["POST"])
def evaluate():
    """
    执行规则引擎审核。

    请求体（JSON）：
    {
        "expense_type": "transport_intercity" | "lodging" | "meal_allowance",
        "employee_level": "class_1" | "class_2" | "class_3",
        "business_type": "teaching_research" | "other",
        ... （其他字段根据 expense_type 不同而不同）
    }

    响应体（JSON）：
    {
        "passed": true/false,
        "summary": "审核通过。",
        "violations": [...],
        "computed": {...},
        "applied_rules": [...],
        "logs": [...]
    }
    """
    try:
        claim_data = request.get_json(force=True)
        if not claim_data:
            return jsonify({"error": "请求体不能为空"}), 400

        # 处理嵌套的 invoice_data（前端可能以扁平字段传入）
        claim_data = _normalize_claim(claim_data)

        result = engine.evaluate(claim_data)
        return jsonify(result.to_dict())

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── 数据规范化 ────────────────────────────────────────────────

def _normalize_claim(data: dict) -> dict:
    """
    将前端传入的扁平字段规范化为引擎期望的格式。
    例如：invoice_stay_days → invoice_data.stay_days
    """
    result = dict(data)

    # 处理住宿费发票字段（前端以 invoice_* 前缀传入）
    invoice_keys = {
        "invoice_stay_days": "stay_days",
        "invoice_person_count": "person_count_or_room_count",
        "invoice_unit_price": "unit_price",
    }
    invoice_data = {}
    for flat_key, nested_key in invoice_keys.items():
        if flat_key in result:
            val = result.pop(flat_key)
            if val is not None and val != "":
                try:
                    invoice_data[nested_key] = float(val)
                except (ValueError, TypeError):
                    invoice_data[nested_key] = val

    if invoice_data:
        result["invoice_data"] = invoice_data

    # 类型转换
    for key in ["trip_days", "trip_month", "companion_count", "actual_expense"]:
        if key in result and result[key] is not None and result[key] != "":
            try:
                result[key] = int(result[key])
            except (ValueError, TypeError):
                pass

    # 布尔值转换
    for key in ["hotel_designated_by_organizer", "meal_provided_by_external_org"]:
        if key in result:
            val = result[key]
            if isinstance(val, str):
                result[key] = val.lower() in ("true", "1", "yes")

    # 移除空字符串字段
    result = {k: v for k, v in result.items() if v != "" and v is not None}

    return result


# ── 启动 ──────────────────────────────────────────────────────

# ── 行程分析接口 ──────────────────────────────────────────────

# 伙食补助标准（元/天）—— 从规则库 JSON 动态解析，不再硬编码
def _load_meal_allowance_from_rules(rules_path: Path) -> tuple:
    """
    从规则库 JSON 中解析伙食补助标准。
    返回 (province_rates: dict, default_rate: int)
      - province_rates: {省份英文名: 每日补助金额}
      - default_rate:   普通地区默认金额
    """
    try:
        data = json.loads(rules_path.read_text(encoding="utf-8"))
        rules = data if isinstance(data, list) else data.get("rules", [])
    except Exception:
        return {}, 100

    province_rates = {}
    default_rate = 100

    for item in rules:
        ir = item.get("ir") or item  # 兼容有无 ir 包装层
        if ir.get("expense_type") != "meal_allowance":
            continue
        # 找 meal_allowance_per_day 的 set effect
        rate = None
        for eff in ir.get("effects", []):
            if eff.get("field") == "meal_allowance_per_day" and eff.get("action") == "set":
                rate = eff.get("value")
                break
        if rate is None:
            continue
        # 找条件中的 destination_province in [...]
        conditions = ir.get("conditions", {})
        items = conditions.get("items", [])
        province_in = None
        is_default = True
        for cond in items:
            if cond.get("field") == "destination_province":
                if cond.get("operator") == "in":
                    province_in = cond.get("value", [])
                    is_default = False
                elif cond.get("operator") == "not_in":
                    is_default = True
        if is_default:
            default_rate = int(rate)
        elif province_in:
            for prov in province_in:
                province_rates[prov] = int(rate)

    return province_rates, default_rate


_MEAL_ALLOWANCE_STANDARDS, _MEAL_ALLOWANCE_DEFAULT = _load_meal_allowance_from_rules(RULES_PATH)
print(f"🍱 伙食补助标准已加载：特殊地区 {_MEAL_ALLOWANCE_STANDARDS}，普通地区 {_MEAL_ALLOWANCE_DEFAULT} 元/天")


def _load_lodging_uplift_from_rules(rules_path: Path) -> float:
    """
    从规则库 JSON 中解析教学科研业务住宿费上浮系数。
    查找 expense_type=lodging、conditions 含 business_type=teaching_research 的规则，
    提取 calculate effect 中的乘数（如 "1.5 * standard_accommodation_fee" → 1.5）。
    未找到时返回默认值 1.0（不上浮）。
    """
    try:
        data = json.loads(rules_path.read_text(encoding="utf-8"))
        rules = data if isinstance(data, list) else data.get("rules", [])
    except Exception:
        return 1.0

    for item in rules:
        ir = item.get("ir") or item
        if ir.get("expense_type") != "lodging":
            continue
        # 检查条件中是否包含 business_type == teaching_research
        conditions = ir.get("conditions", {})
        has_teaching = any(
            c.get("field") == "business_type" and c.get("value") == "teaching_research"
            for c in conditions.get("items", [])
        )
        if not has_teaching:
            continue
        # 找 calculate effect，提取乘数
        for eff in ir.get("effects", []):
            if eff.get("action") == "calculate":
                expr = eff.get("value", "")
                # 匹配形如 "1.5 * standard_accommodation_fee" 或 "1.8 * ..."
                m = re.match(r"^([\d.]+)\s*\*", expr)
                if m:
                    return float(m.group(1))
    return 1.0


_LODGING_UPLIFT_RATIO = _load_lodging_uplift_from_rules(RULES_PATH)
print(f"🏨 住宿费上浮系数已加载：教学科研业务 × {_LODGING_UPLIFT_RATIO}")


def _parse_date(date_str: str) -> date:
    """解析日期字符串，支持 YYYY-MM-DD 格式"""
    try:
        return datetime.strptime(date_str.strip(), "%Y-%m-%d").date()
    except ValueError:
        raise ValueError(f"日期格式错误：{date_str}，请使用 YYYY-MM-DD 格式")


def _analyze_trip(segments: list, employee_level: str, business_type: str) -> dict:
    """
    分析行程列表，返回：
    - is_closed_loop: 是否形成闭环（终点 == 起点）
    - is_reasonable: 是否合理（日期连续、无重叠、无逆序）
    - issues: 问题列表
    - trip_days: 出差总天数
    - nights: 住宿晚数（按目的地分组）
    - meal_estimate: 伙食补助估算
    - lodging_estimate: 住宿费估算（按目的地分组）
    - timeline: 行程时间线（用于前端展示）
    """
    issues = []
    timeline = []

    if not segments:
        return {"is_closed_loop": False, "is_reasonable": False,
                "issues": ["行程为空"], "trip_days": 0, "nights": 0,
                "meal_estimate": None, "lodging_estimate": None, "timeline": []}

    # ── 解析并排序行程段 ──────────────────────────────────────
    parsed = []
    for i, seg in enumerate(segments):
        try:
            dep_date = _parse_date(seg.get("departure_date", ""))
            arr_date = _parse_date(seg.get("arrival_date", ""))
        except ValueError as e:
            issues.append(str(e))
            continue

        if arr_date < dep_date:
            issues.append(f"第 {i+1} 段：到达日期早于出发日期（{dep_date} → {arr_date}）")
            continue

        parsed.append({
            "index": i + 1,
            "from": seg.get("from_city", "").strip(),
            "to": seg.get("to_city", "").strip(),
            "departure_date": dep_date,
            "arrival_date": arr_date,
            "destination_region": seg.get("destination_region", "").strip(),
            "destination_city": seg.get("destination_city", "").strip(),
            "destination_province_en": seg.get("destination_province_en", "").strip(),
        })

    if not parsed:
        return {"is_closed_loop": False, "is_reasonable": False,
                "issues": issues or ["行程解析失败"], "trip_days": 0, "nights": 0,
                "meal_estimate": None, "lodging_estimate": None, "timeline": []}

    # 按出发日期排序
    parsed.sort(key=lambda x: x["departure_date"])

    # ── 连续性检查 ────────────────────────────────────────────
    for i in range(1, len(parsed)):
        prev = parsed[i - 1]
        curr = parsed[i]
        # 城市衔接检查
        if prev["to"] and curr["from"] and prev["to"] != curr["from"]:
            issues.append(
                f"第 {prev['index']} 段终点「{prev['to']}」与第 {curr['index']} 段起点「{curr['from']}」不衔接"
            )
        # 日期重叠检查
        if curr["departure_date"] < prev["arrival_date"]:
            issues.append(
                f"第 {prev['index']} 段（到达 {prev['arrival_date']}）与第 {curr['index']} 段（出发 {curr['departure_date']}）日期重叠"
            )

    # ── 闭环检查 ──────────────────────────────────────────────
    first_from = parsed[0]["from"]
    last_to = parsed[-1]["to"]
    is_closed_loop = bool(first_from and last_to and first_from == last_to)
    if not is_closed_loop:
        if first_from and last_to:
            issues.append(f"行程未形成闭环：出发地「{first_from}」≠ 最终返回地「{last_to}」")
        else:
            issues.append("行程未形成闭环：出发地或返回地信息缺失")

    # ── 计算出差天数 ──────────────────────────────────────────
    trip_start = parsed[0]["departure_date"]
    trip_end = parsed[-1]["arrival_date"]
    trip_days = (trip_end - trip_start).days + 1  # 含首尾两天

    # ── 按目的地统计住宿晚数 ──────────────────────────────────
    # 住宿晚数 = 在目的地停留的天数（到达当天到离开前一天）
    # 简化：每段行程在目的地的住宿晚数 = arrival_date 到下一段 departure_date 之间的天数
    lodging_by_dest = {}  # {(region, city, province_en): nights}
    for i, seg in enumerate(parsed):
        dest_key = (
            seg["destination_region"] or seg["to"],
            seg["destination_city"] or seg["to"],
            seg["destination_province_en"],
        )
        # 在目的地停留到下一段出发（或行程结束）
        if i + 1 < len(parsed):
            next_dep = parsed[i + 1]["departure_date"]
        else:
            next_dep = trip_end  # 最后一段：到达即返回，住宿0晚

        nights = (next_dep - seg["arrival_date"]).days
        if nights > 0:
            lodging_by_dest[dest_key] = lodging_by_dest.get(dest_key, 0) + nights

    total_nights = sum(lodging_by_dest.values())

    # ── 伙食补助估算 ──────────────────────────────────────────
    # 按各目的地天数加权计算
    meal_total = 0
    meal_details = []
    # 先按目的地分配天数（用住宿晚数近似）
    for (region, city, province_en), nights in lodging_by_dest.items():
        rate = _MEAL_ALLOWANCE_STANDARDS.get(province_en, _MEAL_ALLOWANCE_DEFAULT)
        subtotal = rate * nights
        meal_total += subtotal
        meal_details.append({
            "destination": city or region,
            "nights": nights,
            "rate_per_day": rate,
            "subtotal": subtotal,
        })
    # 出发/返回当天也算（trip_days - total_nights 天按出发地普通标准）
    transit_days = trip_days - total_nights
    if transit_days > 0:
        meal_total += transit_days * _MEAL_ALLOWANCE_DEFAULT

    # ── 住宿费估算 ────────────────────────────────────────────
    loader = get_default_loader()
    lodging_details = []
    lodging_total_standard = 0

    for (region, city, province_en), nights in lodging_by_dest.items():
        # 取该段行程的月份（用到达日期的月份）
        # 找到对应的 segment
        month = trip_start.month  # 默认用出发月份
        for seg in parsed:
            if (seg["destination_region"] or seg["to"]) == region:
                month = seg["arrival_date"].month
                break

        peak_info = loader.get_standard_with_peak_info(
            region=region,
            city=city or "全市",
            employee_level=employee_level or "class_3",
            month=month,
        )
        standard = peak_info["standard"]
        is_peak_season = peak_info["is_peak_season"]
        peak_period = peak_info["peak_period"]
        normal_standard = peak_info["normal_standard"]

        # 教学科研业务可上浮（比例从规则库动态读取）
        max_per_night = standard
        uplift_ratio = None
        uplift_note = None
        if standard and business_type == "teaching_research" and _LODGING_UPLIFT_RATIO != 1.0:
            max_per_night = round(standard * _LODGING_UPLIFT_RATIO)
            uplift_pct = round((_LODGING_UPLIFT_RATIO - 1) * 100)
            uplift_ratio = uplift_pct
            uplift_note = f"{standard} × {int(_LODGING_UPLIFT_RATIO * 100)}% = {max_per_night}"

        lodging_details.append({
            "destination": city or region,
            "nights": nights,
            "base_standard": standard,              # 原始标准（未上浮，旺季时为旺季标准）
            "normal_standard": normal_standard,     # 普通标准（非旺季时与 base_standard 相同）
            "is_peak_season": is_peak_season,       # 是否命中旺季
            "peak_period": peak_period,             # 旺季区间描述，如 "7-8月"
            "uplift_ratio": uplift_ratio,           # 上浮比例（%），无上浮则为 None
            "uplift_note": uplift_note,             # 上浮计算说明
            "max_per_night": max_per_night,         # 最终每晚上限
            "max_total": (max_per_night * nights) if max_per_night else None,
        })
        if max_per_night:
            lodging_total_standard += max_per_night * nights

    # ── 构建时间线 ────────────────────────────────────────────
    for seg in parsed:
        timeline.append({
            "index": seg["index"],
            "from": seg["from"],
            "to": seg["to"],
            "departure_date": seg["departure_date"].isoformat(),
            "arrival_date": seg["arrival_date"].isoformat(),
            "duration_days": (seg["arrival_date"] - seg["departure_date"]).days,
        })

    is_reasonable = len(issues) == 0 or (len(issues) == 1 and not is_closed_loop)

    return {
        "is_closed_loop": is_closed_loop,
        "is_reasonable": is_reasonable and not issues,
        "issues": issues,
        "trip_start": trip_start.isoformat(),
        "trip_end": trip_end.isoformat(),
        "trip_days": trip_days,
        "total_nights": total_nights,
        "meal_estimate": {
            "total": meal_total,
            "details": meal_details,
            "transit_days": transit_days,
            "transit_rate": _MEAL_ALLOWANCE_DEFAULT,
        },
        "lodging_estimate": {
            "total_max": lodging_total_standard,
            "details": lodging_details,
        },
        "timeline": timeline,
    }


@app.route("/api/trip/analyze", methods=["POST"])
def analyze_trip():
    """
    行程分析接口。

    请求体（JSON）：
    {
        "employee_level": "class_1" | "class_2" | "class_3",
        "business_type": "teaching_research" | "other",
        "segments": [
            {
                "from_city": "北京",
                "to_city": "上海",
                "departure_date": "2024-03-10",
                "arrival_date": "2024-03-10",
                "destination_region": "上海",
                "destination_city": "全市",
                "destination_province_en": "Shanghai"
            },
            ...
        ]
    }

    响应体（JSON）：
    {
        "is_closed_loop": true,
        "is_reasonable": true,
        "issues": [],
        "trip_start": "2024-03-10",
        "trip_end": "2024-03-13",
        "trip_days": 4,
        "total_nights": 3,
        "meal_estimate": { "total": 300, "details": [...] },
        "lodging_estimate": { "total_max": 2400, "details": [...] },
        "timeline": [...]
    }
    """
    try:
        body = request.get_json(force=True)
        if not body:
            return jsonify({"error": "请求体不能为空"}), 400

        segments = body.get("segments", [])
        employee_level = body.get("employee_level", "class_3")
        business_type = body.get("business_type", "other")

        if not segments:
            return jsonify({"error": "行程段（segments）不能为空"}), 400

        result = _analyze_trip(segments, employee_level, business_type)
        return jsonify(result)

    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/trip/llm-analyze", methods=["POST"])
def llm_analyze_trip():
    """
    LLM 智能行程分析接口。

    请求体（JSON）：与 /api/trip/analyze 相同，额外支持：
    {
        "timeout": 30,   # 可选，LLM 请求超时秒数，默认 30
        ...              # 其余字段同 /api/trip/analyze
    }

    响应体（JSON）：
    {
        "rule_result": { ...基础分析结果... },
        "llm_result": {
            "score": 85,
            "confidence": "high",
            "overall_assessment": "行程安排合理",
            "dimension_analysis": {
                "geography": "...",
                "time_arrangement": "...",
                "purpose_match": "...",
                "anomaly_patterns": "..."
            },
            "risk_flags": [...],
            "suggestions": [...],
            "llm_issues": [...],
            "model": "Qwen/Qwen3-8B",
            "error": null
        }
    }
    """
    try:
        body = request.get_json(force=True)
        if not body:
            return jsonify({"error": "请求体不能为空"}), 400

        segments = body.get("segments", [])
        employee_level = body.get("employee_level", "class_3")
        business_type = body.get("business_type", "other")
        timeout = int(body.get("timeout", 30))

        if not segments:
            return jsonify({"error": "行程段（segments）不能为空"}), 400

        # 先执行规则引擎基础分析
        rule_result = _analyze_trip(segments, employee_level, business_type)

        # 再调用 LLM 进行智能分析
        llm_result = analyze_trip_with_llm(
            trip_data=body,
            rule_result=rule_result,
            timeout=timeout,
        )

        return jsonify({
            "rule_result": rule_result,
            "llm_result": llm_result,
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ── 启动 ──────────────────────────────────────────────────────

if __name__ == "__main__":
    print("🚀 启动财务审核规则引擎 API 服务...")
    print("   地址：http://localhost:5001")
    print("   前端：用浏览器打开 nl2IR/frontend/index.html")
    app.run(host="0.0.0.0", port=5001, debug=True)
