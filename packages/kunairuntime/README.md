# kunairuntime · kunai 统一科研运行时

把「一台装好 Python/R/LaTeX 的电脑 + 几台课题组 GPU 服务器」抽象成一个可执行运行时：
文件能读、程序能跑、成果能存、长程任务能断点续跑。

## 四层

| 层 | 模块 | 做什么 |
|---|---|---|
| 主机 | `hosts.py` | 登记 SSH 云主机（别名/用户/地址/端口/私钥），探活、远程命令；私钥 600 权限落 `var/runtime/ssh_keys/`，随 `var/` 被 gitignore |
| 引擎/设备 | `engines.py` | Python/R/LaTeX 三引擎探测；本地 CUDA/NPU 与 SSH 远程 GPU 统一成 `DeviceProfile` |
| 编排 | `graph.py` + `loop.py` | graph 把任务拆成 DAG（拓扑序、分层并行、环检测）；loop 长程执行 + 断点续跑（state.json 原子写） |
| 执行/成果 | `executor.py` + `artifacts.py` | 本地/SSH 同一执行接口；每次运行 `var/runtime/<run_id>/`，manifest 为唯一清单 |

## 命令

```bash
kunairt doctor                                  # 三引擎 + 设备体检
kunairt host add gpu-lab ubuntu 192.168.1.10 --port 22 --key ~/.ssh/id_ed25519
kunairt host list
kunairt host probe gpu-lab
kunairt run --spec graph.json --run-id demo     # 跑 DAG，中断后同命令自动续跑
kunairt status demo --spec graph.json
```

## DAG 定义（graph.json）

```json
{
  "nodes": [
    {"id": "clean", "engine": "python", "command": "scripts/clean.py"},
    {"id": "extract", "engine": "r", "command": "scripts/extract.R", "depends": ["clean"]},
    {"id": "model", "engine": "python", "command": "scripts/model.py", "depends": ["extract"],
     "host": "gpu-lab", "timeout": 3600}
  ]
}
```

`engine` ∈ `python | r | latex | shell`；`host` 省略表示本机，填 SSH 别名走远程。

## 断点续跑语义

- 已 `success` 的步骤默认跳过；`--force` 才重跑。
- 上游失败的下游标 `blocked`，不带着脏输入继续。
- 失败上下文（traceback）写 `logs/<step>.log`，状态写 `state.json`。
- 每步执行前后原子写状态，进程被杀最多重跑当前步。

## 零重依赖

仅依赖 `networkx` 做 DAG；SSH 走系统 `ssh`/`scp`，不引 paramiko。
私钥永不写入 manifest 或对外 API。
