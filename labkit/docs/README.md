# labkit —— 科研长程执行编排工具包Aa

把"跑一个研究分析"变成一件可中断、可续跑、可并行、可追溯的事。

## 为什么需要它

单机跑研究分析的典型困境：跑到第 6 小时断电、某个模型训练到一半 OOM、  
想同时比较 5 个参数组合但只能排队、三个月后想复现某张图却找不到当时的代码和输入。

labkit 用三层结构解决这四件事：

| 层         | 解决什么       | 关键机制                             |
| --------- | ---------- | -------------------------------- |
| **graph** | 任务怎么拆、谁能并行 | DAG 拓扑排序、分层调度、失败阻断下游             |
| **loop**  | 每个节点怎么可靠跑完 | SQLite 状态机、心跳、僵尸回收、幂等续跑、退避重试     |
| **env**   | 用什么跑、跑完存哪  | Python/R/LaTeX 统一执行、产物登记与 SHA256 |

再加一层 **remote**：把重计算推到课题组 GPU 服务器，本机只做编排与后处理。

## 目录结构

```
labkit/
├── labkit/
│   ├── core/      状态存储 (SQLite) 与运行上下文
│   ├── env/       Python / R / LaTeX / 命令执行
│   ├── loop/      长程执行与断点续跑
│   ├── graph/     DAG 定义与并行调度
│   ├── remote/    远程 GPU 节点 (SSH)
│   ├── cli/       命令行入口
│   └── demo.py    真实可跑的演示流水线
├── config/        labkit.yaml + 状态数据库
├── work/          每次运行的产物根目录
├── logs/
└── tests/
```

## 快速开始

```bash
cd D:/kunai/labkit

# 1. 看环境有没有缺东西
python -m labkit.cli env

# 2. 探测远程 GPU 节点通不通
python -m labkit.cli gpu --host ai4

# 3. 跑演示流水线 (合成数据, 无隐私风险)
python -m labkit.cli run

# 4. 看结果
python -m labkit.cli status <run_id>
python -m labkit.cli list

# 5. 模拟中断后续跑
python -m labkit.cli resume <run_id>
```

## 产物目录约定

每次运行一个独立目录，互不干扰，也不怕被下一次覆盖：

```
work/<run_id>/
├── logs/          每个节点每次尝试一个日志文件 (a1/a2/...)
├── artifacts/     正式产物: 图、表、报告、模型结果
├── scratch/       中间文件, 可以随时删
└── manifest.json  产物清单, 脱离数据库也能看懂
```

每个产物在数据库里都记录了路径、字节数、SHA256，便于核对"这张图是同一次运行产出的"。

## 写自己的流程

```python
from labkit.core.store import Store
from labkit.graph import Graph, Node, Scheduler

def load(ctx):
    ctx.produce("data.csv", "...", kind="data")
    return {"rows": 400}

def fit(ctx):
    # ctx.artifacts 是本次运行的产物目录
    ctx.produce("coef.json", '{"beta": 0.3}', kind="result")
    return {"beta": 0.3}

g = Graph("my-study")
g.add(Node("load", load))
g.add(Node("fit", fit, ["load"], agent="modeler"))
g.add(Node("validate", validate, ["load"], agent="tester"))   # 与 fit 并行

store = Store("config/labkit.db")
res = Scheduler(g, store, "work", max_workers=2).run()
print(res.as_dict())
```

同一段代码再跑一次，`Scheduler.run(resume_run_id=res.run_id)` 会跳过已完成节点；  
想强制重跑某几个节点，传 `force=["fit"]`。

## 断点续跑是怎么做到的

1. 节点开始前写入 `running` + 启动时间
2. 运行中后台线程每 15 秒更新 `heartbeat_at`
3. 进程被杀后，`running` 状态会残留
4. 下次启动时 `reclaim_stale` 把心跳超时的节点退回 `pending`
5. `success` 的节点直接跳过

所以"断电重启后接着跑"不需要任何人工干预。

## 远程 GPU 接入

```python
from labkit.remote import RemoteGPU, RemoteTarget

gpu = RemoteGPU(RemoteTarget(host="ai4", conda_env="torch2"))
info = gpu.probe()
if not info["reachable"]:
    print(info["error"])        # 会给出具体诊断: VPN / 端口 / 密钥

gpu.push("train.py")
task = gpu.submit_nohup("python train.py --epochs 100")   # 断线不中断训练
gpu.poll(task)
gpu.pull("~/labkit/out", "work/artifacts/")
```

长训练用 `submit_nohup` 而不是 `run`：SSH 会话断开时 `run` 会连带杀掉远程进程，  
`nohup + setsid` 则让训练脱离会话继续跑，之后再 poll 取结果。

## 当前环境约束（2026-12-07 实测）

| 项                                 | 状态          | 影响                   |
| --------------------------------- | ----------- | -------------------- |
| Python 3.13.14                    | ✅ 可用        | —                    |
| pandas/scipy/sklearn/matplotlib 等 | ✅ 已装        | —                    |
| R 4.6.2                           | ✅ 已装        | —                    |
| TeX Live (xelatex/beamer/ctex)    | ❌ 未装        | `.tex` 能生成，不能编译成 PDF |
| NVIDIA GPU                        | ❌ 本机无       | 重计算需走远程              |
| ai4 (10.1.12.5:22)                | ❌ 超时        | 需信管办开通 VPN 白名单       |
| hb 堡垒机 (172.16.201.5:62222)       | ⚠️ 可达但需交互密码 | 不适合自动化               |

## 设计取舍

**为什么用线程而不是 asyncio**：任务主体是 subprocess 与外部命令（R、xelatex、SSH），  
属于阻塞 IO，线程模型最直接，也不需要把用户函数全部改成 async。

**为什么不用 Prefect/Dagster**：零重依赖是可维护性的前提。整套代码不到 1500 行，  
问题可定位、行为可预测，不必为了一个编排框架引入一长串传递依赖。

**为什么产物要记 SHA256**：投稿后审稿人问"这张图是哪次跑的"，没有哈希就只能靠猜。
