"""labkit —— 科研长程执行编排工具包.

三层结构:
  loop   : 长程执行 + 断点续跑 (SQLite 状态机)
  graph  : 任务拆解为 DAG + 子智能体并行推进
  env    : Python / R / LaTeX / 数据 / 产物的统一执行环境
  remote : SSH 远程 GPU 节点接入

设计原则:
  - 零重依赖: 仅依赖标准库 + 已预装科学栈
  - 状态可持久: 任何中断后可原样续跑
  - 产物可追溯: 每次运行独立目录 + manifest
"""

__version__ = "0.1.0"
__all__ = ["__version__"]
