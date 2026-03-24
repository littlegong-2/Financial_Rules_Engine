import streamlit as st
import json
import pandas as pd
from classifier import InvoiceClassifier  # 确保之前的脚本文件名为 classify_invoices.py

# 设置页面配置
st.set_page_config(page_title="发票智能分类系统", layout="wide")

st.title("📑 发票智能分类工作台")
st.markdown("---")

# 初始化分类器
if 'classifier' not in st.session_state:
    st.session_state.classifier = InvoiceClassifier()

# 布局：左侧输入，右侧输出
col1, col2 = st.columns([1, 1.5])

with col1:
    st.subheader("📥 数据输入")
    json_input = st.text_area(
        "请粘贴发票验真返回的 JSON 数据 (支持单条或列表):",
        height=500,
        placeholder='[{"result": "valid", "details": {...}}, ...]'
    )
    
    analyze_button = st.button("开始自动分类 ✨", type="primary", use_container_width=True)

with col2:
    st.subheader("📊 分类结果")
    
    if analyze_button and json_input:
        try:
            # 解析输入
            data = json.loads(json_input)
            if not isinstance(data, list):
                data = [data]
            
            results = []
            for inv in data:
                raw = inv.get("details", {}).get("raw_data", {})
                res = st.session_state.classifier.classify(inv)
                
                # 提取显示用的信息
                results.append({
                    "发票号码": raw.get("invoice_number", "N/A"),
                    "金额": raw.get("invoice_money") or raw.get("all_valorem_tax", "0"),
                    "商品/服务": (raw.get("detailList", [{}])[0].get("goods_name") or 
                               raw.get("detailList", [{}])[0].get("name") or "未知"),
                    "分类结果": res["category"],
                    "判断依据": res["reason"],
                    "置信度": res.get("confidence", "Medium")
                })
            
            # 转换为 DataFrame 展示
            df = pd.DataFrame(results)
            
            # 统计展示
            st.success(f"成功处理 {len(df)} 张发票！")
            
            # 分类占比饼图 (简易版)
            category_counts = df['分类结果'].value_counts()
            st.bar_chart(category_counts)
            
            # 数据表格
            st.dataframe(
                df, 
                column_config={
                    "分类结果": st.column_config.TextColumn("分类结果", help="系统自动判断的报销类别"),
                    "金额": st.column_config.NumberColumn("金额", format="¥%f")
                },
                use_container_width=True
            )
            
            # 提供下载
            csv = df.to_csv(index=False).encode('utf-8-sig')
            st.download_button("导出分类报表 (CSV)", csv, "classified_invoices.csv", "text/csv")

        except json.JSONDecodeError:
            st.error("❌ JSON 格式错误，请检查输入是否为标准的 JSON 格式。")
        except Exception as e:
            st.error(f"❌ 处理过程中出现异常: {e}")
    else:
        st.info("💡 请在左侧输入框粘贴数据并点击开始按钮。")

# 底部说明
st.markdown("---")
st.caption("注：本系统采用 规则引擎 + 语义关键词 混合驱动。如遇 '待人工确认'，请检查发票详情。")