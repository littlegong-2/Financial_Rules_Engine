import json
import os
import requests
from collections import defaultdict
from dotenv import load_dotenv
from typing import Dict, List, Any

# 加载环境变量（避免硬编码密钥）
load_dotenv()

# ===================== 大模型配置（核心！根据你的大模型修改）=====================
class LLMConfig:
    """大模型配置类，统一管理API参数"""
    API_KEY = os.getenv("LLM_API_KEY")  # 从.env文件读取密钥，也可直接赋值
    BASE_URL = os.getenv("LLM_BASE_URL")  # 大模型API地址
    MODEL = os.getenv("LLM_MODEL", "glm-4-plus")  # 模型名称，如glm-4-plus/gpt-3.5-turbo/qwen-plus
    TEMPERATURE = 0.1  # 温度越低，生成结果越稳定（验证场景建议0.0-0.2）
    MAX_TOKENS = 2048  # 生成最大令牌数
    HEADERS = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}"
    }

# ===================== IR数据处理核心函数 =====================
def load_ir_data(ir_file_path: str) -> List[Dict[str, Any]]:
    """
    加载IR结构化数据（JSON文件）
    :param ir_file_path: IR数据的JSON文件路径
    :return: 解析后的IR数据列表
    """
    try:
        with open(ir_file_path, "r", encoding="utf-8") as f:
            ir_data = json.load(f)
        # 只保留有效IR数据（含ir字段的条目）
        valid_ir_data = [item for item in ir_data if "ir" in item and isinstance(item["ir"], dict)]
        print(f"成功加载IR数据，共{len(valid_ir_data)}条有效条目")
        return valid_ir_data
    except FileNotFoundError:
        raise FileNotFoundError(f"IR文件{ir_file_path}不存在，请检查路径")
    except json.JSONDecodeError:
        raise ValueError(f"IR文件{ir_file_path}不是合法的JSON格式")

def group_ir_by_expense_type(ir_data: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """
    按expense_type分组IR数据（核心需求：同类型一次性发给大模型）
    :param ir_data: 有效IR数据列表
    :return: 分组后的IR数据 {expense_type: [ir1, ir2, ...]}
    """
    grouped_ir = defaultdict(list)
    for item in ir_data:
        ir = item["ir"]
        expense_type = ir.get("expense_type")
        if expense_type:
            # 精简IR数据，只保留大模型需要的核心字段（减少冗余，提升生成精度）
            core_ir = {
                "rule_id": ir.get("rule_id"),
                "rule_type": ir.get("rule_type"),  # constraint/exception 基础规则/例外规则
                "priority": ir.get("priority"),
                "conditions": ir.get("conditions"),  # 规则条件
                "effects": ir.get("effects"),        # 规则生效结果
                "source_text": ir.get("source_text") # 原始文本（可选，大模型可参考验证）
            }
            grouped_ir[expense_type].append(core_ir)
    print(f"IR数据按费用类型分组完成，分组类型：{list(grouped_ir.keys())}")
    return grouped_ir

# # ===================== 大模型调用与Prompt构造 =====================
# def build_finance_prompt(expense_type: str, ir_group: List[Dict[str, Any]]) -> str:
#     """
#     构造Prompt：精准引导大模型生成【财务沟通风格】的自然语言解释
#     核心要求：向财务同事解释规则、分基础/例外规则、语言通俗、用于验证IR与原始文本一致性
#     :param expense_type: 费用类型（如transport_intercity/lodging）
#     :param ir_group: 同费用类型的IR核心数据列表
#     :return: 大模型输入的Prompt文本
#     """
#     prompt_template = """
# 你是企业财务报销规则解读专家，需要将结构化的差旅费报销IR规则数据，转化为**财务同事易理解的自然语言解释**，用于验证结构化IR数据是否符合原始文本含义。
# 请严格遵循以下要求：
# 1. 解释风格：面向财务报销审核人员，语言正式、通俗、条理清晰，避免技术术语；
# 2. 分类说明：按【基础规则（constraint）】和【例外规则（exception）】分类，例外规则需标注「优先级更高，覆盖基础规则」；
# 3. 核心要素：明确规则适用场景、人员等级、报销限额/可报销类型，一一对应IR数据的conditions和effects；
# 4. 格式要求：分点列述，同类型规则合并说明（如同一职级的不同交通方式），便于核对；
# 5. 验证导向：解释需与IR数据完全一致，可直接用于对比原始文本，判断IR数据是否准确。

# 当前需要解释的费用类型为：{expense_type}
# 结构化IR规则数据：{ir_group_json}

# 请直接输出自然语言解释，无需额外开场白和结束语。
#     """
#     # 转为JSON字符串，让大模型更易解析结构化数据
#     ir_group_json = json.dumps(ir_group, ensure_ascii=False, indent=2)
#     prompt = prompt_template.format(expense_type=expense_type, ir_group_json=ir_group_json)
#     return prompt.strip()

def build_finance_prompt(expense_type: str, ir_group: List[Dict[str, Any]]) -> str:
    """
    构造Prompt：精准引导大模型生成【财务沟通风格】的自然语言解释
    核心要求：向财务同事解释指定费用类型的报销规则，用于验证IR与原始文本一致性
    :param expense_type: 费用类型（如transport_intercity/lodging）
    :param ir_group: 同费用类型的IR核心数据列表
    :return: 大模型输入的Prompt文本
    """
    prompt_template = """
你是企业财务报销规则解读专家，需要将结构化的差旅费报销IR规则数据，转化为**财务同事易理解的自然语言解释**，用于验证结构化IR数据是否符合原始文本含义。
请严格遵循以下要求：
1. 解释风格：面向财务报销审核人员，语言正式、通俗、条理清晰，避免技术术语；
2. 核心字段语义定义（必须严格遵守）：
   - action字段为"max_allowed"时，含义是「最多允许报销/可报销的最高等级」，而非「仅限」「只能」；
   - conditions字段中的"business_type"为"teaching_research"表示「教学科研业务出差」，"other"表示「其他业务出差」；
   - employee_level字段的"class_1/2/3"分别表示「一类/二类/三类人员」；
   - effects字段的"value"表示「可报销的最高等级/标准」；
3. 核心要素：明确规则适用场景、人员等级、可报销的最高类型/限额，一一对应IR数据的conditions和effects；
4. 覆盖性：完整解释当前费用类型下的所有报销规则，无遗漏；
5. 需要着重强调一下exception规则，以引起审核人员的关注。


当前需要解释的费用类型为：{expense_type}
结构化IR规则数据：{ir_group_json}

请直接输出自然语言解释，无需额外开场白和结束语。
    """
    # 转为JSON字符串，让大模型更易解析结构化数据
    ir_group_json = json.dumps(ir_group, ensure_ascii=False, indent=2)
    prompt = prompt_template.format(expense_type=expense_type, ir_group_json=ir_group_json)
    return prompt.strip()

def call_llm(prompt: str, config: LLMConfig) -> str:
    """
    调用大模型API（兼容OpenAI格式，智谱/火山/OpenAI/字节都支持此格式）
    :param prompt: 构造好的Prompt
    :param config: 大模型配置
    :return: 大模型生成的自然语言解释文本
    """
    if not config.API_KEY or not config.BASE_URL:
        raise ValueError(
            "请先在环境变量或 .env 文件中配置 LLM_API_KEY 和 LLM_BASE_URL（如 https://api.your-model.com/v1 ）"
        )
    # 构造API请求体（OpenAI通用格式，主流大模型均兼容）
    payload = {
        "model": config.MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": config.TEMPERATURE,
        "max_tokens": config.MAX_TOKENS
    }
    try:
        response = requests.post(
            url=config.BASE_URL,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {config.API_KEY}"
            },
            json=payload,
            timeout=30
        )
        response.raise_for_status()  # 抛出HTTP请求错误
        result = response.json()
        # 提取生成的内容（OpenAI格式：choices[0].message.content）
        explanation = result["choices"][0]["message"]["content"].strip()
        return explanation
    except requests.exceptions.RequestException as e:
        raise ConnectionError(f"大模型API调用失败：{e}，响应内容：{response.text if 'response' in locals() else '无'}")
    except KeyError as e:
        raise ValueError(f"大模型返回格式异常，缺失字段{e}，响应内容：{result}")

# ===================== 主函数：整合所有流程 =====================
def ir_to_natural_language(ir_file_path: str, output_file_path: str) -> None:
    """
    IR结构化数据转自然语言解释主流程：加载→分组→调用大模型→保存结果
    :param ir_file_path: 输入的IR JSON文件路径
    :param output_file_path: 输出的自然语言解释保存路径（JSON格式，含费用类型+IR数据+解释）
    """
    # 1. 加载并分组IR数据
    ir_data = load_ir_data(ir_file_path)
    grouped_ir = group_ir_by_expense_type(ir_data)
    
    # 2. 初始化结果字典
    final_result = {}
    
    # 3. 遍历每个费用类型，调用大模型生成解释
    for expense_type, ir_group in grouped_ir.items():
        print(f"\n开始处理费用类型：{expense_type}，共{len(ir_group)}条IR规则")
        # 构造Prompt
        prompt = build_finance_prompt(expense_type, ir_group)
        # 调用大模型
        explanation = call_llm(prompt, LLMConfig)
        # 保存该费用类型的结果
        final_result[expense_type] = {
            "ir_rule_count": len(ir_group),
            "ir_rules": ir_group,
            "finance_explanation": explanation  # 大模型生成的财务风格自然语言解释
        }
        print(f"费用类型{expense_type}处理完成，生成解释如下：\n{explanation}\n" + "-"*50)
    
    # 4. 将结果保存到JSON文件（便于后续核对、复盘）
    with open(output_file_path, "w", encoding="utf-8") as f:
        json.dump(final_result, f, ensure_ascii=False, indent=2)
    print(f"\n所有费用类型处理完成！结果已保存至：{output_file_path}")

# ===================== 运行入口 =====================
if __name__ == "__main__":
    # 默认使用本脚本同级目录下的 dataset/raw 中的数据文件（运行时路径无关）
    base_dir = os.path.dirname(os.path.abspath(__file__))
    INPUT_IR_FILE = os.path.join(base_dir, "dataset", "raw", "pku_domestic_travel_policy.json")  # 你的IR结构化数据JSON文件
    OUTPUT_EXPLAIN_FILE = "ir_finance_explanation.json"  # 大模型生成的解释保存文件
    
    # 运行主流程
    ir_to_natural_language(INPUT_IR_FILE, OUTPUT_EXPLAIN_FILE)