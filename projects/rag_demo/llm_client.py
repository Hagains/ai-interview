# 大模型调用客户端：本地 / 云端共用一套 OpenAI 兼容接口
import requests
import config


class LLMClient:
    def __init__(self, mode=None):
        mode = mode or config.ACTIVE
        if mode == "local":
            self.base_url = config.LOCAL_BASE_URL
            self.api_key = config.LOCAL_API_KEY
            self.model = config.LOCAL_MODEL
        elif mode == "cloud":
            self.base_url = config.CLOUD_BASE_URL
            self.api_key = config.CLOUD_API_KEY
            self.model = config.CLOUD_MODEL
        else:
            raise ValueError("mode 只能是 local 或 cloud")

    def ask(self, question, context="", system_prompt=""):
        """context 是检索到的参考资料；system_prompt 用来规定回答规则（如只依据资料、无则拒答）"""
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        if context:
            user_prompt = f"参考资料：\n{context}\n\n我的问题：{question}\n答案："
        else:
            user_prompt = question
        messages.append({"role": "user", "content": user_prompt})

        url = f"{self.base_url}/chat/completions"
        headers = {"Authorization": f"Bearer {self.api_key}"}
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": 0.2,
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=600)
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]


if __name__ == "__main__":
    client = LLMClient()
    print("模型：", client.model)
    print("回答：", client.ask("一句话解释什么是 RAG"))
