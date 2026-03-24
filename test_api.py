#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import requests
import base64
import json
import os
import time


def encode_file_to_base64(file_path):
    """将文件编码为base64字符串，包含data:前缀，自动识别文件类型"""
    import os

    # 获取文件扩展名来确定MIME类型
    _, ext = os.path.splitext(file_path.lower())

    # 支持的文件类型和对应的MIME类型
    mime_type_map = {
        # 图片类型
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".gif": "image/gif",
        ".bmp": "image/bmp",
        ".webp": "image/webp",
        # 文档类型
        ".pdf": "application/pdf",
        ".ofd": "application/ofd",
    }

    # 检查文件格式是否支持
    if ext not in mime_type_map:
        supported_formats = ", ".join(mime_type_map.keys())
        raise ValueError(f"不支持的文件格式: {ext}。支持的格式: {supported_formats}")

    mime_type = mime_type_map[ext]

    with open(file_path, "rb") as file:
        base64_data = base64.b64encode(file.read()).decode("utf-8")
        return f"data:{mime_type};base64,{base64_data}"


def test_get_contexts(host):
    """测试获取提示语列表API"""

    api_url = f"http://{host}:8101/api/contexts"

    try:
        print("获取提示语列表...")
        response = requests.get(api_url, timeout=30)

        if response.status_code == 200:
            result = response.json()
            print("获取提示语列表成功!")
            print(f"结果: {json.dumps(result, ensure_ascii=False, indent=2)}")
        else:
            print(f"获取提示语列表失败，状态码: {response.status_code}")
            print(f"错误信息: {response.text}")

    except Exception as e:
        print(f"获取提示语列表异常: {e}")


def test_invoice_recognition(host, model_name, file_path):
    """测试票证识别API"""

    # API端点
    api_url = f"http://{host}:8101/api/recognize-invoice"

    # 检查文件是否存在
    if not os.path.exists(file_path):
        print(f"测试文件不存在: {file_path}")
        return

    # 编码文件
    source_base64 = encode_file_to_base64(file_path)

    # 构建请求数据
    request_data = {
        "source_base64": source_base64,  # 要进行票证识别的文件，除了这个参数之外其他参数都可以不传，服务器会自动选择一组较优的参数
        # "context_name": "票据识别",
        # "user_prompt": "只需要输出发票号invoice_number和金额price",  # 如果要对输出结果进行简单调整，用自然语言在这里描述一下即可
        "model_name": model_name,
        # "temperature": 0.0,
        # "top_p": 0.2,
        # "presence_penalty": 0.0,
        # "frequency_penalty": 0.0
    }

    try:
        print(f"发送票证识别API请求，识别对象{file_path}...")
        start_total=time.perf_counter()
        start_req=time.perf_counter()
        response = requests.post(
            api_url,
            json=request_data,
            headers={"Content-Type": "application/json"},
            timeout=300,  # 5分钟超时
        )
        end_req=time.perf_counter()


        if response.status_code == 200:
            result = response.json()
            end_total=time.perf_counter()
            print(f"票证识别API调用成功!")
            print(f"识别结果: {json.dumps(result, ensure_ascii=False, indent=2)}")
            print(f"\n耗时统计: 网络请求耗时 {end_req - start_req:.3f}s, 总耗时 {end_total - start_total:.3f}s")
            if result.get("success"):
                recognition_data = result["data"]["recognition_data"]
                print(f"\n票证识别内容:\n{recognition_data}")
            else:
                print(f"识别失败: {result.get('message', '未知错误')}")

        else:
            print(f"票证识别API调用失败，状态码: {response.status_code}")
            print(f"错误信息: {response.text}")

    except requests.exceptions.Timeout:
        print(f"票证识别API请求超时")
    except requests.exceptions.ConnectionError:
        print("无法连接到API服务器，请确保服务器正在运行")
    except Exception as e:
        print(f"票证识别API调用异常: {e}")


def main():
    """主函数"""
    print("=== 票证识别API测试 ===\n")
    HOST = "222.29.136.148"
    # HOST = "localhost"
    MODEL_NAME = "Qwen2.5-VL-72B-Instruct-local"

    # 测试获取提示语列表
    test_get_contexts(HOST)
    print("\n" + "=" * 50 + "\n")

    # 测试图片票证识别
    test_invoice_recognition(HOST, MODEL_NAME, "./测试发票/测试发票/1.jpg")

    # 测试PDF票证识别
    # test_invoice_recognition(HOST, MODEL_NAME, "./testimgs/非税收入一般缴款.pdf")
    test_invoice_recognition(HOST, MODEL_NAME, "./测试发票/测试发票/教育培训.pdf")

    # 测试OFD票证识别
    test_invoice_recognition(HOST, MODEL_NAME, "./测试发票/测试发票/电子发票（普通发票）.ofd")
if __name__ == "__main__":
    main()
