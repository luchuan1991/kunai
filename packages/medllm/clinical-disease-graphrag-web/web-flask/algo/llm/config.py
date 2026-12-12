"""
LLM 配置文件

配置通过环境变量注入，避免硬编码密钥。默认使用阿里云 DashScope（qwen 原生服务，
OpenAI 兼容模式），可通过修改环境变量切换其他兼容服务（如火山方舟豆包）。
"""
import os

# 大模型服务地址（OpenAI 兼容模式）
API_BASE_URL = os.environ.get(
    'LLM_API_URL',
    'https://dashscope.aliyuncs.com/compatible-mode/v1'
)

# API 密钥（必填，通过 .env 或环境变量 LLM_API_KEY 提供）
API_KEY = os.environ.get('LLM_API_KEY', '')

# 文字大语言模型（标识符 'qwen-turbo' 为代码内部键，实际模型用 qwen-plus 兼顾质量与成本）
MODEL_CONFIGS = {
    'qwen-turbo': {
        'name': 'Qwen-Plus',
        'api_url': API_BASE_URL,
        'api_key': API_KEY,
        'model': 'qwen-plus'
    },
}

# 视觉多模态大语言模型
VL_MODEL_CONFIGS = {
    'qwen-vl-plus': {
        'name': 'Qwen-VL-Plus',
        'api_url': API_BASE_URL,
        'api_key': API_KEY,
        'model': 'qwen-vl-plus'
    }
}

# 默认文字模型
DEFAULT_MODEL = 'qwen-turbo'

# 默认多模态模型
DEFAULT_VL_MODEL = 'qwen-vl-plus'
