"""
trip_llm_analyzer.py
────────────────────
LLM 行程闭环智能分析模块。

接收结构化的票据行程数据，调用大语言模型进行闭环检测与合理性判断，返回：
  - 闭环判断结论（是/否）
  - 闭环判断理由
  - 地理逻辑验证
  - 时间顺序验证
  - 发现的问题列表
  - 改进建议

输入字段贴近实际票据信息：出发地、目的地、交通工具类型、出发时间。

使用 .env 中的 LLM_API_KEY / LLM_BASE_URL / LLM_MODEL 配置。
"""

import json
import urllib.request
import urllib.error
from pathlib import Path

# ── 读取 .env 配置 ────────────────────────────────────────────

def _load_env():
    env_path = Path(__file__).parent / ".env"
    config = {}
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                config[k.strip()] = v.strip()
    return config

_ENV = _load_env()

LLM_API_KEY  = _ENV.get("LLM_API_KEY", "")
LLM_BASE_URL = _ENV.get("LLM_BASE_URL", "https://api.siliconflow.cn/v1/chat/completions")
LLM_MODEL    = _ENV.get("LLM_MODEL", "Qwen/Qwen3-8B")

# ── Prompt 模板 ───────────────────────────────────────────────

_SYSTEM_PROMPT = """你是一名专业的财务审核助手，负责对出差行程进行闭环合理性审核。

你将收到一组从票据（火车票、机票、汽车票等）中提取的行程段数据，每段包含：
- 出发地、目的地
- 交通工具类型
- 出发时间

请从以下三个维度进行分析，并给出明确的闭环判断：

1. **闭环判断**：行程段序列的终点是否回到起点，形成完整闭环
2. **地理逻辑验证**：城市间的行程路径是否合理连贯，有无明显绕路或路径断裂
3. **时间顺序验证**：各段行程的出发时间是否按时间顺序排列，有无时间冲突

**输出要求**：
- 必须以 JSON 格式输出，不要包含任何 markdown 代码块标记
- 闭环判断必须明确给出 true 或 false
- 分析理由要具体，直接指出问题所在
- issues 只列出实际存在的问题，无问题则为空数组

**输出 JSON schema**：
{
  "is_closed_loop": <true | false，行程是否形成闭环>,
  "conclusion": <string，一句话闭环判断结论，如"行程形成完整闭环：北京→上海→北京">,
  "geo_logic": <string，地理逻辑验证说明>,
  "time_logic": <string，时间顺序验证说明>,
  "issues": [<string，发现的具体问题，无则为空数组>],
  "suggestions": [<string，改进建议，无则为空数组>]
}"""


def _build_user_prompt(trip_data: dict, rule_result: dict) -> str:
    """构建发送给 LLM 的用户消息"""
    segments = trip_data.get("segments", [])

    transport_label = {
        "train": "火车", "plane": "飞机", "bus": "汽车/大巴",
        "car": "自驾", "ship": "轮船", "other": "其他",
    }

    seg_lines = []
    for i, seg in enumerate(segments, 1):
        transport = transport_label.get(seg.get("transport_type", ""), seg.get("transport_type", "未知"))
        seg_lines.append(
            f"  第{i}段：{seg.get('from_city', '')} → {seg.get('to_city', '')}，"
            f"交通工具：{transport}，出发时间：{seg.get('departure_time', '未知')}"
        )

    rule_closed = rule_result.get("is_closed_loop")
    rule_issues = rule_result.get("issues", [])
    rule_summary = (
        f"规则引擎检测到 {len(rule_issues)} 个问题：" + "；".join(rule_issues)
        if rule_issues
        else "规则引擎未检测到结构性问题"
    )

    return f"""请对以下出差行程进行闭环合理性审核：

**行程段列表（共 {len(segments)} 段）**
{chr(10).join(seg_lines)}

**规则引擎基础检测结果**
- 闭环检测：{"已闭环" if rule_closed else "未闭环"}
- {rule_summary}

请根据以上信息，按照要求的 JSON 格式输出闭环分析结果。"""


# ── LLM 调用 ─────────────────────────────────────────────────

def _call_llm(user_message: str, timeout: int = 30) -> str:
    """调用 LLM API，返回模型输出的原始文本"""
    if not LLM_API_KEY:
        raise ValueError("未配置 LLM_API_KEY，请在 .env 文件中设置")

    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user",   "content": user_message},
        ],
        "temperature": 0.2,
        "max_tokens": 512,
        # Qwen3 系列：关闭思考模式，直接输出 JSON
        "extra_body": {"enable_thinking": False},
    }

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        LLM_BASE_URL,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {LLM_API_KEY}",
        },
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = json.loads(resp.read().decode("utf-8"))

    return body["choices"][0]["message"]["content"]


def _parse_llm_output(raw: str) -> dict:
    """解析 LLM 输出，提取 JSON 内容"""
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        text = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

    start = text.find("{")
    end   = text.rfind("}") + 1
    if start == -1 or end == 0:
        raise ValueError(f"LLM 输出中未找到有效 JSON：{raw[:200]}")

    return json.loads(text[start:end])


# ── 公开接口 ──────────────────────────────────────────────────

def analyze_trip_with_llm(
    trip_data: dict,
    rule_result: dict,
    timeout: int = 30,
) -> dict:
    """
    使用 LLM 对行程进行闭环智能分析。

    参数：
        trip_data    - 前端传入的行程数据，segments 字段包含：
                       from_city / to_city / transport_type / departure_time
        rule_result  - 规则引擎已计算的基础分析结果
        timeout      - LLM 请求超时秒数

    返回：
        {
            "is_closed_loop": bool,   # LLM 判断是否闭环
            "conclusion": str,        # 一句话结论
            "geo_logic": str,         # 地理逻辑说明
            "time_logic": str,        # 时间顺序说明
            "issues": [...],          # 发现的问题
            "suggestions": [...],     # 改进建议
            "model": str,             # 使用的模型
            "error": str | None,      # 失败时有此字段
        }
    """
    try:
        user_msg = _build_user_prompt(trip_data, rule_result)
        raw = _call_llm(user_msg, timeout=timeout)
        result = _parse_llm_output(raw)

        result["model"] = LLM_MODEL
        result["error"] = None

        # 字段兜底
        result.setdefault("is_closed_loop", False)
        result.setdefault("conclusion", "分析完成")
        result.setdefault("geo_logic", "")
        result.setdefault("time_logic", "")
        result.setdefault("issues", [])
        result.setdefault("suggestions", [])

        return result

    except urllib.error.URLError as e:
        return _error_result(f"网络请求失败：{e.reason}")
    except urllib.error.HTTPError as e:
        return _error_result(f"API 请求失败（HTTP {e.code}）：{e.read().decode('utf-8', errors='replace')[:200]}")
    except json.JSONDecodeError as e:
        return _error_result(f"LLM 输出解析失败：{e}")
    except Exception as e:
        return _error_result(str(e))


def _error_result(msg: str) -> dict:
    return {
        "is_closed_loop": None,
        "conclusion": "分析失败",
        "geo_logic": "",
        "time_logic": "",
        "issues": [],
        "suggestions": [],
        "model": LLM_MODEL,
        "error": msg,
    }
