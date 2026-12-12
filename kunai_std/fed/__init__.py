"""联邦学习线（G5）：单机多进程模拟 FedAvg/FedDG/GRACE + 留一中心泛化。"""
from .run import FedConfig, fed_run

__all__ = ["FedConfig", "fed_run"]
