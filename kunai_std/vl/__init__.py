"""视觉-语言线（G2）：图像 → 结构化报告生成，冻结视觉底座 + 注意力解码器。"""
from .finetune import VLConfig, hallucination_rate, predict_reports, train_report_model

__all__ = ["VLConfig", "train_report_model", "predict_reports", "hallucination_rate"]
