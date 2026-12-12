"""
文本分析模块
使用大语言模型处理文本内容
"""
import json
from typing import Dict
from openai import OpenAI
from .config import MODEL_CONFIGS, DEFAULT_MODEL


class TextAnalysis:
    """文本分析器"""
    
    def __init__(self, model_name: str = DEFAULT_MODEL):
        """
        初始化文本分析器
        
        Args:
            model_name: 模型名称，默认使用配置中的默认模型
        """
        self.model_name = model_name
        if model_name not in MODEL_CONFIGS:
            raise ValueError(f"不支持的模型: {model_name}")
        
        self.config = MODEL_CONFIGS[model_name]
        self.client = OpenAI(
            api_key=self.config['api_key'],
            base_url=self.config['api_url']
        )
    
    def send_message(self, message: str, system_prompt: str = None) -> Dict:
        """
        发送消息并获取回复
        
        Args:
            message: 用户消息
            system_prompt: 系统提示词，如果为None则使用默认提示词
            
        Returns:
            Dict: 分析结果
        """
        try:
            # 使用默认提示词或自定义提示词
            if system_prompt is None:
                system_prompt = "你是一个有用的AI助手，请根据用户的问题提供准确、有帮助的回答。"
            
            # 调用LLM处理
            response = self._send_with_llm(message, system_prompt)
            
            return {
                'success': True,
                'result': response,
                'model': self.model_name
            }
            
        except Exception as e:
            return {
                'success': False,
                'error': str(e),
                'model': self.model_name
            }
    
    def _send_with_llm(self, message: str, system_prompt: str) -> str:
        """使用LLM发送消息"""
        try:
            # 调用文本模型
            completion = self.client.chat.completions.create(
                model=self.config['model'],
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": message}
                ]
            )
            
            return completion.choices[0].message.content
            
        except Exception as e:
            raise Exception(f"LLM处理失败: {str(e)}")


# 创建全局实例
text_analysis = TextAnalysis()
