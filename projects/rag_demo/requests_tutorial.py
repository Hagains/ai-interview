# 17.2 requests 快速教程：大模型 API 调用就这一套
# 本文件是学习用的带注释版本，真正跑项目请用 llm_client.py
# 运行前需先双击桌面「启动本地模型.bat」把本地 8080 服务开起来

import requests
import config


def call_local_model(question):
    """调用本地 Qwen 模型，返回回答文本"""

    # ① 请求地址：本地 Strata 提供的 OpenAI 兼容接口
    # 格式是 http://主机:端口/v1/chat/completions
    url = f"{config.LOCAL_BASE_URL}/chat/completions"

    # ② 请求头 headers：相当于「身份证」，告诉服务器谁在访问
    # Authorization 固定写成 Bearer + 密钥；本地模型不校验，随便填即可
    # 将来切云端百炼，把这个换成真实的 API Key，其余代码一行不用改
    headers = {
        "Authorization": f"Bearer {config.LOCAL_API_KEY}",
    }

    # ③ 请求体 payload：你要问的内容，一个 dict
    # model 指定用哪个模型；messages 是对话列表，role=user 表示「用户说的话」
    # 将来做 RAG 时，把检索到的资料拼进 content 里就行
    payload = {
        "model": config.LOCAL_MODEL,
        "messages": [
            {"role": "user", "content": question}
        ],
        "temperature": 0.2,   # 越小越稳定，答题类场景用 0.2 左右
    }

    # ④ 发起 POST 请求
    # 为什么用 json= 而不是 data=？
    #   data= 发的是表单（key=value&key=value，用于网页登录那种）
    #   json= 会自动把上面的 dict 序列化成 JSON 字符串，并自动加
    #         Content-Type: application/json；大模型 API 全都要 JSON
    # timeout=600：最多等 600 秒，防止服务器卡住时程序一直干等
    #   本地模型约 9.8 tok/s 比较慢，给大点；云端快，给 30 就够
    r = requests.post(url, headers=headers, json=payload, timeout=600)

    # ⑤ 检查 HTTP 状态码：200 安静通过，404/500 等错误直接抛异常
    # 教程里没这句，但项目里建议加，否则出错时 r.json() 会报一堆看不懂的错
    r.raise_for_status()

    # ⑥ 解析响应：r.json() 把服务器返回的 JSON 字符串反序列化回 dict
    # 返回结构大致是：
    # {
    #   "choices": [
    #     {"message": {"role": "assistant", "content": "RAG 是..."}}
    #   ]
    # }
    # 所以一层层取到 content，就是模型回答的那句话
    data = r.json()
    answer = data["choices"][0]["message"]["content"]
    return answer


if __name__ == "__main__":
    # 用 try/except 兜底：模型没启动、网络断了、返回格式不对，都能友好提示
    # 而不是甩一屏红色 traceback
    try:
        print("模型:", config.LOCAL_MODEL)
        result = call_local_model("一句话解释什么是 RAG")
        print("回答:", result)
    except Exception as e:
        print("调用失败，检查本地模型是否已启动:", e)
