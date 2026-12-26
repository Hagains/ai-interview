# 项目配置：本地 / 云端模型一键切换

# 本地 Strata（默认，涉密内容只能用这个）
LOCAL_BASE_URL = "http://127.0.0.1:8080/v1"
LOCAL_API_KEY = "strata-local"
LOCAL_MODEL = "qwen4-35b-a3b-compact"

# 云端百炼（仅公开演示用，涉密内容禁止）
CLOUD_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
CLOUD_API_KEY = "sk-填你自己的"
CLOUD_MODEL = "qwen-plus"

# 当前使用：改成 "local" 或 "cloud"
ACTIVE = "local"
