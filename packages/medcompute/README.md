# medcompute — kunai 算力路由层

> **能本地算的本地算，要显卡的上云，要模型的走国产 API。**
> 不用医院内网、不用实验室集群，一台普通笔记本 + 一个云端账号就能跑完从统计到深度学习的全流程。

---

## 1. 它解决什么问题

医生用户的真实处境：

| 任务 | 需要什么 | 过去怎么解决 | 现在怎么解决 |
|---|---|---|---|
| COX / 列线图 / 倾向性评分 | CPU | 本地 SPSS/R | **本地**，数据不出机器 |
| 影像组学特征提取 | CPU（慢但不吃显存） | 本地跑一夜 | **本地**，后台跑 |
| ResNet / nnUNet 训练 | 12–24G 显存 | 借实验室服务器 / 内网 | **云端租卡**，点一下跑完就释放 |
| 多模态融合（病理+组学+病历） | 24–48G 显存 | 同上 + 排队 | **云端**，按任务计费 |
| LLM 抽取 / 润色 / 文献综述 | 模型 API | ChatGPT（数据出境） | **国产大模型 API**，调用前自动脱敏 |

三层分流，用户只需要点「运行」，不需要知道背后跑在哪。

```
                    ┌─────────────────────────────┐
   用户点「运行」 →  │  router.decide()            │
                    │  显存? 耗时? 含 PHI?         │
                    └──────┬──────────────┬───────┘
                           │              │
                    能本地 │              │ 要显卡
                           ▼              ▼
              ┌────────────────┐  ┌──────────────────────┐
              │ LocalRunner    │  │ provider.run_remote  │
              │ subprocess     │  │ ├ CompShare (exec)   │
              │ 数据不出机器    │  │ └ AutoDL (守候通道)   │
              └────────────────┘  └──────────────────────┘
                           │              │
                           └──────┬───────┘
                                  ▼
                         TaskResult（日志/产物/耗时/费用）
```

---

## 2. 快速开始

```bash
# 1) 自检：看清本机有什么、凭证配没配、各类任务会走哪
python -m medcompute doctor

# 2) 配一个云端通道（二选一）
python -m medcompute set compshare --public-key <AK> --private-key <SK> --image compshareImage-xxxx
python -m medcompute set autodl --token <开发者Token>

# 3) 配一个国产大模型（或自定义任意 OpenAI 兼容服务）
python -m medcompute set llm --provider deepseek --key sk-xxxx
python -m medcompute set llm --provider custom \
    --base-url https://api.example.com/v1/chat/completions \
    --key sk-xxxx --model qwen2.5-72b --vision --input-tokens 128000 --output-tokens 8000

# 4) 跑任务
python -m medcompute run --script "python cox.py"                       # 本地
python -m medcompute run --script "python train.py" --gpu --vram 24 --hours 1.5
python -m medcompute run --script "python train.py" --gpu --vram 24 --phi   # 含 PHI，上传前强制脱敏
python -m medcompute run --script "python train.py" --gpu --vram 24 --dry-run  # 只看决策不花钱

# 5) 调大模型
python -m medcompute llm --prompt "把这段方法学写成英文投稿风格"
python -m medcompute llm --test        # 测连通性（对应界面「测试连接」）
python -m medcompute llm --list        # 列出内置服务商 + Key 状态
```

Python 里用：

```python
from medcompute.execute import TaskRunner
from medcompute.router import TaskProfile

runner = TaskRunner()

# 纯 CPU：本地，零成本
runner.run("python cox.py", profile=TaskProfile.cpu_task("cox"))

# 需要 24G 显存：自动上云
res = runner.run(
    "python train.py --out outputs/",
    files={"train.py": open("train.py", "rb").read()},
    profile=TaskProfile.gpu_task(24, gpu_hours=1.5, contains_phi=True),
)
print(res.where, res.provider, f"¥{res.cost_yuan}", res.scrubbed)
```

---

## 3. 路由规则（`router.py`）

判据只有四个，全部可量化，不猜：

| 条件 | 决策 | 理由文案（直接显示给用户） |
|---|---|---|
| 不需要 GPU | 本地 | 纯 CPU 任务，本地跑最快且数据不出机器 |
| 需要 18G，本地有 24G，预计 12 分钟 | 本地 | 本地 4090 显存够，不必花钱上云 |
| 需要 24G，本地只有 12G | 云端 | 需要 24G 显存，本地只有 12G |
| 本地够但预计 > 30 分钟 | 云端 | 超过本地直跑上限，别占着机器 |
| 含 PHI 且策略禁止上云 | 本地 或 拒绝 | 含 PHI，数据不出机器 |
| 含 PHI 但允许上云 | 云端 + 强制脱敏 | 上传前过脱敏网关，需伦理审批编号 |
| 要显卡、无本地卡、无凭证 | 拒绝 | 提示去「算力设置」填凭证 |

策略可在配置里改：

```bash
python -m medcompute set policy --max-local-minutes 20 --allow-phi-cloud --cloud-order compshare,autodl
```

---

## 4. 云端平台：能力不一样，别当同质商品

| 能力 | AutoDL | CompShare |
|---|---|---|
| 创建 / 关机 / 释放 | ✅ | ✅ |
| **实例内直接执行命令** | ❌ | ✅ `RunCompShareInstanceCommand` |
| 执行通道 | 守候脚本 + Jupyter 传文件 | exec 直跑 |
| 开卡前查库存 | ❌ | ✅ `CheckCompShareResourceCapacity` |
| 抢占式 | ✅ | ✅（4090_48G/A800/H20/P40/2080 除外） |
| 凭证形态 | Bearer Token | 公私钥 + UCloud 签名 |
| 最低充值 | 10 元级 | 按量 |
| 定位 | 认知入口（医生已有账号） | 默认通道（链路最稳） |

**为什么默认排 CompShare 第一**：AutoDL 没有 exec 接口，只能靠守候脚本 + Jupyter 通道，
任何一环改版就全体失效，而 BYOK 用户的账号你无法远程排障。CompShare 是
`Create → Describe → RunCommand → Delete` 四步直路。

**为什么还留着 AutoDL**：医学影像/组学的中文教程默认都是它，BYOK 最大的摩擦是
「用户有没有账号」。已有账号的用户零教育成本，保留成本也接近于零。

失败会自动换家：通道不可用 / 缺货 / 凭证错误 → 试下一家；**余额不足和超时不换**
（换家也没用，得先解决钱或缩小数据）。

---

## 5. 自定义大模型（OpenAI 兼容）

界面上的「供应商 / 接口地址 / API Key / 模型名称 / 高级配置」在这层对应：

| 界面字段 | 配置键 | 说明 |
|---|---|---|
| 供应商 | `llm.provider = "custom"` | 内置 8 家 + 自定义兜底 |
| 接口地址 | `llm.custom.base_url` | 可贴到 `/chat/completions`，会自动去掉 |
| API Key | `llm.custom.api_key` | 展示时自动遮成 `sk-t****78` |
| 模型名称 | `llm.custom.model` | 如 `gpt-4o`、`qwen2.5-72b` |
| 工具调用 | `tool_call` | 关掉后传 `tools` 直接报错，不静默忽略 |
| 图片输入 | `vision` | 关掉后带 `image_url` 直接报错 |
| 思考模式 | `reasoning` | 标记用，不额外改协议 |
| 输入/输出上限 | `max_input_tokens` / `max_output_tokens` | 输出上限会自动夹住 `max_tokens` |

内置国产服务商（地址已核验 2026-11）：DeepSeek 官方、硅基流动、阿里百炼、
共绩算力、优云智算模型广场、蓝耘元生代、火山方舟、智谱。

**调用前默认脱敏**：`chat()` 会把每条消息过 `Desensitizer`，命中数通过
`LLMReply.scrubbed` 回传。vision 消息只洗文本片段，图片里的 PHI 需 OCR + 人工复核。

---

## 6. PHI 脱敏网关（`desensitize.py`）

- 替换：姓名 / 身份证 / 手机号 / 邮箱 / 住院号 / 卡号
- 日期：**统一偏移**而非删除，随访间隔、生存时间差全部保住
- 映射表只留本地，绝不进上传清单
- 二进制文件（DICOM、切片）不动——影像脱敏请走 `medtools.dicom2nii` 的 anonymize

任务级：`contains_phi=True` 时，文本类输入文件（csv/tsv/txt/json/md）在上传**之前**
整体洗一遍，`TaskResult.scrubbed` 报告替换了多少处。

---

## 7. 成本口径

- 4090 约 1.88 元/时，3090 约 1.32 元/时（AutoDL 2026-11 官网价，CompShare 略有差异）
- 估算含 **1.5 倍开机系数**（装环境 + 传数据也计费，不是按 GPU 利用率）
- 一次影像组学实验 20–40 GPU 小时 ≈ 40–80 元
- 所有任务强制 `max_hours`，到点强杀，`finally` 里无条件释放

---

## 8. 模块清单

| 文件 | 职责 |
|---|---|
| `local_exec.py` | 硬件探测（nvidia-smi + 内存 + bash）+ 本地执行器 |
| `router.py` | 本地/云端决策，产出带人话理由的 `RouteDecision` |
| `execute.py` | 统一入口：派发、PHI 预洗、失败换家、结果汇总 |
| `provider.py` | 平台抽象：能力声明、错误归一、任务打包（小文件内联，大文件只留引用） |
| `storage.py` | **GB 级数据通道**：S3 兼容对象存储 + 分片 + 断点续传 + 预签名下载 |
| `compshare.py` | UCloud 签名 + 四个 Action + exec 快路径 + 账户状态 |
| `autodl.py` | AutoDL 客户端 + Provider 适配（守候通道） |
| `runner.py` | AutoDL 守候通道编排（start_command + Jupyter） |
| `llm.py` | 国产大模型统一调用 + 自定义配置 + 能力开关 |
| `desensitize.py` | PHI 脱敏网关 |
| `config.py` | 凭证与策略（`~/.kunai/compute.json`，环境变量优先） |
| `cli.py` | `python -m medcompute doctor / run / llm / set` |
| `test_routing.py` | 20 条契约测试，`python medcompute/test_routing.py` 直接跑 |
| `test_storage.py` | 44 条通道测试（含假 S3 服务），`python medcompute/test_storage.py` |

---

## 8.1 GB 级数据怎么上去（`storage.py`）

命令内联上限 256 KiB，300 MB 的切片 base64 后是 400 MB，差三个数量级。所以大文件
走外部通道，命令里只留「去哪拿」。

| 通道 | 传输 | 实例内怎么读 | 适用 |
|---|---|---|---|
| `inline` | base64 进命令 | 已落盘 | < 150 KB 的脚本/参数 |
| `shared` | 不传 | 软链到共享盘路径 | 医院 NAS、同区 CFS |
| `s3` | 分片上传对象存储 | 预签名 URL + `curl` | GB 级切片、组学矩阵 |

**为什么上传走 SigV4、下载走预签名 URL**：实例里不一定装了 rclone 或 AWS CLI，
也不该把 AK/SK 塞进云主机。预签名 GET 自带授权、有寿命，一条 `curl -L -o` 就能取。

覆盖 US3、OSS、COS、MinIO（都是 S3 兼容）。三项工程细节：

- **先传数据再开卡**：`execute._stage()` 在 `provider.create()` 之前完成，传 2 GB
  半小时里不该同时在付显卡钱
- **断点续传**：`uploadId` 与已完成分片存在 `state_dir`，进程被杀后重跑接着传
- **去重**：对象上记 `x-amz-meta-sha256`，同内容重复上传直接跳过

配置与自检：

```bash
export KUNAI_S3_ENDPOINT=https://s3-cn-wlcb.ufileos.com
export KUNAI_S3_REGION=cn-wlcb
export KUNAI_S3_BUCKET=your-bucket
export KUNAI_S3_ACCESS_KEY=<UCloud 公钥>
export KUNAI_S3_SECRET_KEY=<UCloud 私钥>

python -m medcompute storage           # 看配置（密钥打码）
python -m medcompute storage --verify  # 真实传一个 64 KB 再下载比对
```

`--verify` 是**唯一能验证签名正确性的手段**——假 S3 服务只能验证流程，验不了
SigV4 算法本身。配好凭证第一件事就跑它。

代码里用路径传大文件，不要用 `files`：

```python
res = TaskRunner().run(
    "python train.py --data inputs/tiles",
    files={"train.py": open("train.py","rb").read()},   # 小文件
    paths={"inputs/tiles": Path("D:/slides/tiles")},     # GB 级，走 storage
    profile=TaskProfile.gpu_task(24, 1.0, contains_phi=True),
)
res.staged   # [{'name': ..., 'mode': 'url', 'size': ..., 'sha256': 'xx'}]
```

---

## 9. 已知限制

1. **exec 只支持 CPod 容器实例**：非 `cpod-` 前缀的实例会返回 `226656`，这里归一成
   `ErrorKind.CHANNEL` 并自动换家，而不是让上层看到一串数字。
2. **命令内联上限 256 KiB / 输出 1 MiB**：超过走 `storage`，`pack_task` 超限直接报错，
   不静默截断。
3. **远程命令不自动重试**：CompShare 明确写了失败可能已执行、不会回滚。
4. **Windows 无 Git Bash 时**只能跑单行命令，多行脚本会明确报错（不静默改写成 cmd 语法）。
5. **价格是估算**：`GPU_CATALOG` 取 AutoDL 公开价，实际以所选平台账单为准。
6. **CompShare 没有余额接口**：官方 API 索引 60 余个接口里不含账户余额，`balance()`
   返回 -1 表示「查不到」而非「余额为负」。新代码用 `account_status()` 拿结构化结果，
   界面引导用户去控制台；余额不足时提交任务会返回明确错误，不会静默失败。
7. **对象存储不做生命周期管理**：传上去的切片要自己在桶上配规则清理，kunai 只负责传和取。
