import json
import re
from typing import Dict, List, Optional
from openai import OpenAI

class InvoiceClassifier:
    def __init__(self):
        # 预定义类别
        self.CATS = {
            "DAILY": "日常报销业务",
            "TRAVEL_DOM": "国内旅费业务",
            "TRAVEL_INTL": "因公出国（境）",
            "MEETING": "会议费",
            "TRAINING": "培训费",
            "ASSET": "资产业务",
            "UNKNOWN": "待人工/AI确认"
        }

        # Level 2: 关键词映射规则 (顺序很重要，越具体的越靠前)
        self.KEYWORD_RULES = [
            (r"(家具|固定资产|设备|仪器|电脑|服务器)", self.CATS["ASSET"]),
            (r"(培训费)", self.CATS["TRAINING"]),
            (r"(会议费|会务费)", self.CATS["MEETING"]),
            (r"(机票|客运|火车|差旅|住宿|酒店|行程单)", self.CATS["TRAVEL_DOM"]), # 默认为国内，国际需特殊判断
            (r"(餐饮|食品|办公用品|图书|耗材|文具|水费|电费|通讯)", self.CATS["DAILY"]),
        ]

        self.api_key = "sk-ejbrgwuiulrwqhsazthijywzwmklbisirbdesesrhyjcetem" # 本地部署通常不需要 key
        self.base_url = "https://api.siliconflow.cn/v1" # 确保端口号正确，通常是 8000 或 11434
        self.model_name = "Qwen/Qwen2.5-7B-Instruct"
        self.client = OpenAI(api_key=self.api_key, base_url=self.base_url)

    def _extract_text_content(self, raw_data: Dict) -> str:
        """从发票中提取用于判断的核心文本"""
        content = []
        # 1. 提取商品明细
        if "detailList" in raw_data and raw_data["detailList"]:
            for item in raw_data["detailList"]:
                name = item.get("goods_name") or item.get("name") or ""
                content.append(name)
        
        # 2. 提取备注
        if "note" in raw_data and raw_data["note"]:
            content.append(raw_data["note"])
            
        return " ".join(content)

    def _is_international(self, raw_data: Dict) -> bool:
        """简单的国际行程判断逻辑 (可扩展)"""
        # 这是一个简单的启发式规则，实际项目中通常需要比对城市代码库
        # 这里假设如果在行程单中出现非中文的机场代码或名称，可能涉外
        # 但针对您提供的 Demo 数据，暂时主要依靠 invoice_type 区分
        return False 

    def classify_with_llm(self, text_content: str, amount: str) -> Dict:
        """调用本地 Qwen 模型进行语义分类"""
        
        prompt = f"""
        你是一个财务专家。请根据提供的发票内容，将其归类为以下类别之一：
        [日常报销业务, 国内旅费业务, 会议费, 培训费, 资产业务, 因公出国（境）]

        发票内容: {text_content}
        金额: {amount}

        请直接返回 JSON 格式结果，不要包含任何解释文字，格式如下：
        {{"category": "类别名称", "reason": "简短的分类理由"}}
        """

        try:
            response = self.client.chat.completions.create(
                model=self.model_name,
                messages=[
                    {"role": "system", "content": "你是一个只输出 JSON 的财务分类助手。"},
                    {"role": "user", "content": prompt}
                ],
                response_format={"type": "json_object"}, # 强制要求返回 JSON
                temperature=0.1 # 降低随机性
            )
            
            # 解析模型返回的内容
            res_content = response.choices[0].message.content
            return json.loads(res_content)
            
        except Exception as e:
            return {
                "category": "待人工确认",
                "reason": f"模型调用失败: {str(e)}"
            }

    def classify(self, invoice_json: Dict) -> Dict:
        """主分类逻辑"""
        
        # 0. 预处理：检查验真状态
        if invoice_json.get("result") != "valid":
            return {
                "category": "异常/无效发票",
                "reason": f"验真失败: {invoice_json.get('message', '未知错误')}",
                "confidence": "High"
            }

        raw = invoice_json.get("details", {}).get("raw_data", {})
        inv_type = raw.get("invoice_type")
        text_content = self._extract_text_content(raw)
        amount = raw.get("invoice_money") or raw.get("all_valorem_tax", "0")

        # --- Level 1: 基于发票类型的强规则 ---
        
        # Type 51: 全电火车票 -> 国内旅费
        if inv_type == "51":
            return {"category": self.CATS["TRAVEL_DOM"], "reason": "规则命中：全电火车票(51)", "confidence": "High"}
        
        # Type 61: 航空行程单 -> 需区分国内/国际
        if inv_type == "61":
            if self._is_international(raw):
                return {"category": self.CATS["TRAVEL_INTL"], "reason": "规则命中：国际航空行程单", "confidence": "High"}
            else:
                return {"category": self.CATS["TRAVEL_DOM"], "reason": "规则命中：国内航空行程单(61)", "confidence": "High"}

        # --- Level 2: 基于商品名称的关键词规则 ---
        
        for pattern, category in self.KEYWORD_RULES:
            if re.search(pattern, text_content, re.IGNORECASE):
                # 特殊修正：如果是机票款，但不是行程单，通常也是旅费
                return {"category": category, "reason": f"关键词命中：匹配到 '{pattern}'", "confidence": "Medium"}

        # --- Level 3: LLM 协同判断 (当规则未命中时) ---
        
        llm_result = self.classify_with_llm(text_content, amount)
        return {
            "category": llm_result["category"], 
            "reason": llm_result["reason"], 
            "confidence": "Low (AI Generated)"
        }

def process_file(file_path):
    classifier = InvoiceClassifier()
    
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            # 兼容您的文件格式：如果整个文件是一个 JSON 对象包含 fullContent
            # 或者是一个 JSON 数组
            content = f.read()
            # 尝试处理您的特定格式 (text/x-python output 类似结构)
            # 这里简单处理：假设文件内容是标准的 JSON 列表，或者需要被清洗
            # 为了演示，我们假设 content 是一个包含多个 JSON 对象的列表字符串
            
            # 由于您提供的 raw data 看起来像是多个 json 对象拼起来的，
            # 在实际运行中，最好确保 papers.json 是一个合法的 JSON 列表 [{}, {}, {}]
            # 这里如果不合法，您可能需要手动加个 [] 包裹起来
            data = json.loads(content)
            
            # 如果 data 不是列表，转为列表
            if not isinstance(data, list):
                data = [data]

    except json.JSONDecodeError:
        print("JSON 解析错误，请确保输入文件是合法的 JSON 列表格式 (例如用 [ ] 包裹所有发票对象)")
        return

    print(f"{'发票号码':<25} | {'发票金额':<10} | {'主要商品/服务':<20} | {'自动分类结果':<15} | {'判断依据'}")
    print("-" * 110)

    for idx, inv in enumerate(data):
        raw = inv.get("details", {}).get("raw_data", {})
        invoice_no = raw.get("invoice_number", "N/A")
        money = raw.get("invoice_money") or raw.get("all_valorem_tax", "0")
        
        # 获取主要商品名用于展示
        goods_display = "未知商品"
        if raw.get("detailList"):
             goods_display = raw["detailList"][0].get("goods_name", "")[:18]
        elif raw.get("note"):
             goods_display = raw.get("note", "")[:18]

        # 执行分类
        result = classifier.classify(inv)
        
        print(f"{invoice_no:<25} | {money:<10} | {goods_display:<20} | {result['category']:<15} | {result['reason']}")

# ---------------------------------------------------------
# 使用示例
# ---------------------------------------------------------
if __name__ == "__main__":
    # 请确保同目录下有 papers.json 文件，且格式为合法的 JSON 数组 [ {...}, {...} ]
    # 针对您的问题，您可以把刚才上传的 json 内容保存为 valid json array
    
    # 这里的路径改为您的真实文件路径
    file_path = 'papers.json' 
    
    # 创建个临时的 dummy 文件演示 (如果本地没有文件)
    # 实际运行时请注释掉下面这段 create_dummy_data
    # create_dummy_data(file_path) 
    
    process_file(file_path)