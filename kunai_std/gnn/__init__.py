"""图神经网络线（G4）：R-GCN 冷启动链接预测 + 路径可解释。"""
from .train import GNNConfig, build_hetero, train_gnn

__all__ = ["GNNConfig", "train_gnn", "build_hetero"]
