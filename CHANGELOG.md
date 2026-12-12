# 变更记录

本项目遵循语义化版本。版本号**只在** `webapp/pyproject.toml` 的 `project.version` 写一次，
所有产物命名与界面展示都从其读取（见 `release/common/version.py`）。

## [Unreleased] · 2026-12-05 证候同义归并：做了严格版，但**这份数据几乎没有可归并空间**

上一节末尾提的「证候标签同义归并」做完了，结论和预期不同，如实记录。

### 一、先纠正一个误判

我原以为证候标签碎片化严重（309 个标签只有 136 个达 ≥5 例）。实测拆开看：
**173 个低频标签合计只有 290 条，占总体 6%**——这是长尾分布，不是同义冗余。
「气血两虚证」与「气血亏虚证」这类真正等价的写法，全库只有 4 对。

### 二、按字符串 contains 归并是错的

最初想直接用权威词表做 `contains` 匹配，实测会把 42 个含病位的标签错误并入无病位的正名：

| 被并入 | 并入到 | 为什么错 |
|---|---|---|
| 心气滞血瘀证 | 气滞血瘀证 | 前者多病位「心」，不同证 |
| 胃气滞血瘀证 | 气滞血瘀证 | 病位不同 |
| 肝气滞血瘀证 | 气滞血瘀证 | 病位不同 |

### 三、改成「病位 + 病性」双层签名，且必须整名解析干净

归并键 = `(病位签名, 病性签名)`，两者都相同才合并。三条硬约束：

1. **病位必须隔离**：先扣病性片段再抽病位（病性词常自带病位，如「肾阳虚」「肝胆湿热」）；
2. **同义组优先于原子词**：「气血亏虚」必须先归一成「气血两虚」，否则会被「亏虚」这种通用尾巴先吃掉；
3. **残余不为空则不归并**：「血虚风燥证」扣掉「血虚」还剩「风燥」，说明病性词表没覆盖，此时按「血虚」归并会把两个不同证并成一个。

第 3 条让我把一个被误杀的证候捞了回来：「阳虚痰凝证」= 阳虚 + 痰凝，两个都是真实病性，
补进词表后能完整解析，不该被当成「残余」。

### 四、实测结果

| 项 | 值 |
|---|---|
| 证候标签 | 309 |
| 归并后可解析 | 145 |
| **实际合并** | **4 对**（血瘀热毒证→热毒血瘀证 等） |
| hit@1 / hit@3 | 49.0% / 74.0%（与归并前**完全相同**） |

**指标没有变化**。因为归并掉的 4 个标签本来就在低频长尾里，没有影响任何达到 ≥5 例门槛的类别。

### 五、这条路的真实边界

要提升 hit@1，缺的不是算法也不是归并规则，而是**同义标注本身**。
现状是 143 个病性签名各自唯一——说明库里每个证候只被写了一次，没有冗余可清。
真正该做的是**补标**（把同一证候的不同说法标注出来），或者换一个标注更规范的数据源。

同义归并的代码留着，因为它正确、可核对、且当数据变规范后立刻生效；
``synonym=False`` 可关闭，映射结果逐条返回在 ``channels.证候.synonym_pairs``。

### 六、改了什么

- `formula_db.py`：新增 `_NATURE_ATOMS` / `_NATURE_SYNONYMS` / `_POSITION_TERMS`、
  `_natures / _parse_natures / _positions / _canonical_syndrome / synonym_map`；
  `predict(..., synonym=True)` 增加归并开关。
- `tests/test_formula_predict.py`：新增 6 条，含「病位不同不得归并」「残余不为空不得归并」
  「映射生成必须确定性」这类守卫。

## [Unreleased] · 2026-12-05 方剂贝叶斯预测改口径：证候/治法拆通道，hit@3 60% → 74%

接上一节：术语库接入后，`formula_db.predict` 的标签口径问题暴露出来。改了三处。

### 一、原实现的标签是混的

`Syndromes_in_Chinese` 字段名叫证候，实测里面混着三种东西：

| 类型 | 条数 | 例子 |
|---|---|---|
| 证候 | 4,762 | 气血两虚证、风寒湿凝滞筋骨证 |
| 治法/功效 | 5,613 | 补气养血、活血化瘀 |
| 病名 | 16 | 肝癌、肺癌 |

把「肝癌」和「气血两虚证」放进同一个后验里竞争，在临床上没有意义；而 1,439 个治法标签
把真正的证候概率压得更低。现在按权威词表分桶，**只有证候与治法分别建模**，病名只统计不建模。

### 二、治法标签必须拆到原子

治法在库里碎裂得厉害：「活血化瘀」「活血祛瘀」「行血散瘀」是三个字符串，各出现一两次，
全都过不了「≥5 例」的门槛，等于没有标签。新增 `_THERAPY_ATOMS`（约 90 个核心治法词），
把复合短语拆到「活血 / 清热 / 止痛」这一层——分布立刻健康（清热 530、活血 233、止痛 230），
而且这一层正好是教材里治法的基本单元，不是为凑数硬造的。

### 三、普通 NB 在方剂上有结构性偏差

条件概率 P(药|类) 全部 < 1，每味药贡献一个负项。哪一类与输入方「共同药味更多」，
反而可能被扣得更狠——实测补益方上「活血」能挤到第二位（当归在活血类 64/204 vs 益气类 43/205）。

改进只做一件事：给似然乘上药味的特异性权重 `idf(h) = log(1 + N/(1+df(h)))`。
泛用度高的药（当归、甘草）权重被压低，特征药（红花之于活血、黄芪之于补气）被抬高。
仍是朴素贝叶斯，只是特征权重不再是常数 1。

### 四、效果（同一份数据，同一切分）

| 通道 | 原实现 | 拆通道 + 普通 NB | 拆通道 + 特异性加权 |
|---|---|---|---|
| 证候 hit@1 / hit@3 | 43.5% / 60.0% | 45.0% / 66.0% | **49.0% / 74.0%** |
| 治法 hit@1 / hit@3 | —（混算，无意义） | 27.0% / 53.0% | **33.0% / 63.0%** |

顺带修了留一法的实现缺陷：原版抽中的方仍留在训练统计里（只跳过「该类仅 1 例」的情况），
hit1 被高估。现在按方整体剔除，两种口径都评，`hit1_plain` 与 `hit1` 一起返回——
「改了到底有没有用」不靠主观判断。

### 五、改了什么

- `formula_db.py`：新增 `_label_vocab / _term_kind / _therapy_atoms / _herb_idf / _fit_predict`，
  `predict(herbs, top, label)` 返回 `channels{证候,治法}` + `label_breakdown` + `vocab`；
  顶层保留 `rows/n_classes/hit1/hit3` 兼容老调用方。
- `api/tools.py`：`/formula-db/predict` 增加 `label` 查询参数（auto / 证候 / 治法）。
- `pages_formuladb.js`：预测结果改双通道分色渲染，附标签分桶明细。
- `tests/test_formula_predict.py`：13 条契约，含「补益方不得预测成活血」「清热解毒方要出清热治法」
  这类医学合理性守卫，以及「tfidf 不得比 plain 差」的自证条款。

### 六、边界

hit@1 49% 意味着**一半情况下 top1 是错的**——这个数字由 6,262 首带标签方剂决定，
不是算法问题。用法应是「看 top3 里有没有对的方向」，不是直接采信 top1。
证候标签本身带误差（同一证候多种写法），真实上限比这个数字更低。

**一个必须说清的失败案例**：血府逐瘀汤（桃仁红花当归川芎赤芍牛膝柴胡枳壳）
治法通道给出「活血 98.2%」正确，但证候通道 top1 是「伤损筋骨证」，错了。
查过原因：全库含 ≥7 味相同药方的只有 8 首，它们的标签互相矛盾
（心神不宁证 ×2、活血祛瘀 ×2、阴虚火旺证、气滞血瘀证、气虚血瘀证各 ×1）。
也就是说**这一块数据本身没有可学的信号**，模型退回到药味部分重合的骨科方去了。
这不是加权能解决的问题——8 首方教不出正确证候。要在这种方上给出可靠证候，
需要的是补充同类方的标注，不是换算法。

## [Unreleased] · 2026-12-05 中医传承辅助平台库解密接入：656 证候 / 848 治法 / 8,523 化合物

原来 `localdb.py` 对 `TcmHeritage.db` 的处理是「加密库，按用户要求直接放弃」。这次反解出来了。

### 一、加密方案：不是 SQLCipher，是页级整页异或

```
C[i] = P[i] XOR K           K = 1024 字节，按页循环
K    = 原文件第 2 页（offset 1024..2047）的密文
     = 该页明文（全零空页）本身
```

证据链：两库前 3.12 MB 字节 99.54% 相同（最长连续同段 2,881,581 B）→ 同位置异或得到可读
明文差分 → 密文自比在周期 1024 吻合 0.5956、4096 骤降 → 以 `SQLite format 3\0` 反推密钥，
解出第 2 页恰好全零。

### 二、一个必须承认的缺口：首页是坏的

真实 SQLite 第 1 页（100 B 文件头 + `sqlite_master` 根页）在库里**缺席**，被那个全零页
顶替，页号整体后移 1。补头后 sqlite3 仍报 `malformed`。加上页头第 0 字节（页类型）被上一轮
写入擦成 `0x00`，最终解析器只能走「单元格数 + 指针表」硬解，**不依赖页类型、不做 B-Tree 下钻**，
并且只处理完全落在页内的单元格——跨页溢出的记录会跳过，数量在返回值里如实计数。

### 三、产出

| 项 | 规模 |
|---|---|
| 还原表结构 | 34 张（`schema()`） |
| 证候 | 656（含释义内嵌抽取，已削「适用于」类动词前缀） |
| 治法/治则 | 848（治则不都带「法」字：益火消阴、壮水制阳、宣通三焦） |
| 腧穴 + 归经 | 362 |
| 西医病名 + ICD | 735 |
| 化合物 | 8,523（CAS 可解析 6,692，其余留空不猜） |

### 四、改了什么

- **新增** `webapp/app/heritage.py`：解密、页解析、DDL 还原、术语/化合物抽取、只读查询；
  带 CLI `python -m app.heritage decode <加密db> <输出>`。
- **新增** `webapp/app/api/heritage.py`：`/api/heritage/*` 八个端点；数据缺位返回 503 并附生成命令。
- **新增** `webapp/static/assets/pages_heritage.js` + 路由 `#/heritage`：术语 / 化合物 / 词表校验三页签。
- **新增** `packages/medtcm/medtcm/term_check.py`：拿权威词表校规则表证候名，四级匹配
  （exact/contains/fuzzy/loose），**只采纳 ≥0.8 的，fuzzy 一律不改名**。
- **改** `localdb.py`：`catalog()` 增加 `heritage` 规模块，docstring 不再说「放弃」。
- **改** `api/syndrome.py`：`/meta` 附 `vocab` 报告；新增 `/vocab`、`/principles`。
- **改** `tcm_hub.py`：新增工具卡「中医术语库」；「针灸取穴」由 plan 升 partial（腧穴可查，配穴规则仍缺）。
- **测试**：`tests/test_heritage.py`（17 条契约）+ `tests/heritage_smoke.js`（11 条前端冒烟），全绿。

### 五、顺带修掉的两个真 bug

1. `/api/heritage/herb/{name}.csv` 与 `/herb/{name}` 撞同一路径参数，`甘草.csv` 被整段当药名 → 404。
   改成 `/herb_export/{name}.csv`。
2. `Content-Disposition` 直接塞中文文件名，Starlette 用 latin-1 编码头 → `UnicodeEncodeError`。
   改成 RFC 5987 `filename*=UTF-8''`。

### 六、边界

- 数据来自厂家预置知识库，个人科研检索可用，**公开发表/商业再分发前需确认版权**；
- `TcmDisease` / `Prescription` / `Consilia` 三张 DDL 里夹着索引页字节，字段可从上下文补齐但需人工核；
- 安装包本体（31.6 MB，InstallShield 16.0）的载荷熵 8.0、无内嵌 PE，**静态解不开**，
  因此 `data\heritage` 下的图片/模板拿不到，本次只接入两个数据文件。

## [Unreleased] · 2026-11-29 云端训练真的跑通了：29 秒、¥0.01、CUDA 指标回传

```
开始 19:06:41   结束 19:07:10   用时 29.0s
status: done | where: cloud | ¥0.01
outputs: ['metrics.json']
metrics: {"epochs":1,"n":40,"batch":8,"device":"cuda","in_channels":1,"mode":"2d"}
epoch 1/1 loss=0.7378 acc=0.2750
```

### 一、关键发现：守候通道在这个平台上不成立

原来照 Jupyter 守候通道实现（上传 run.sh → start_command 等 `go` 文件 → 跑）。实测两台实例后确认不成立：

1. **Jupyter 与 SSH 看到的不是同一套文件系统**。通过 Jupyter 传到
   `/root/autodl-nas/kunai/jobs/<id>/` 的 `run.sh`/`go`，`ssh` 进去 `ls` 同一路径看不到；
   `start_command` 自己写的 `state.txt`，Jupyter 也看不到。**"传文件给对方读"这个前提是错的。**
2. **镜像里 `python` 不在非登录 shell 的 PATH**。`bash run.sh` 里 `python job.py`
   直接 `command not found`；要 `bash -lc`（登录 shell 激活 conda）或显式
   `export PATH=/root/miniconda3/bin:$PATH`。
3. 另外 `POST /api/contents` 被网关返 **HTML 首页**（真 API 在 `/jupyter/api/contents`）——
   早期把 HTML 当成"实例还没起来"，白等过几轮 240 秒。

### 二、改成 SSH 通道（`medcompute/ssh_runner.py`）

`pscp` 传文件 → `plink -ssh` 执行（`bash -lc`）→ `tar|base64` 打包回产物。
后端自动选：Windows 用 PuTTY 的 plink/pscp（PATH 找不到就查 `C://Program Files\PuTTY`），
Linux/macOS 用 ssh/scp + sshpass。首次连接从拒绝信息里取 `SHA256:` 指纹后重试
（等价 paramiko 的 AutoAddPolicy，而本机装不上 paramiko）。

`AutoDLProvider.run_remote` 现在默认走 SSH；Jupyter 守候通道保留为回退，
但它已不是主路径——这一点写进了 docstring，免得后人再照它调。

### 三、顺手修的三处

* `release` 要等关机完成才生效：新增 `_terminate()`，先确认 `shutdown` 再释放、失败重试。
  实测漏掉一次会留一个 shutdown 实例（不烧钱但占配额）。
* 卡型无货自动降级：`ComputeJob` 支持候选列表（4080S-32G → 4090-48G → …），
  单档 120 秒起不来就换。实测遇到过 300 秒一直 `creating` 的卡型。
* 行尾归一：Windows 的 CRLF 会让 bash 把 `job.py\r` 当文件名
  （报 `can't open file 'job.py'`，看着像脚本没生成）。`to_bash` 与 `_put_file` 都做归一。

### 四、这一轮的账

余额 ¥10.00 → **¥9.27**（共 ¥0.73，其中多次失败尝试各花几分钱）。**当前 0 实例。**

### 五、验证

| 项 | 结果 |
|---|---|
| 真实云端 | **done / cloud / 29.0s / ¥0.01 / device=cuda** |
| `test_compute_ssh.py` | **5 passed**（产物前缀、坏包不抛、必填校验、snapshot 字段、CRLF） |
| `test_compute_provider.py` | 23 passed（含 Jupyter 前缀与代理策略两组回归） |
| 实例清理 | 每次尝试后核对 `instance/list`，最终为 0 |

改动：`packages/medcompute/{ssh_runner.py 新, autodl.py, runner.py, provider.py}`、
`app/compute_jobs.py`、`tests/test_compute_ssh.py 新`。

## [Unreleased] · 2026-11-29 拿真钱试了一次：云端训练卡在实名认证，另修三处缺口

账户充了 ¥10 后做真实开卡尝试。**没有开成实例**，但试出了三个「从没真跑过就永远发现不了」
的缺口，全部修掉并加了回归。

### 一、三个缺口（按出现的顺序）

| # | 现象 | 真因 |
|---|---|---|
| 1 | `TypeError: run_remote() got an unexpected keyword argument 'staged'` | `execute` 会传 `staged`，AutoDL 覆写的方法漏了这个参数。堆栈指向框架内部，看起来像平台故障 |
| 2 | `[RecordNotFoundError] 算力配置规格不存在` | 路由给的是 `3080Ti`，而平台只有 6 个规格 ID；`GPU_SPECS.get(k, k)` 把卡名原样当 UUID 传了上去 |
| 3 | `[TORealName] 未完成实名认证` | 账户未实名。AutoDL Pro API 的硬门槛，文档首段就写了 |

前两个是代码问题，已修：

* `run_remote` 补齐 `staged`，并在收到 staged 时**明确拒绝**（守候通道不支持对象存储分片）。
  静默忽略会让远端缺文件，报一个看不出原因的 FileNotFoundError。
* `GPU_SPECS` 按官方附录补齐路由层卡名 → 规格 ID 的映射（向上就近：3080Ti/3090 → `v-32g-p`，
  A800/H800 → `h800`），并且**找不到映射就抛错并列出可选规格**，不再透传。
* 新增 `ErrorKind.REALNAME`：未实名与凭证无效的处理动作完全不同（一个去实名、一个换 token），
  混在 `AUTH` 里会指导用户去做错的事。

### 二、这一次的账

| 项 | 结果 |
|---|---|
| 实例 | **0 个**（从未创建成功，已查 `instance/list` 核对） |
| 扣费 | **¥0.00**（余额仍 ¥10.00） |
| 失败原因 | `[autodl/realname] 未完成实名认证,认证后才可使用` |

也就是说：**「跑通后关掉实例」这件事没有机会发生——因为实例一次都没开成**。
没有残留实例需要清理，也没有产生费用。

### 三、验证

| 项 | 结果 |
|---|---|
| `test_compute_provider.py` | 16 → **21 passed**（+5：staged 参数、staged 明确拒绝、卡名全覆盖、未知规格报错、实名独立归类） |
| `test_compute_provider + jobs + advice` | **60 passed** |

其中 `test_every_routed_gpu_has_a_platform_spec` 当场抓出一个漏项（`H800` 没映射）——
路由能选出 `H800`，`GPU_SPECS` 里只写了 `H800-80G`。

## [Unreleased] · 2026-11-29 一键跑打通：模板自带脚本，点运行就出指标

上一轮把算力「配进来」了（选型、路由、凭证），但真跑还要命令行。这一轮补上执行链，
并用真实凭证跑了一次端到端。

### 一、三个模板，按「能不能本地验证」分开标

| 模板 | 要显卡 | 验证程度 |
|---|---|---|
| 表格二分类（交叉验证） | 否 | **本机真跑通过**：200–300 例、AUC 0.94 |
| 影像分类（2D / 3D） | 是 | 仅语法与契约检查（本机无 torch） |
| LoRA 微调 | 是 | 同上 |

模板的 `verified` 字段会显示在界面上（「本机已跑通 / 仅语法校验」）。
把两个 torch 模板也标成"跑通"，等于拿 sklearn 的通过去担保一件没跑过的事。

### 二、修了四个「看起来能跑其实跑不了」的 bug

1. **把 Python 源码直接丢给 bash**：执行器要的是 bash 脚本，传 `.py` 内容得到
   `bash: syntax error near unexpected token '('`——看起来像脚本有问题，实际是包装层错了。
   新增 `to_bash()`，用 `<<'KUNAI_PY'`（引号包住结束符，否则 `$` 与反引号会被 shell 先展开）。
2. **产物写到 `outputs/` 之外**：执行器只回传 `outputs/` 下的文件，模板写
   `Path("metrics.json")` 到当前目录 → 跑成功了但结果拿不回来。三个模板统一 `OUT / "..."`。
3. **AutoDL 余额接口必须带 body**：`POST /wallet/balance` 不带 body 返回
   `RequestParameterIsWrong`（看起来像凭证问题），带 `json={}` 才 `Success`。
   `_call()` 现在对 POST 自动补空 body。
4. **余额为 0 时预演说「能走云端」**：`decide()` 只看通道存不存在，于是预演显示可上云、
   真提交被平台拒。现在预演会附「余额不足，实际提交会被拒绝」，提交阶段直接 400，
   不再让用户等一轮。

### 三、真实凭证实测（只到能到的地方）

用一个真实开发者 Token 跑通了：

* `doctor` → `✓ autodl: 凭证可用，余额 ¥0.00`
* `balance` → `¥0.00`，代金券 0 张
* GPU 模板提交 → **400「AutoDL 余额 ¥0.00，无法开卡。充值后重试」**（预检生效，不是训练崩了）

**余额为 0，所以开卡—传文件—拉产物这一段仍未真跑过。** 这不是代码问题，是账户没有余额；
代码路径已完整，但没有用它跑通过一次真实训练，就不把这一格算作已验证。

### 四、验证

| 项 | 结果 |
|---|---|
| `pytest`（开执行开关，全量，独占） | **1042 passed, 3 skipped, 0 failed** |
| `test_compute_jobs.py` | **16 passed**（渲染/编译、bash 包装、拒绝路径、本机真跑、API） |
| `compute_smoke.js` | 24 → **33/33**（含真跑一次并回显 auc、运行日志入口） |
| 实测本机任务 | 300 例 → `done`，9–10 秒，`metrics.json` 回传，auc 0.9365 |

改动：`app/compute_jobs.py`（新）、`app/api/compute.py`、`app/compute_service.py`、
`packages/medcompute/autodl.py`、`static/assets/pages_compute.js`、
`tests/test_compute_jobs.py`（新）、`tests/compute_smoke.js`。

## [Unreleased] · 2026-11-29 算力接进平台：配一次 AutoDL，之后用到 GPU 就不再碰环境

`packages/medcompute` 早就写好了（AutoDL / CompShare 通道、本地优先路由、守候通道执行），
但**平台里一行都没接**：没有配置入口、没有状态、没有选型建议。用户要么去翻命令行，
要么根本不知道要显卡的任务为什么跑不了。这一轮把它搬进科研工作台。

### 一、修一个「自检命令自己先失败」的 bug

`python -m medcompute doctor` 在仓库根目录报 `No module named medcompute`——
`packages/` 不在 `sys.path`，而所有「怎么配 AutoDL」的说明都从这条命令出发。

现在有 `compute.py`（注入路径后转给 CLI）与 `kunai compute ...`。
CLI 的提示文案也全部改成 `python compute.py set autodl --token ...`，
不再让用户照抄一条注定失败的命令。

### 二、`doctor` 从「实例化失败」变成能指路

两处叠加的问题：

1. `provider.REGISTRY` 只在模块被 import 时登记平台，而**没有任何模块负责 import**。
   `doctor` 先问「配置了哪些平台」，拿到空注册表 → 每个平台都报「实例化失败」；
   而 `providers` 子命令因为自己 import 了，反而是好的。**最该先跑的命令，是唯一坏的。**
2. `registry.build()` 里 `except Exception: continue` 把原因全吞了。

现在 `ensure_builtin()` 逐个平台惰性导入（逐个判断，不能「有一个已注册就整体跳过」——
那会让第二个平台永远进不来），`build(errors=...)` 收集原因，`doctor` 打印真实信息：

```
✗ autodl: [AuthorizeFailed] 登录超时，请重新登录 (request_id=09d3...)
```

### 三、AutoDL 的错误终于能被「换家」逻辑识别

`execute.py` 的跨平台兜底只认 `ComputeError.kind`，而 AutoDL 抛的是自己的 `AutoDLError`，
于是凭证错、缺货、配额满全被当成未知异常直接上抛——**跨平台兜底形同虚设**。
新增 `as_compute_error()`：`AuthorizeFailed → AUTH`、余额 → `BALANCE`、库存 → `CAPACITY`、
配额 → `QUOTA`，并保留 `request_id`（提工单要用）。

### 四、平台侧三件事（`/api/compute/*` + `#/compute`）

| 路径 | 回答 |
|---|---|
| `GET /status` | 本机硬件、云端凭证健康（**真查一次余额**）、五类任务的路由预演 |
| `POST /setup` | 写 token（字段白名单）→ 立刻回连 → 分别返回「已保存」与「校验结果」 |
| `POST /advice` | 数据摘要 → 显存/内存/存储/机时/费用 + 卡型 + 镜像依赖组合 |
| `GET /cards` | 卡型目录（价格注明是目录价） |

`advice` 的输出就是用户要的四段：**推荐项 / 选择理由 / 适用场景 / 成本与性能权衡**，
外加备选（省钱档、稳妥档）与 `assumptions` 假设清单。

估算用「经验基准 × 规模缩放」，不是从参数量逐层推：选型阶段网络结构还没定，
逐层推出来的数看着精确、实际偏两倍。基准写在返回值里（`vram_basis`），
让读的人知道数从哪来、什么时候不准。

### 五、这一轮自己踩回来两个错

* **纯 CPU 任务推荐了显卡**：表格任务估出 0 显存，却因 `vram_buy = 0×1.25+1` 兜底成 1 GB，
  于是选中了最便宜的那张卡，而理由栏还写着「瓶颈在 CPU」。现在是 `vram<=0 → 不选卡`。
* **表格任务套了影像的存储公式**：1800 例算成 240 GB（用 `n_slices` 默认 100 层去乘）。
  表格按「行×列×8B×副本数」，现在 ≤20 GB。
* 另外 3D 显存曾按「单通道体素 ×12」算，128³/batch2 只得 0.3 GB——漏了特征图通道维度。
  改经验基准后为 10 GB（基准配置写在 `_VRAM_BASE`）。

### 六、验证

| 项 | 结果 |
|---|---|
| `pytest`（开执行开关，全量，独占） | **1026 passed, 3 skipped, 0 failed** |
| `test_compute_provider.py` | **16 passed**（注册表惰性加载、错误映射、入口可照抄） |
| `test_compute_advice.py` | **23 passed**（四段结构、CPU 不推卡、立方缩放、白名单） |
| `compute_smoke.js` | **24/24**（真渲染、真点估算、换任务类型字段跟着变） |
| `tools_smoke.js` | 25 → **26/26**（工具面板含「算力与选型」） |
| 实测 `python compute.py doctor` | 本机 8 核/16G/无独显；未配凭证时明确给下一步 |
| 实测 `set autodl --token 假值` | 写盘成功 → doctor 返回 `[AuthorizeFailed] ... request_id=...` |

改动：`compute.py`（新）、`kunai.bat`、`packages/medcompute/{provider,execute,autodl,cli}.py`、
`app/compute_service.py`（新）、`app/api/compute.py`（新）、`app/main.py`、
`static/assets/pages_compute.js`（新）、`pages_chat.js`、`app.js`、`index.html`、`style.css`、
三份测试（`test_compute_provider.py`、`test_compute_advice.py`、`compute_smoke.js`）、
`docs/arch/算力接入.md`（新）、`docs/arch/index.md`、`ARCHITECTURE.md`。

## [Unreleased] · 2026-11-29 中医药与透析知识库拆成科研工具：侧栏只留主线

侧栏撤掉「中医药工作台」与「透析知识库」两个一级入口，功能改由科研工作台承载。
不是把页面藏起来，而是**把 38 个场景摊平成 22 张能点开的工具卡 + 16 张待建卡**。

### 一、侧栏的判据变清楚了

侧栏只放「每天要用、且能直接产出成果」的主线（作图、统计、机器学习、科研工具、研究方案）。
领域工具占一级导航，会让人以为平台分了「透析子系统 / 中医药子系统 / 主线」三套，
而实际主线只有一条——从数据到论文。

路由全部保留：`#/tcm`（改名**中医药能力总览**，只放地图与登记表）、`#/hd`、
以及新增的 `#/syndrome`。旧书签不 404。

### 二、摊平：`tcm_hub.tools()` + `GET /api/tcm/tools`

37 个场景 + 证候测量（它不是场景，是一条完整方法学，漏掉就等于把最硬的工具藏起来），
按 `runnable / pending` 两组输出。分组**只看 `entry` 存不存在，不看 `status`**：
`partial` 可以有入口（能跑但要人补一步），没有入口的一律进「待建」并写明缺什么。

入口三处：顶栏「工具选择」面板（中医药组给 5 条预览 + 「全部 22 个工具 →」）、
资源栏「中医药工具」抽屉（按能力域分组，含待建区）、以及证候测量的独立页 `#/syndrome`。

### 三、拆分时抓出两个死链

`#/formuladb`（真实路由是 `formula-db`）与 `#/qa`（站内根本没有这个页面）。
两者都写在能力域里、状态还标着「部分可用」——点一次「未知页面」，这一整栏就废了。

所以新增的不变式是：**`entry` 必须命中前端 `app.js` 的真实路由**，
由 `test_tcm_platform.py` 读源码逐条核验。另外「中草药 · 质量评价」的 `needs` 原来是空的
（注释写「同药物研发 · 质量控制」），卡上只显示自己的 `needs`，已按同一套补全。

### 四、验证

| 项 | 结果 |
|---|---|
| `pytest`（开执行开关，全量，独占） | **987 passed, 3 skipped, 0 failed** |
| `test_tcm_platform.py` | 27 → **35 passed**（+8：覆盖、按 entry 分组、死链、待建写缺什么、证候测量、侧栏不挂、API） |
| `tools_smoke.js` | **25/25**（新） |
| `syd_smoke.js` | 34 → **33/33**（改走 `#/syndrome`；删 3 条页签断言、加 2 条入口断言） |
| `tcm_smoke.js` | 27 → **29/29**（+2：标题已改名、写明工具已拆到工作台） |
| `hd_smoke.js` / `workbench_smoke.js` / `dom_smoke.js` | 50/50 · 143/143 · 207/207 |

改动：`app/tcm_hub.py`、`app/api/tcm.py`、`static/index.html`、`static/assets/app.js`、
`pages_tcm.js`、`pages_syndrome.js`、`pages_chat.js`、`wb_ext.js`、`style.css`、
`tests/{test_tcm_platform.py,syd_smoke.js,tcm_smoke.js,tools_smoke.js}`、
`ARCHITECTURE.md`、`docs/arch/{中医药统一支撑能力.md,血液透析知识增强.md}`。

## [Unreleased] · 2026-11-29 四端一致性自查：清单成了真的前置校验，web 镜像有了版本标签

原始清单里欠的一项。核了一遍 `release/`，发现三处「看着齐、其实只靠人记」：

### 一、`assets_manifest.json` 谁都没在读

它自己的注释写着「维护此文件是 release 构建的前置校验依据」，但没有任何构建脚本
引用它——只有人看。清单一旦没人执行就会退化成过时文档：新目录忘了 include、
含患者数据的目录忘了 exclude，都无人报警。

现在有 `release/common/assets_manifest.py`（`check()` + CLI），四端构建**第 0 步**
都会跑：缺路径、include/exclude 重叠、红线目录（`data`/`var`/`pretrain`/`_archive`）
从 exclude 里消失、清单版本与 pyproject 漂移，任一即阻断。

### 二、web 端的版本是手抄的

桌面三端都从 `release/common/version.py` 取版本；web 端却在 Dockerfile 注释和
compose 里**各写一遍 `0.2.0`**，镜像也没有版本标签——容器跑的是哪版说不清。

现在 `ARG KUNAI_VERSION` → `LABEL org.opencontainers.image.version` → `ENV`，
compose 用 `${KUNAI_VERSION:-...}` 传，新增 `release/web/build.sh` 一键构建。
查版本：`docker inspect --format '{{ index .Config.Labels "org.opencontainers.image.version" }}' kunai-web`。

### 三、这些规则此前零测试

新增 `webapp/tests/test_release_layout.py`（19 项）：四端入口与 README、构建脚本
fail-fast（`set -euo pipefail` / `ErrorActionPreference=Stop`）、版本单一来源、
镜像标签、compose 不写死数字、清单与磁盘一致、红线目录、以及**校验器自身的负例**
——一个永远返回「通过」的检查等于没检查。

### 验证

| 项 | 结果 |
|---|---|
| `test_release_layout.py` | **19 passed** |
| `python release/common/assets_manifest.py` | `assets_manifest OK`（exit 0） |
| `pytest`（开执行开关，全量） | **970 passed, 3 skipped, 0 failed** |

## [Unreleased] · 2026-11-29 补来源：10 条边改指向，8 个新来源全部标「待核」

前几轮把「15 条出处与等级不符」逐条定了处置，这一轮执行其中的「补原始研究」。

### 改了什么

8 个来源（S6–S13）入库，10 条边改指向——**出处换了，结论没动**：

| 新来源 | PMID | 设计 | 接过的边 |
|---|---|---|---|
| S6 | 8894129 | 前瞻 24 例 | 剪切力异常 → 吻合口 |
| S7 | 30942634 | 临床 + CFD | 内膜增生 ← 剪切力异常 |
| S8 | 22020525 | 人病理 | 内膜增生 ← 微炎症；微炎症 → 内膜增生 |
| S9 | 21781173 | 人病理 | IL-6 ↔ 内膜增生 |
| S10 | 28449305 | 队列 318 例 | 炎症 → 失功；低白蛋白 → 失功 |
| S11 | 36140317 | 队列 178 例 | PLR → 通路失功 |
| S12 | 40301056 | 队列 78 例 | 钙磷乘积 → 钙化 |
| S13 | 18228158 | 前瞻 81 例 | D-二聚体 → 血栓事件 |

出处与等级不符：**15 → 2**（10 补来源、3 删除；余「通路相关住院」缺 USRDS 类数据、
「远红外线」待查共识条目）。

### 三件不能含糊的事

1. **8 个来源全标 `verified: false`**：书目只经一次检索（PubMed 记录页或第三方索引转引），
   未多源核对；条目内容一个字没读。离线清单因此多一节「补录：新增来源（10 个，
   书目与条目均待核）」——换来源不等于核过了。
2. **一条边的证据等级跟着证据降了**：剪切力定位在吻合口，原标「机制研究」，
   但唯一找到的支持是 24 例临床前瞻（Hofstra 1996），只能算「队列」。等级跟证据走，
   不跟愿望走。
3. **D-二聚体的反证据仍留在记录里**（PMID 31705787，290 例校正后无关联）。
   来源换了不等于可以删掉反证据。

### 测试口径跟着改

`resourcing_plan`（待办）与 `_resourcing`（决策记录）从此不是一回事：已补来源的条目
会从待办消失，但仍在记录里。四处测试从「遍历待办」改为「遍历决策记录」，
并新增第三种状态校验：**`resolved` 的边必须在图上、且不再不符**——标了已解决其实没动，
是这类改动最容易犯的错。

### 验证

| 项 | 结果 |
|---|---|
| `test_hd_kg.py` | 56 → **56 passed**（改口径 6 处，未加数量） |
| `hd_smoke.js` | **50/50** |
| 图谱 | 59 实体 / 74 边 / 13 来源 / 无孤立节点 / 载入告警为空 |
| 报告 | `edges_total=70`、`level_mismatch=2`、`bib_verified=2/12` |
| `pytest`（开执行开关，全量） | **951 passed, 3 skipped, 0 failed** |

## [Unreleased] · 2026-11-29 修一个自己埋的判定错：等级要看「处理后的样子」

### 错在哪

上一轮按审计里的等级决定「到期进回收站还是直接销毁」，读的是 `level`——
那是**上传收到时**的样子。真实情况长这样：

| 事件 | level | level_after |
|---|---|---|
| upload（姓名 + 随访日期） | `block` | — |
| deidentify（姓名整列移除） | `block` | **`warn`**（随访日期还在） |

按 `block` 判 → 进回收站 → 一份仍有准标识的文件多躺 15 天。
**用「处理过」当「干净」**，正是这个模块一直在防的错，这次自己犯了。

### 改法

`worst_level()` 换成 `residual_level()`：取**最近一次带等级的事件**里的
`level_after`（没有才退回 `level`）。三个调用方（清理分流、到期预警、上传提示）
统一口径，不各推一套。

### 上传当场就说清

上传响应新增 `retention`：

```json
{"retention_days":14, "trash_keep_days":15, "purge_on_expiry":true,
 "residual_level":"warn",
 "note":"本文件留存 14 天；到期后**直接销毁**（残留准标识未处理，不进回收站）"}
```

合规卡片多一行：留存天数 + 到期处置 + 「想长期保留：在存储清理页的排除规则里登记路径」。
含未处理准标识的会写明「直接销毁」，干净的写明「先进回收站，15 天内可整批恢复」。

### 验证

| 项 | 结果 |
|---|---|
| `test_audit_log.py` | 21 → **25 passed**（+4：优先 level_after、处理干净、取最新事件、无等级事件不冲掉结论） |
| `test_cleanup_lazy.py` | 20 → **23 passed**（+3：block 处理过但残留 warn 必须销毁、留存策略、上传响应带 retention） |
| `workbench_smoke.js` | 139 → **143/143**（+4 留存提示断言） |
| `pytest`（开执行开关，全量） | **951 passed, 3 skipped, 0 failed** |

## [Unreleased] · 2026-11-29 销毁记录：回收站管「还能捞回来」，这一栏管「已经没了」

有了删除与恢复，还缺一个视角：**「我删过什么」**。此前只能导 Markdown 翻流水。

### 后端

`list_events()` 增加 `event` 过滤（与 `file_id` 过滤并存，可同时用）。
事件名写错直接 `ValueError`——静默返回空表会让人以为「没有销毁记录」。

`GET /api/cleanup/purges?limit=50` 返回最近销毁：时间、对象（file_id / 批次 / run_id）、
条目数、原因。只读，不改任何东西。

### 界面

存储清理页在「回收站」上方加一张「销毁记录」卡：

- 有记录：表格 + 「导出『<file_id>』的处理记录」（复用 `/audit/export`）
- 空态也说明规则：「销毁不可撤销——到期前 3 天会在上方『即将超期的上传』里列出」

### 验证

| 项 | 结果 |
|---|---|
| `test_audit_log.py` | 19 → **21 passed**（+2：按事件过滤、未知事件报错） |
| `test_cleanup_lazy.py` | 17 → **20 passed**（+3：purges API 字段、空表不是 404、limit 夹取） |
| `tests/cleanup_smoke.js` | 空态 **11/11**；用临时 var 造 1 份临期上传 + 2 条 purge 记录后 **12/12** |
| `pytest`（开执行开关，全量） | **944 passed, 3 skipped, 0 failed** |

## [Unreleased] · 2026-11-29 到期预警：让「什么时候没、以什么方式没」提前可见

留期写在策略里，用户看不到；上一轮又给「残留 PHI」加了一条更严的处置（不进回收站）。
两件事都没人知道，数据没了才问「我的表呢」。

### 新接口

`GET /api/cleanup/expiring?within_days=3`：

```json
{"retention_days": 14, "counts": {"purge": 1, "trash": 2},
 "items": [{"file_id": "…", "filename": "…", "size_mb": 0.0,
            "age_days": 13.0, "left_days": 1.0, "overdue": false,
            "level": "warn", "action": "purge"}]}
```

`action` 的判定与 `cleanup_expired` **同一套规则**（`warn`/`unknown` → `purge`，
其余 → `trash`）。两边不一致，预警就成了骗人——所以专门有一条测试：
预警说销毁，真清理就必须直接销毁。

### 界面

存储清理页在「当前占用」下面加一张卡：文件名、大小、已存天数、剩余天数、到期处置
（「进回收站 / 可整批恢复」或「直接销毁 / 检出准标识但未自动处理」）。
空态也写清留期与回收站规则，并提示「想保住某份，在排除规则里写下它的路径」。

### 验证

| 项 | 结果 |
|---|---|
| `test_cleanup_lazy.py` | 13 → **17 passed**（+4：列表与处置标记、预警与真清理一致、已到期标记、API） |
| `tests/cleanup_smoke.js`（新） | **9/9 通过**（空态 8/8，造一份临期文件后 9/9，验完即删） |
| `pytest`（开执行开关，全量） | **939 passed, 3 skipped, 0 failed** |

## [Unreleased] · 2026-11-29 残留 PHI 不进回收站，销毁记 `purge` 流水

上一轮让惰性清理走回收站，顺手造了一个新问题：**回收站把 PHI 的留存期又延长了 15 天**。

### 谁不该进回收站

上传时的合规扫描分三档，`block` 级（姓名/身份证/住院号）当场处理掉了；
`warn` 级（精确日期、自由文本、图像路径）**只报告不改**——改它们会动分析口径。
这类文件原本 14 天后被删，现在会再在回收站躺 15 天。

「能恢复」是给可回退的数据用的。对残留 PHI 来说，恢复需求远小于泄露代价。
所以清理时按审计里的最高等级分流：

| 等级 | 处置 |
|---|---|
| `warn`（有未处理准标识） | **直接销毁**，不进回收站 |
| `unknown`（扫描失败过） | 同 `warn`——按「可能有 PHI」处理 |
| `block`（标识已自动处理）/`clean` | 照常进回收站，可整批恢复 |

分析产物跟着它读的那份上传走（从 `provenance.json` 取 `input.file_id`）：
产物里的表格照样带自由文本列。

### 销毁要留痕

`audit_log` 新增事件类型 `purge`（数据销毁），三处会写：

- 残留 PHI 文件过期销毁（记 file_id、条目数、原因）
- 产物目录随上传一起销毁（记 run_id）
- 回收站批次到期清除（记批次名、文件数）

数据保护里「谁在什么时候把什么永久删掉了」和「谁看过」同等重要。记录只写
file_id / run_id / 条目数 / 原因，不写任何内容。

### 实现要点

- `audit_log.worst_level(ids)`：一次扫完流水，给出每个 file_id 的最高等级
  （逐文件调 `list_events` 会把整份流水重读 N 遍）
- 等级排序 `clean < info < warn < block < unknown`——`unknown` 最高，
  扫描失败过的文件按最谨慎处理

### 验证

| 项 | 结果 |
|---|---|
| `test_cleanup_lazy.py` | 8 → **13 passed**（+5：warn 销毁、unknown 同处理、clean 照常回收、产物随上传、批次清除留痕） |
| `pytest`（开执行开关，全量） | **935 passed, 3 skipped, 0 failed** |

## [Unreleased] · 2026-11-29 惰性清理也走回收站：文档早就这么写了，代码没有

`cleanup.py` 的文件头一直写着「原来的函数改为调用 `move_into_trash`，于是『惰性清理』
也有了回收站保护」。而 `analysis_artifacts.cleanup_expired()` 里是 `rmtree` 和 `unlink`：
**文档承诺的安全网并不存在**。14 天前的上传被误删，没有任何地方能捞回来。

### 改的是什么

| 项 | 改前 | 改后 |
|---|---|---|
| 超期上传/产物 | `rmtree` / `unlink` 直删 | 移入 `var/_trash/cleanup-<ts>/`，可整批恢复 |
| 回收站批次 | 只有定时清理才清 | 惰性路径按 `trash_keep_days` 一并清（否则磁盘只进不出） |
| 关闭开关 | 只对定时清理有效 | `KUNAI_CLEANUP_DISABLE=1` 对两条路径都生效 |
| 没有超期项时 | 不做事 | 不建空批次（每次分析都建一个目录等于制造垃圾） |

**代价说清楚**：磁盘不再立即回收。上传在 `uploads/` 留 `RETENTION_DAYS`（14 天），
再在回收站留 15 天，最坏约 29 天才释放。这个换法值得——数据删掉找不回，磁盘可以再买。

### 顺带补上回归缺口

- `cleanup_expired()` 此前**零测试**。新增 `tests/test_cleanup_lazy.py` 8 项：
  进回收站而非消失、未超期不动、13.9 天不删、过期批次真删、保留期内批次不动、
  只碰 `cleanup-*`、开关生效、不建空批次
- `tests/test_cleanup.py` 与 `test_cleanup_api.py` 是**手工脚本**（`python tests/xxx.py`），
  放在 tests/ 下却不被 pytest 收集——存储治理长期不在回归里。新增
  `tests/test_cleanup_scripts.py` 用子进程跑它们（这两个脚本会 `del sys.modules` /
  改 `KUNAI_VAR_DIR`，在 pytest 进程里直接 import 会污染后续测试）

### 验证

| 项 | 结果 |
|---|---|
| `test_cleanup_lazy.py` | **8 passed** |
| `test_cleanup_scripts.py` | **2 passed**（两个手工脚本原样通过） |
| `pytest`（开执行开关，全量） | **930 passed, 3 skipped, 0 failed** |

## [Unreleased] · 2026-11-29 执行 3 条删除：库从 77 边降到 74，实体一并清理

前两轮定了处置，这一轮把三条 `drop` 真正落到种子库。

| 删除的边 | 理由 | 连带移除 |
|---|---|---|
| 尿毒症毒素蓄积 —导致→ 微炎症状态 | 129 例横断面（25051062）与 hsCRP/IL-1β/IL-6/TNF-α 均无关联 | `uremic_toxin` |
| 中性粒细胞/淋巴细胞比值 —预测→ 全因死亡 | 终点不在通路范围，属外溢结论 | `nlr`、`all_cause_death` |
| 血清白蛋白 —相关→ 通路失功 | 与低白蛋白血症重复，同一批证据会被算两遍 | `albumin` |

### 为什么连实体一起删

库里有一条不变式：**无孤立节点**（检索得到、点开没内容，比检索不到更糟）。
删边留点会立刻违反它。所以 63 实体/77 边 → **59 实体/74 边**，
可计入核对 73 → **70**，出处存疑 15 → **12**。

### 删除要留档

- 种子库改动前备份 `content/kg/_archive/hd_seed_2026-11-29_before-drop.json`
- `_meta.changelog` 里记一条：删了哪三条、删了哪些实体、为什么
- `hd_resourcing.json` 里这三条标 `applied: 2026-11-29`，并**补上实体名**
  （实体已从图上消失，名字只能从执行记录里取）
- 离线清单顶部新增「已执行的处置（3 条，已从种子库移除）」一节

半年后看到库里少三条边，得有地方查为什么——能查的历史才算历史。

### 测试跟着改了两处

- 「建议文件不许有已不存在的边」拆成两半：**未执行的边必须在图上**，
  **已执行的边必须不在图上**（删了没删掉同样是错）
- 「三类处置都要有」改成：待办里留得住补文献与降级；删除类全清空不算错，
  但**必须有 `applied` 记录**

### 验证

| 项 | 结果 |
|---|---|
| `test_hd_kg.py` | 55 → **56 passed** |
| `hd_smoke.js` | 50/50 |
| `pytest`（开执行开关，全量） | **920 passed, 3 skipped, 0 failed** |
| 图规模 | 59 实体 / 74 边 / 无孤立节点 / 无载入告警 |
| 报告 | `edges_total=70`，`level_mismatch=12`（11 补文献 + 1 降级），`unplanned=[]` |

## [Unreleased] · 2026-11-29 检索把人打回来了：一条边从「补文献」改成「删除」

补剩下 6 条的候选，结果 5 条里有 1 条**不该补**——这正是检索该干的事。

### 16 篇候选，覆盖 10 / 11 条

| 边 | 候选（PMID） |
|---|---|
| 炎症 → 通路失功 | 28449305（318 例/7 年，hs-CRP 波动）、37433824（726 例，CAR 最高三分位 HR 1.77） |
| 低白蛋白 → 通路失功 | 28449305（文内明写「白蛋白是失功的显著相关因素」，属次要分析） |
| 钙磷乘积 → 血管钙化 | 40301056（78 例，Ca×P 独立危险因素）、16805890（仅背景陈述，偏弱） |
| D-二聚体 → 血栓事件 | 18228158（81 例，支持）、**31705787**（290 例，校正后无关联） |
| 内膜增生 ←炎症 | 追加 16105066（血栓组 vs 非血栓组病理对照） |

只剩「通路相关住院 ← 失功」没候选——它是卫生经济学口径，需要 USRDS 类数据，
不是一篇队列能解决的。**没找到就留空**。

### 两处判断被检索推翻 / 加固

1. **尿毒症毒素 → 微炎症：`adopt_primary` 改成 `drop`。** 129 例横断面研究（25051062）结论是
   毒素与 hsCRP、IL-1β、IL-6、TNF-α **均无关联**。继续按「补文献」走，作者会去找一篇
   支持自己的文章——那是选择性引用。人体数据不支持「导致」，这条边就该删或降级。
2. **D-二聚体：支持与反对两篇都留在候选里。** 2020 年那篇测的是「失功」而非「血栓事件」，
   不直接推翻这条边，但足以说明别把它当预测指标。只留支持的那篇，等于替读者删掉反证据。

### 候选里写清的三处局限

- **37433824 是 CRP/白蛋白比值**，不能单独当「炎症」的证据
- **28449305 的白蛋白结论是次要分析**，单独引用时要说清
- **16805890 那句话是背景陈述**（正文是 11 例夜间透析观察），作出处偏弱

### 验证

| 项 | 结果 |
|---|---|
| `test_hd_kg.py` | 53 → **55 passed**（+2：被反证据打回的边必须 drop 且不挂候选；冲突证据必须成对） |
| `hd_smoke.js` | 50/50 通过 |
| `pytest`（开执行开关，全量） | **919 passed, 3 skipped, 0 failed** |
| 统计 | adopt 11 / degrade 1 / drop 3；10 条边有候选，共 16 篇 |

## [Unreleased] · 2026-11-29 候选文献：9 篇只到「可能支撑」为止

12 条 `adopt_primary` 里，6 条已有候选（共 9 篇），其余 6 条留空——**没找到就是没找到**。

| 边 | 候选（PMID） |
|---|---|
| 内膜增生 ←剪切力异常 | 30942634（临床+CFD）、39077669（单例 CFD） |
| 内膜增生 ←微炎症状态 / 微炎症→内膜增生 | 22020525（造瘘前静脉标本人病理，两条共用） |
| 剪切力异常 →吻合口 | 8894129（24 例前瞻：吻合口流速与狭窄） |
| IL-6 ↔ 内膜增生 | 21781173（IL-6 与 TGF-β1 共定位）、17472849 |
| PLR → 通路失功 | 36140317（178 例，PLR>208.8 组 12 个月通畅率 50.7%） |

### 三个诚实标记

- `bib`：`pubmed-page`（卷期从 PubMed 记录页读到的）或 `reference-list`（从他文参考文献表
  抄来的——17472849 属此类，清单里会显式提示「未见记录页」）
- `content: "unchecked"`：全文没读。**候选不等于证据**
- `fits`：为什么它可能支撑这条边，以及它的局限（单例 CFD 只能作机制示意）

清单导出时每条候选固定跟一句「全文未读，条目待核」。测试锁住：候选的 PMID 必须是数字、
`content` 必须是 `unchecked`、**`drop` 类处置不许挂候选**（都不打算用了，还给文献是自相矛盾）。

两个机制边共用同一篇 22020525 是故意的：入库时合并计权，否则同一批数据被算两遍，
等于人为放大证据量。

### 验证

| 项 | 结果 |
|---|---|
| `test_hd_kg.py` | 50 → **53 passed**（+3 候选契约：标记、只挂在需要的处置上、清单带提示） |
| `hd_smoke.js` | 49 → **50/50 通过** |
| `pytest`（开执行开关，全量） | **917 passed, 3 skipped, 0 failed** |
| 清单实测 | 9 条候选，每条带「全文未读，条目待核」 |

## [Unreleased] · 2026-11-29 15 条出处存疑逐条给去向：补文献 / 降级 / 删除

上一轮报出「15 条边连该翻哪本书都没定」，这一轮把它们定下来——但只到「建议」为止。

### 三条路，一条都不许默认

`content/kg/hd_resourcing.json` 逐条写处置、依据与 PubMed 检索式：

| 处置 | 现有 | 例 |
|---|---|---|
| `adopt_primary` 补原始研究 | 12 | 剪切力→内膜增生、PLR→通路失功、钙磷乘积→钙化 |
| `degrade` 降级 | 1 | 远红外线→MHD：共识是否有该条目待查，暂降为专家归纳 |
| `drop` 删除或改关系 | 2 | NLR→**全因死亡**（终点不是通路，属外溢）、白蛋白→失功（与「低白蛋白血症」重复，两条都留会让同一批证据被算两遍） |

两条 `drop` 是这轮最有价值的判断：它们不是「出处写错」，而是**这条结论本来就不该在库里**。
若只按「补文献」一条路走，NLR 会被认认真真补上一篇 5 年随访研究——然后一条与通路无关的
死亡预测被当成通路证据用下去。

### 未定不默认

没登记的边标「待定」，不成任何一类。默认降级会让「不知道该查哪篇」悄悄变成结论。
测试锁两条：**每条存疑边都必须有处置**、**建议文件里不许有图里已不存在的边**
（改了图忘改建议，两边会悄悄对不上）。

### 顺带修的渲染错

「依据」列会写到边的 key（`albumin|ASSOCIATED_WITH|access_failure`），竖线不转义会把
一行撑成两列，整张表错位——错位比缺内容更难发现。加 `_cell()` 转义，并在测试里
按「未转义的竖线数」核对列数。

### 验证

| 项 | 结果 |
|---|---|
| `test_hd_kg.py` | 45 → **50 passed**（+5 处置契约：覆盖、不陈旧、检索式、两类都要有、清单含处置） |
| `hd_smoke.js` | 47 → **49/49 通过** |
| `pytest`（开执行开关，全量） | **914 passed, 3 skipped, 0 failed** |
| 清单实测 | 15 条全部有处置；12 条带检索式；表格列数一致 |

## [Unreleased] · 2026-11-29 出处核对第 0 步：15 条边连「该翻哪本书」都没定

上一轮把逐条核对做出来了，这一轮想真去核，卡在第一步：**有些边核不出来**。

### 发现

`source_level_mismatch()` 比一条边的证据等级与它来源的类型，15 条对不上：

| 类型 | 条数 | 例 |
|---|---|---|
| 队列结论挂指南 | 7 | `plr` —[PREDICTS]→ `access_failure`，来源 S1 KDOQI 2019 |
| 机制结论挂指南 | 7 | `shear_stress` —[OCCURS_AT]→ `anastomosis`，来源 S1 |
| 专家做法挂指南 | 1 | `far_infrared` —[APPLIES_TO]→ `mhd`，来源 S2 共识 |

指南不报告「PLR 预测通路失功」，也不做剪切力实验。拿 KDOQI 原文去对，永远对不上——
**不是因为它错，而是因为出处写错了**。若不单列，人会花一小时翻 164 页 PDF，最后发现要找的
不是这本书。

### 处理

- `verification_report` 增 `level_mismatch` / `level_mismatch_count`，每条带
  `edge_level / source_level / why`
- `pending_edge_sample` **剔除**出处存疑的边——待核清单里第一步就得是能核的
- 界面在三个数下面单开一块「出处与等级不符 15 条」，写明先改出处再核
- 不禁止对这些边核对（人可能查证指南确实提过），但报告里一直看得见

判定故意很笨：只比两个字段，不做语义推断。语义上「指南提到过机制」听起来合理，
而**合理的错最难被发现**——这层检查的价值恰恰在于它不讲情面。

### 关于原文引文

这一轮没产出任何「原文引文」。尝试过：AJKD 全文被 Cloudflare 拦、两个 PDF 副本同样被拦、
WebFetch 不处理 PDF、命令行无外网。拿二手转述当逐字引文，比不给更糟。
所以入口照样留在界面上，引文由你在读原文时贴——**这正是它能证明「你读过」的原因**。

### 离线核对清单

界面一次只列 8 条待核。要核完 73 条得有一张能打印、能批注的表，所以加了
`review_sheet()` 与 `GET /api/hd/review-sheet`：按来源分组，每条关系一行，
列是「头 / 关系 / 尾 / 等级 / 状态 / 引文 / 定位」，**引文与定位两列留空**。
出处存疑的 15 条另起一节置顶，状态列直接写「出处存疑」，不混在待核里。

### 验证

| 项 | 结果 |
|---|---|
| `test_hd_kg.py` | 38 → **45 passed**（+4 存疑边契约、+3 清单契约） |
| `hd_smoke.js` | 43 → **47/47 通过** |
| `GET /api/hd/review-sheet` | 200，73 行关系，引文列全空 |
| `pytest`（开执行开关，全量） | **909 passed, 3 skipped, 0 failed** |
| `node --check` | 通过 |

## [Unreleased] · 2026-11-29 逐条核对：一个来源盖章，不等于它下面 46 条关系都核过

想按待办把 KDOQI 与国内共识的核对从 0 推起来，读代码时发现推不动——因为推上去就是假的。

### 发现的错

`verification_report` 原来这样算：

```python
unchecked_edges = [e for e in g.edges
                   if not g.sources[e["source"]].get("content_checked") …]
```

即「来源已核 ⇒ 该来源下的边全部算已核」。S1（KDOQI 2019）挂着 **46 条**关系，
于是只要贴一句 KDOQI 原文，界面立刻宣布 46 条关系「已核实」——
替作者盖章了他根本没读过的条目。

这正是本模块开头警告的那件事（把 PMID 查对就说证据已核实），只是下沉了一层：
**用上一层的小证据，充当下一层的大结论**。所以先修模型，再谈推进。

### 改成三层

| 层 | 键 | 怎么变 true | 现在 |
|---|---|---|---|
| 书目 | 来源 `verified` | PMID/DOI 与权威记录一致 | 2 / 4 |
| 来源 | 来源 `content_checked` | 贴一句原文 + 条目定位 | 0 / 4 |
| 关系 | 边 `content_checked` | 点名到头/关系/尾再贴引文 | **0 / 73** |

新增 `verify_edge()` 与 `POST /api/hd/edge-verify`：

- 只翻**被点到那一条**边，同来源其它边一概不动（有测试锁住「不连坐」）
- 必须先有来源级核对，否则 400——跳过原文直接盖章要拦住
- 引文 ≥20 字 + 条目定位，与来源级同一把尺
- 实体可写 id 也可写库内中文名（后端归一化）
- 记录落在 `var/kg/hd_user.json` 的 `edge_checks`，可 `revoke:true`

### 界面

「入库与维护」顶部新增核对状态卡，三个数分开显示（`2/4 · 0/4 · 0/73`），
并明写「来源引文已核不能推出任何一条关系已核」。下面给 `pending_edge_sample`
——按度数排序的 8 条待核关系，点「核这条」把三元组填进表单。
只显示 0/73 却不给下手的地方，等于逼人去翻 curl。

### 验证

| 项 | 结果 |
|---|---|
| `test_hd_kg.py` | **38 passed**（新增 6 项逐条核对契约） |
| `test_hd_kg + research_pack + audit_log` | 84 passed / 1 skipped |
| `hd_smoke.js` | 35 → **43/43 通过**（新增 8 项核对卡断言：三个数分开、关系带分母、来源已核不超总数、「核这条」回填） |
| `node --check`（pages_hd.js / pages_chat.js） | 通过 |
| `pytest`（开执行开关，两处改动合计） | **902 passed, 3 skipped, 0 failed**（跳过项均为缺依赖：`mlxtend`、`docx`、PG 连接） |
| 其余冒烟 | workbench 139/139 · syd 34/34 · tcm 27/27 · dom 207/207 |

## [Unreleased] · 2026-11-29 方案包并入处理记录：没做过的事不写进 Methods

审计流水昨天做完了，但它躺在「合规卡片」里。作者真正会打开的是方案包——
那是要发给导师、附在标书后面、存档的那份文件。写 Methods 的「数据处理」段时，
他手上应该已经有这份记录，而不是再去别的页面翻一遍。

### 一节新的结构

方案包从 7 节变 8 节，处理记录插在「数据画像」之后：

| 节 | 内容 | 变化 |
|---|---|---|
| 〇 一页纸摘要 | 多一行「数据处理记录：N 条事件，含 M 次去标识化」 | 改 |
| 一 数据画像 | — | — |
| **二 数据处理记录** | 审计表 + 可改写进 Methods 的说明 | **新增** |
| 三/四/五/六 路线·缺口·骨架·链路 | 原二–五，整体后移一位 | 编号 |
| 七 使用说明 | 多一条「写数据处理段只照第二节写」 | 改 |

### 四种状态，每个都不能混

「没记录」被读成「已处理」是这类功能最典型的失败方式，所以每一种都单列：

| 状态 | 包里写什么 |
|---|---|
| 没传 `file_id` | 「无法关联」，并提示先走合规扫描；**不调 `list_events(None)`** |
| 有 id、无事件 | 「无法证明做过什么，Methods 只能写流程」 |
| 有事件、无 `deidentify` | **警示**：N 条里没有去标识化动作，不要写「已去标识化」 |
| 有 `deidentify` | 表格 + 「整列移除 / 加盐 SHA-256 / 归并出生年代」按实际动作生成 |

第二条特别要紧：`list_events(None)` 的语义是「全部文件」，一旦 file_id 为空还照调，
就会把别的数据的处理记录挂到这份数据上——串档比缺失更难发现。

### 顺手修的两处

- 记录表的时间列从 `2026-11-29T10:13:38` 改成 `2026-11-29 10:13:38`（ISO 的 `T`
  在表格里连读像乱码；JSON 里的 `ts` 字段不动，机器照旧可解析）
- 同一秒完成的多次动作，原来写「时间跨度 10:13:38 → 10:13:38」，改成「均在同一次处理中完成」

### 新增 / 改动

| 文件 | 说明 |
|---|---|
| `webapp/app/research_pack.py` | `_audit_facts` / `_audit_summary` / `_fmt_audit`；新增第二节，后续编号后移；stats 增 `audit_events` / `deidentified` |
| `webapp/app/audit_log.py` | `_human_ts`；时间跨度文案 |
| `webapp/tests/test_research_pack.py` | 19 → 28 项：结构改 8 节；新增 6 项处理记录契约（含「不串档」「无动作必警示」）；autouse 隔离审计目录 |
| `webapp/static/assets/pages_chat.js` | 注释同步为五样东西 |

### 验证

| 项 | 结果 |
|---|---|
| `pytest`（开执行开关） | **896 passed, 3 skipped, 0 failed**（跳过项是缺 `mlxtend`/`docx`/PG，与改动无关） |
| `test_research_pack.py` | 22 → 28 passed |
| `test_audit_log.py` | 19 passed（执行开关开启时；关闭则 18 passed / 1 skipped） |
| 实跑带姓名+住院号的上传 | 包内出现 2 条事件、1 次去标识化，`stats.deidentified=1` |

## [Unreleased] · 2026-11-29 审计留痕：回答「这份数据被处理过什么」

上一轮做完了脱敏执行，但动作只出现在当次响应里。三天后写 Methods 的「数据处理」段、
或审稿人问「怎么保证没有个人信息进入分析」时，没有东西可拿。

### 一条只追加的流水

`var/audit/YYYY-MM.jsonl`，每行一个事件：

| 事件 | 记录什么 |
|---|---|
| `upload` | 文件名、字节数、行 × 列、合规等级 |
| `deidentify` | 哪列被删/哈希/世代化，处理前后等级 |
| `analysis` | 任务名 + run_id |
| `model_select` | 模式、候选数、判读 |
| `manuscript_fill` | 写入项数、路线 |

### 三条硬约束（都有测试）

1. **绝不写原始值**：`detail` 走白名单，陌生字段直接丢弃。
   实测带姓名/身份证/住院号上传后，日志里这些值一个都不出现，但**列名必须出现**
   ——否则就查不到「删了什么」。
2. **失败不拖垮主流程**：审计目录不可写时只返回 `ok:false`，上传照样成功。
3. **只追加**：没有 update/delete；半行 JSON（写入中断）读取时跳过，不整份报错。

### 导出即补充材料

`GET /workbench/audit/export?file_id=` 给一份带表格与说明的 Markdown，
含「原始数据执行了 N 次去标识化、住院号以加盐 SHA-256 替换」这类可直接改写的表述。
末尾固定一句：**本记录不能替代伦理批件与知情同意材料**——它能证明系统做了什么，
不能证明研究合规。

### 界面

合规卡片里加「处理记录」，点开是时间线 + 下载；未检出 PHI 时也保留一行状态条，
否则用户无从确认扫描跑过、也找不到入口。

### 新增 / 改动

| 文件 | 说明 |
|---|---|
| `webapp/app/audit_log.py` | 新增（211 行）：record / list_events / export_markdown |
| `webapp/app/analysis_service.py` | 上传与脱敏、分析运行三处留痕 |
| `webapp/app/api/workbench.py` | `GET /audit` · `GET /audit/export`；deidentify / model-select / manuscript-fill 留痕 |
| `webapp/static/assets/pages_chat.js` | 处理记录时间线 + 下载 |
| `webapp/tests/test_audit_log.py` | 新增 19 项契约（含「只写实际做过的动作」） |
| `webapp/tests/workbench_smoke.js` | 131 → 139 项 |

### 验证

| 项 | 结果 |
|---|---|
| `pytest`（开执行开关） | **891 passed, 2 skipped, 0 failed** |
| `test_audit_log.py` | 15 passed / 1 skipped（分析未开启时跳过） |
| `workbench_smoke.js` | 139/139 |

## [Unreleased] · 2026-11-29 数据治理落地：上传时真的脱敏

此前 `tcm_governance.py` 只有策略文档——写着「舌面照片是可识别生物特征」，
但上传一张带姓名和住院号的表照样能进来。这一轮补上执行层。

### 检出与动作

| 检出 | 动作 | 依据 |
|---|---|---|
| 身份证（GB 11643 校验位通过） | 删列 | 分析用不到 |
| 姓名 / 手机 / 邮箱 | 删列 | 分析用不到 |
| 住院号 / 就诊号 | **加盐哈希** | 常作连接键，删了断链；哈希后可连接不可反查 |
| 出生日期 | 世代化（1950s） | 准标识符 |
| 精确日期 | **只警告** | 自动截断会改随访时间轴 |
| 自由文本 | 只警告 + 提供清洗 | 必须人工复核 |
| 舌象 / 面象路径 | 只提示 | 需裁剪 + 去 EXIF |

### 三条设计取舍

1. **按「分析用不用得上」决定动作，不按「敏感不敏感」**——这是住院号用哈希的唯一理由。
2. **列名优先于值**：列名叫身份证号而值是 `***` 时照样拦；只有值匹配会漏真实导出表。
3. **接口不回显原始 PHI**：报告里的样本一律打码。为了提示有 PHI 而把 PHI 写进响应体，
   是这类功能最讽刺的失败方式。

### 误报控制（这一层最大的敌人）

- 身份证必须过校验位 → 18 位订单号过不了
- 姓名只在列名命中时判 → 「气虚证」不会被当人名
- 姓名的列名提示排除泛化 `name` → `filename` 不再误命中
- 手机号要求 11 位且 `1[3-9]` 开头

实测：「证候 / filename / age / event」判 clean。

### 为什么自动处理而不是拒绝上传

拒绝会把用户逼回「手动改 Excel」——那一步没有记录、不可复核，比自动处理更糟。
处理结果逐条列在界面上，用户能看出「哪一列没了、为什么」。

### 新增 / 改动

| 文件 | 说明 |
|---|---|
| `webapp/app/data_guard.py` | 新增（451 行）：检测、动作、报告 |
| `webapp/app/analysis_service.py` | `save_upload` 落盘即扫描并脱敏；新增 `_write_df` |
| `webapp/app/api/workbench.py` | `POST /guard` · `POST /deidentify`；`/upload` 返回 `guard` |
| `webapp/static/assets/pages_chat.js` | 上传后的合规卡片（已处理 / 仍需确认 / 去标识按钮） |
| `webapp/static/assets/style.css` | 合规卡片样式 |
| `webapp/tests/test_data_guard.py` | 新增 20 项契约 |
| `webapp/tests/workbench_smoke.js` | 121 → 131 项 |

### 验证

| 项 | 结果 |
|---|---|
| `pytest`（开执行开关） | **872 passed, 2 skipped, 0 failed** |
| `test_data_guard.py` | 20/20 |
| `workbench_smoke.js` | 131/131 |

## [Unreleased] · 2026-11-29 证候测量接进中医药工作台（第五个页签）

后端 26 项契约早就有了，但用户摸不到。这一轮把它做成能点的页面，
并且在接页面时撞出一个从上线起就存在的 500。

### 页面：按「先证明判定可用 → 再估误差 → 再看误差怎么污染结论」排

| 步骤 | 界面 | 接口 |
|---|---|---|
| ① 选数据 | 上传 csv/xlsx，自动列传与取值数 | `POST /workbench/upload` · `GET /workbench/columns` |
| ② 指定判读者 | 勾选取值数 2–8 的列，提示「≥3 列才能估 Se/Sp」 | — |
| ③ 一致性 | 一致率 / κ / AC1 / PABAK / α 五张卡 + 判读 + 悖论提示 | `POST /syndrome/latent` |
| ④ 阳性类 | 结果里给候选项，点一下即重算；不点只报一致性 | 同上 |
| ⑤ 潜类别 | 各类占比（标「统计类」）、Se/Sp、混淆矩阵、条件独立告警 | 同上 |
| ⑥ 分组策略 | 硬标签 / 高置信 / 后验插补，含各自偏倚方向 | 同上 |
| ⑦ 错分校正 | 观测 vs 校正后 + 衰减系数 + 样本量代价 + 敏感性网格 | `POST /syndrome/correct` |
| ⑧ 跨中心不变性 | 三级 BIC 表 + 判读 + 差异最大的判读者 | `POST /syndrome/invariance` |

### 三条界面规则

1. **不指定阳性类就不报 Se/Sp**：返回 `sensitivity=None`，界面显示 `—`，
   方法学描述写「未指定阳性类，故未按阳性/阴性拆分报告」。
2. **类别名永远带「统计类」后缀**：潜类别的类不是证候定义。
3. **每个结果都有一句判读**，不给一串裸数字。

### 撞到的 500（重要）

`_methods_sentence` 对 `positive_share=None` 做 `:.1%` 格式化 → `TypeError` → 500。
**这条路径从上线起就是坏的**：前端一直没做，所有测试都传了 `positive_class`。
修完补两条测试：不指定阳性类必须 200 且不报 Se/Sp；指定后才报。
教训：**可选参数的每个取值都要走一遍**，否则"可选"只是名义上的。

### 新增 / 改动

| 文件 | 说明 |
|---|---|
| `webapp/static/assets/pages_syndrome.js` | 新增（398 行）：测量页全部交互 |
| `webapp/static/assets/pages_tcm.js` | 第五个页签 + 分发 |
| `webapp/app/api/syndrome.py` | 修 `_methods_sentence` 的 None 格式化 |
| `webapp/static/assets/style.css` | 测量页样式 |
| `webapp/tests/syd_smoke.js` | 新增 34 项 DOM 断言（真上传 + 真跑三个接口） |
| `webapp/tests/tcm_smoke.js` | 页签数 4 → 5 |
| `webapp/tests/test_syndrome_latent.py` | 26 → 28 项（两条补阳性类分支） |

### 验证

| 项 | 结果 |
|---|---|
| `pytest`（开执行开关） | **852 passed, 2 skipped, 0 failed** |
| `syd_smoke.js` | **34/34** |
| `tcm_smoke.js` | 27/27 |
| `dom_smoke.js` | 207/207，JS 错误 0 |

## [Unreleased] · 2026-11-29 模型比选：效果不好就给「换设计」，不是退回 LR/RF

上一轮的建模是「你选算法、我跑一遍」：超参不调、无外层验证，AUC 是乐观偏倚的。
现在改成小网格 + 嵌套验证，但重点不在网格，在**判读**。

### 候选与验证

| 模式 | 候选 | 验证 |
|---|---|---|
| 二分类 | 岭 Logistic、弹性网 Logistic、RBF-SVM（自带 Platt 校准）、梯度提升树、随机森林、极端随机树 | 5 折外层 × 3 折内层，内层网格选超参，外层只评估 |
| 生存 | 岭 Cox、弹性网 Cox | 同上，指标用 C 指数 |

**没有 XGBoost / LightGBM / RSF**：环境未装 `xgboost`/`lightgbm`/`sksurv`。
`model-zoo` 的 `not_included` 明说，不在界面上暗示「支持」。

### 三档判读

| 档 | 条件 | 输出 |
|---|---|---|
| `usable` | AUC ≥ 0.70 | 建议主模型 + **下一步是外部验证（2a→2b）** |
| `marginal` | 0.60–0.70 | 给模型但要求降级表述为探索性 |
| `no_signal` | < 0.60 或 CI 下界 ≤ 0.50 | **`recommendation = null`**，只给换设计 |

实测（合成数据）：纯噪声 6 类模型最好 0.536（CI 0.468–0.598）→ `no_signal`；
有信号 0.78–0.81 → `usable`；生存 0.711 → `usable`。

### 两条最要紧的规则

1. **泄漏优先于调参**：单变量 AUC ≥ 0.95 时 `check_leakage` 排 P0 第一条。
   实测塞一列「结局+5% 噪声」，该列单变量 AUC 0.975，系统直接要求先查泄漏。
2. **复杂模型没赢就不选**：最好复杂模型比最好简单模型高 < 0.01（折间波动内）时
   选简单模型，理由与 TRIPOD+AI 偏好一致。

### 重设计方向（条件触发，不是通用清单）

换预测域（补 Qa 下降斜率等血流动力学变量）/ 换终点（拆复合终点）/ 换设计（改纵向重复测量）/
查泄漏。`marginal` 时先要求降级表述，再谈补变量。

### 性能

260 例 × 4 特征完整比选 **29 秒**（初版 121 秒：瓶颈是 400 棵树 × 嵌套重复拟合；
降到 200 棵 + 并行放在 `GridSearchCV` 一层后降 4 倍）。

### 新增 / 改动

| 文件 | 说明 |
|---|---|
| `webapp/app/model_select.py` | 新增（876 行）：模型族、嵌套 CV、判读、重设计、声明 |
| `webapp/app/api/workbench.py` | `POST /model-select`、`GET /model-zoo`、`GET /columns` |
| `webapp/static/assets/pages_chat.js` | 「比选模型」面板：先指定结局与特征，再跑，再判读 |
| `webapp/static/assets/style.css` | 比选面板样式 |
| `webapp/tests/test_model_select.py` | 新增 23 项契约 |
| `webapp/tests/workbench_smoke.js` | 105 → 121 项 |

### 验证

| 项 | 结果 |
|---|---|
| `pytest`（开执行开关） | **850 passed, 2 skipped, 0 failed** |
| `test_model_select.py` | 23/23 |
| `workbench_smoke.js` | 121/121 |
| `dom_smoke` / `tcm_smoke` | 207 / 27，无回归 |

## [Unreleased] · 2026-11-29 把数值写进稿件：⟨Mn⟩ 溯源 + 三条拒填规则

作者已授权系统直接读写稿件。既然写，就要能**出错两分钟内定位到哪一个数**——
所以每个填入值都带标记，文末附录给标记 → 数值 → 产物 → run → sha256 的对照表。

### 做了什么

| 产出 | 说明 |
|---|---|
| 「三之二、结果（自动填入）」 | 按分析分组列出数值，带标记；表 1 压缩成「变量：组 0 = X，组 1 = Y（P = Z）」 |
| 表 1 / 表 2 单元格填入 | 列用途从表头文本识别，识别不出就留空 |
| 「九、数值溯源表」 | 72 个标记逐行可查，同一来源只发一个编号 |
| 「十、AI 使用声明」 | 可直接用于 Declarations；复核人字段留 `【待填】` 给作者签 |
| 「十一、投稿前必做」 | 六条清单，含「删除标记」「把组标签改成临床组名」 |

### 三条拒填规则（本次重点）

| 规则 | 场景 | 处理 |
|---|---|---|
| **不猜组别方向** | 表头「确诊组 / 非确诊组」，产物只有 `0 / 1` | 整列留空 + 告警说明「按顺序填会把两组对调」 |
| **不填不可信产物** | sha256 与 `provenance.json` 登记值不符 | 不进正文，只进拒填清单 |
| **不拆分组 n** | 表头两个 `n = 【待填】` | 都留空；把 220 平摊成 110/110 是凭空造数 |

为此把 `table1` 产物拆成两个用途：`t1g_{变量}_{组}` 逐组值只进结果段（保留产物原标签
`组 0 / 组 1`，不替作者翻译成临床组名）；`t1_{变量}` 合并串**不使用**，进「未安排」清单。

### 实测（240 行随访表，7 次分析）

| 项 | 值 |
|---|---|
| 填入标记 | 72（表格 34 格 + 结果段） |
| 填上的表 | 2 / 2 |
| 剩余 `【待填】` | 93（其中 18 处是训练集/验证集列，需先拆分数据） |
| 未安排数值 | 7（全是「组A vs 组B」合并串） |

剩余占位比纯骨架多（75 → 93）**不是 bug**：纯骨架每表一行占位，填完后表 1 展开成
7 行，每行的训练集/验证集都是空格。检查表里已写明构成，不让人误以为填坏了。

### 顺带暴露的数据质量问题

填入过程会报出产物自身的毛病，例如：

> `dm`、`event`、`sex` 取值只有 0/1，但描述统计给的是中位数 [IQR]——表 1 里二元变量应写 n(%)。

以及口径提醒：Cox 产物按**模型**分行（Model1/2/3），表 2 首列填的是模型名而非暴露变量名。

### 新增 / 改动文件

| 文件 | 说明 |
|---|---|
| `webapp/app/manuscript_fill.py` | 新增，填表 + 标记 + 声明（约 620 行） |
| `webapp/app/manuscript.py` | `_to_markdown` 加 `table_rows` / `table_columns` / `pre_figure_lines` / `appendix_lines` 四个可选参数，默认行为不变 |
| `webapp/app/backfill.py` | `table1` 增 `t1g_{变量}_{组}` 逐组值 |
| `webapp/app/api/workbench.py` | `POST /api/workbench/manuscript/fill` |
| `webapp/static/assets/pages_chat.js` | 「填入真实数值」按钮 + 填入结果卡（含未填/拒填/告警） |
| `webapp/tests/test_manuscript_fill.py` | 新增 20 项契约 |
| `webapp/tests/workbench_smoke.js` | 84 → 105 项（含填入卡 9 项断言） |

### 验证

| 项 | 结果 |
|---|---|
| `pytest`（开执行开关） | **827 passed, 2 skipped, 0 failed** |
| `test_manuscript_fill.py` | 20/20 |
| `workbench_smoke.js` | 105/105 |
| 标记一致性 | 正文标记集合 == 溯源表标记集合 |
| 数字可追溯 | 表格里每个数都能在对应产物记录中找到 |

## [Unreleased] · 2026-11-29 缺口补齐供给：公开数据 + 样本量 + 变量 + 真实引用

以前缺口只说到「缺外部验证队列」就停了。现在每条缺口带一份**供给单**，并给出说实话的边界。

### 供给单四栏

| 栏位 | 内容 | 诚实约束 |
|---|---|---|
| `public_data` | USRDS / DOPPS / CNRDS / MIMIC-IV 等 | 每个源必须写「有 / 限 / 能补什么」 |
| `n_needed` | EPV 规则 + 按画像算的事件数下限 | 没画像只给规则，不编精确数字 |
| `variables` | 到字段级（含失功定义、删失原因、批次号） | 不能只写「临床资料」 |
| `citations` | 真实 PubMed 记录（PMID/DOI/期刊/年） | 只收检索到的，附 `why` 说明它凭什么 |

### 写进界面的那句实话

> 公开库里没有「含血管通路失功个体级终点」的队列。USRDS/DOPPS/CNRDS 是登记级，
> 能补人群基线与通路类型分布，补不了你的个体预测模型；MIMIC-IV 没有通路失功终点。
> 这一步只有多中心回顾性采集或前瞻建队列两条路。

### 引用库（9 条，全部真实检索）

KDOQI 2019（PMID 32778223）· TRIPOD+AI 声明与述评（38626948 / 38626949）·
AVF 失功预测模型系统评价两篇（39304914 / 40388479）· JASN 计算模型综述（41996194）·
韩国透析死亡预测队列（40304019）· 菌群变异来源队列（37399600）· 16S 多批次方法学（39071165）

覆盖 14 条缺口；**没有对应文献的缺口（如 multiplicity、syndrome_kappa）宁可不挂引用，只给变量与实话**。

### 变更

- `webapp/app/gap_fix.py`：新增 `SUPPLY`（14 条）与 `_n_needed()`；`detail(gid, profile)` 合并供给；
- `webapp/content/lit/gap_refs.json`：引用库（含 `retrieved_via`/`policy` 元信息）；
- `webapp/app/paper_plan.py`：把画像传进 `detail()`，让样本量随数据变化；
- `webapp/static/assets/pages_chat.js`：缺口展开后渲染供给单（数据源、样本量、变量、引用、实话）；
- `tools/verify_refs.py`：同时复验知识库来源与缺口引用，摘要分开计数；
- 测试 +8（供给键存在、引用可解析、2022+ 与高影响力、数据源必须写限制、样本量随画像变化、
  外部验证 100 事件下限不被 EPV 顶掉）；DOM 冒烟 86 → 94。

### 验证

| 项 | 结果 |
|---|---|
| `pytest tests/test_gap_fix.py` | **21 passed** |
| `workbench_smoke.js` | **94/94** |
| `verify_refs.py --offline` | 知识库 2/4 书目已核；缺口引用 9 条记录在册 |

## [Unreleased] · 2026-11-29 来源核对到 PMID/DOI + 跨中心测量不变性 + 方案编号归一

### 一、把「已核」拆成两层（这是诚实性的关键改动）

原来一个 `verified` 同时承担两件事，导致「查对 PMID」看起来像「结论已核实」。现拆开：

| 层级 | 含义 | 当前 |
|---|---|---|
| `verified`（书目） | 刊名/年/卷期/页/DOI/PMID 与权威记录一致 | **2 / 4** |
| `content_checked`（结论） | 该结论确实写在这一条推荐里 | **0 / 4** |

本轮实际核对的（三源一致）：

* **S1 KDOQI 2019**：Am J Kidney Dis. 2020;**75(4 Suppl 2)**:S1-S164. doi:10.1053/j.ajkd.2019.12.001. **PMID 32778223**
* **S2 中国血管通路专家共识（第2版）**：中国血液净化. 2019;**18(6)**:365-381. doi:10.3969/j.issn.1671-4091.2019.06.001

顺带修正一处错：S1 原写 `Suppl 1`，实为 **Suppl 2**。
另把 S5（监测阈值，本库归纳）标为 `type=expert`，**不计入文献核对、不得引用**。

### 二、新增「结论级核对」的入口（不收空勾选）

* `POST /api/hd/verify`：必须贴原文引文（≥20 字）+ 条目定位；`revoke:true` 可撤销；
* `hd_kg.verify_source()`：写入 `var/kg/hd_user.json` 的 `verifications`，可追溯 by/at；
* `tools/verify_refs.py`：在读 PMID，逐条比对标题/年份/DOI，输出 PASS/MISMATCH/SKIP；
* `overview.verification`：给出 `unchecked_edges`（还没对上原文的边数）——
  降到 0 之前，任何引用都只能算候选。

### 三、跨中心测量不变性（多组潜类别）

`fit_multigroup` + `compare_invariance`（configural → metric → scalar，ΔBIC 判定），
接口 `POST /api/syndrome/invariance`。实测：

| 情形 | 结果 |
|---|---|
| 判读标准同、患病率 0.35 vs 0.55 | metric 胜（ΔBIC −38.5），两中心患病率分别估回 0.34/0.55 |
| 中心二判读更差（25% 翻转） | configural 胜（ΔBIC +26.3），指出「医师C」Se 相差 0.33 |

判定口径修正了一处逻辑错误：**scalar 必须与 metric 比，不能都与 configural 比**——
否则两中心患病率差得多时也会被判成「都可比」。

### 四、方案编号归一（sol6 / sol14）

| 原 | 现 | 保留给谁 |
|---|---|---|
| `sol6.pathology-weakly_supervised…` | **sol41** | sol6 留给 2.5D 多通道深度+组学融合（经典基线） |
| `sol14.deep-radiomics-survival` | **sol42** | sol14 留给「影像组学+临床→生存」（经典范式） |

旧目录名由 `webapp/content/solutions_alias.json` 重定向（`knowledge.solution_aliases()`），
两个迁移目录各留 `RENAMED_FROM.md` 说明。方案总数仍 42。

### 验证

| 项 | 结果 |
|---|---|
| `pytest tests/test_hd_kg.py` | 32 passed |
| `pytest tests/test_syndrome_latent.py` | 26 passed |
| `tools/verify_refs.py --offline` | 2/4 书目已核，0/4 结论已核（符合预期） |

## [Unreleased] · 2026-11-29 证候的无金标测量（P0）

证候没有客观判定，组学那条线（舌苔 16S / 代谢组）的结论就无法复现——这是测量问题，不是分析问题。
本轮把它当**无金标问题**处理：不找金标准，而是把「没有金标准」建成就可建模、可报告、可校正的东西。

### 三层方案

| 层 | 解决什么 | 关键点 |
|---|---|---|
| 一致性 | 这套判定能不能用 | κ / AC1 / PABAK / Krippendorff α **四个一起报**；证候研究里 Kappa 悖论是常态 |
| 潜类别（Hui–Walter / Dawid–Skene） | 没有金标准也能估每人 Se/Sp | 需 ≥3 位判读者；估计真实患病率、Se/Sp、后验、条件独立诊断 |
| 误分类校正 | 测不准会差多少 | 观测效应 ≈ 真实 ×(Se+Sp−1)；样本量 ×1/λ² |

### 实测回收能力（模拟，N=1500，真值 π=0.35）

| 参数 | 真值 | 估计 |
|---|---|---|
| 阳性率 | 0.350 | 0.340 |
| 医师A Se/Sp | 0.88 / 0.82 | 0.88 / 0.82 |
| 医师B Se/Sp | 0.75 / 0.90 | 0.77 / 0.90 |
| 医师C Se/Sp | 0.92 / 0.70 | 0.92 / 0.68 |

**在不知道谁对谁错的前提下**把三人的判读水平估了出来。

### 新增

| 文件 | 内容 |
|---|---|
| `webapp/app/syndrome_latent.py` | 一致性四指标、EM 潜类别、bootstrap、错分校正、网格敏感性、三种分组策略 |
| `POST /api/syndrome/latent` | 判读矩阵 → 一致性 + 潜类别 + 后验 + 分组策略 + 可直接改写的 Methods 句 |
| `POST /api/syndrome/correct` | 连续指标（α 多样性/代谢物）在错分下的效应校正 + 样本量代价 |
| `GET /api/syndrome/measurement-meta` | 指标阈值、模型假设、报告清单（前端与文档同源） |
| `webapp/tests/test_syndrome_latent.py` | 21 项契约 |
| `docs/methods/证候无金标测量.md` | 三层方案、组学九步流程、判读者配置、报告清单、三条红线 |

### 三条红线（代码强制，不是文档口号）

1. **2 位判读者不报 Se/Sp**：模型不可识别，接口返回 `latent.ok=false` 并说明。
2. **Se+Sp≤1 不校正**：标签不比硬币好，正确结论是「该判定不可用」。
3. **潜类别不得命名为证型**：class_label 只给「判读者实际用词的多数票」，证候定义仍归临床共识。

### 开发中抓到的两个真问题

* **Krippendorff α 在完美一致时算成 NaN**：一致性矩阵漏算对角项，导致总样本量为 0。
  只有完美数据才暴露，属于「测试写得太客气就会漏掉」的那类缺陷。
* **局部依赖诊断有盲区**：两名判读者完全一致时，EM 会把 Se/Sp 推到 ≈1 从而「解释」掉依赖，
  残差反而为 0。补了两条直接判据（一致率 ≥97%、Se/Sp >0.99 即告警）。

### 验证

| 项 | 结果 |
|---|---|
| `pytest tests/test_syndrome_latent.py` | **21 passed** |
| 参数回收 | 见上表，全部落在容差内 |
| Kappa 悖论 | 一致率 87.2% / κ=0.343 / AC1=0.841，自动给出悖论说明 |

## [Unreleased] · 2026-11-29 血液透析知识增强（GraphRAG 迁移 + 证据溯源 + 论文链路）

把「植物病害知识问答系统」的 GraphRAG 能力迁到血液透析血管通路领域，并**原生集成**到 kunai。
外部原始包不再被依赖，`packages/medllm/clinical-disease-graphrag-web` 仅为历史参考副本。

### 迁了什么、丢了什么

| 保留 | 丢弃 |
|---|---|
| 关键词→实体链接→k 跳扩展→上下文约束生成 | Flask / Neo4j 服务 / FAISS / JWT 用户体系 / vue 前端 |
| 「只依据证据作答、不得编造」的提示词约束 | LLM 提关键词（改为字典最长匹配，可复现） |
| 三元组入库前的类型校验 | LLM 抽三元组（改为保守规则 + 结构化提交） |

弃 Neo4j 的理由是部署：临床科室机器上多一个常驻服务，就多一个「换台电脑跑不起来」的理由。
内存属性图（63 节点/79 边）毫秒级够用；需要图库时用 `GET /api/hd/cypher` 导出。

### 新增

| 文件 | 内容 |
|---|---|
| `webapp/content/kg/hd_ontology.json` | 12 类实体 / 15 类关系，含 domain/range 与六级证据分层 |
| `webapp/content/kg/hd_seed.json` | 63 实体 / 77 条种子关系 / 5 个来源（4 个出处待核） |
| `webapp/app/hd_kg.py` | 载入校验、实体链接、k 跳子图、证据表、问答、选题、大纲、初稿、入库 |
| `webapp/app/api/hd.py` | 11 个接口；读写分离；统一异常映射 |
| `webapp/static/assets/pages_hd.js` | 四页签（图谱/问答/选题初稿/入库）+ 自写 SVG 分层布局 |
| `webapp/tests/test_hd_kg.py` | 27 项契约（本体自洽/类型合法/出处可查/不编数字/降级/权限与 PHI） |
| `webapp/tests/hd_smoke.js` | 35 项 DOM 断言（真渲染） |
| `docs/arch/血液透析知识增强.md` | 迁移映射、数据要求、入口、权限、异常、维护流程 |

### 三条不可让步的底线

1. **每条三元组必须有出处**，无 `source_id` 直接拒收（`ingest` 抛错，加载时丢边并告警）。
2. **答不出来就说答不出来**：无命中返回 `mode="no_evidence"`，不按常识补。
3. **数字必须能在证据里找到**：答案逐个提取数字，证据中没有的进 `unverified_numbers`；
   初稿里连结果数值都不出现（只有 `【待填】`）。

### 开发中真抓到的两类错误

* **方向翻转**：`HAS_RISK_FACTOR` 一度写成「糖尿病 是 通路失功 的危险因素」的反方向，
  语法通顺、问答给出相反结论且不报错。现由 domain/range 校验 + 回归断言守住，
  已修正糖尿病/高龄/钙化/置管史/高磷 5 处。
* **把导管当危险因素**：`CVC HAS_RISK_FACTOR 感染` 语义错误（导管不是危险因素，是被穿刺的器械），
  新增 `PRONE_TO` 关系表达「某通路类型易发生某病变」。

### 验证

| 项 | 结果 |
|---|---|
| `pytest tests/test_hd_kg.py` | **27 passed** |
| `node tests/hd_smoke.js` | **35/35** |
| 类型违规 / 孤立实体 | 0 / 0 |
| 草稿伪造结果数值 | 0 |

## [Unreleased] · 2026-11-29 配图方案：这几张图我的数据能不能出

上一轮打通了「跑到写」。这一轮补「写之前的图」：路线说需要 6 张图，
但没人回答**这 6 张里我这批数据能出几张**。

### 一个必须先分清的区别：图 ≠ 卡片

路线里的「图」是论文上的贴图，图库里的「卡」是一种画法。按卡片判断会把能出的图误判：

| 事实 | 按卡片判 | 真相 |
|---|---|---|
| `calibration` 卡是前端工具页 | 「需手工点」 | 一次 `prediction_model` 同时落 `roc + calibration + dca` **三张** |
| `km` 卡是工具页 | 「需手工点」 | `survival_analysis` 直接出 `km_curve.png` |

所以先按**图**找引擎，找不到才退回按卡片绑列。

### 三种引擎与实测产物（全部真跑确认）

| 引擎 | 输入 | 产物 |
|---|---|---|
| `prediction_model` | 结局(0/1) + 概率列 | `roc.png` · `calibration.png` · `dca.png` |
| `survival_analysis` | 时间 + 事件（+分组） | `km_curve.png`（+ Cox HR 表） |
| `advanced(kind=roc_multi)` | 结局 + ≥2 概率列 | `roc_multi.png` |

实测一份 300 行随访表 + 一次 `ml_model`：预后路线 6 张图 → **4 张一键可得**，
共 **5 个 png**（KM + ROC + 多模型 ROC + 校准 + DCA）。

### 四种状态，宁可说不能也不给假按钮

| 状态 | 含义 | 动作 |
|---|---|---|
| `auto` | 引擎齐、输入齐 | 一键出图 |
| `blocked` | 有引擎缺输入 | 只写缺什么（如「先跑机器学习建模拿概率列」） |
| `prefill` | 无专用引擎但列能绑 | 带数据去作图（跳转 + 预填字段） |
| `manual` | 工具页 / 需矩阵文件 | 给入口链接 |

### 两处为打通而改的接口

- `app/api/caps.py` 的数据 allowlist **各加一个具体目录**（`var/uploads`、`var/analysis`），
  不是整个 `var/`：前者让刚上传的表能直接作图，后者让 ROC 能读到产物里的概率列。
  仍受 `resolve()` + 前缀校验约束，不扩大越界面。
- 作图页的 `handoff` 通道多带一个 `fills`（复用原有 `applyDemo()`），
  否则用户跳过去还得把 5 个字段重点一遍。

### 变更

- 新增 `webapp/app/fig_plan.py`（图→引擎→列绑定，含 `runnable()` 按引擎去重）。
- 新增 `POST /api/workbench/figures`、`POST /api/workbench/figures/run`。
- `pages_chat.js`：配图区（四态徽标、一键出图、进度轮询、产物缩略图与下载、预填交接）。
- `pages_figs.js`：handoff 支持 `fills`。
- 顺手修掉一处路由错误：图详情页是 `#/figure/<id>`（单数），
  原来写的 `#/figures/<id>` 只会回到图库。
- 新增 `webapp/tests/test_fig_plan.py` 12 项；`workbench_smoke.js` 68 → 86 项。

### 验证

| 项 | 结果 |
|---|---|
| `pytest`（开执行开关） | **740 passed, 2 skipped, 0 failed** |
| `test_fig_plan.py` | 12/12（含真跑出 png） |
| `workbench_smoke.js` | **86/86** |
| `tcm_smoke.js` | 27/27 |
| `dom_smoke.js`（全站） | 207/207 |

## [Unreleased] · 2026-11-29 结果回填扩到七个分析

上一轮只接了 `descriptive` / `cox` / `km`。本轮把最常用的四类也接上，
覆盖从"能跑"到"能写"的主干。

### 新增提取器

| 任务 | 产出 | 对应稿件位置 |
|---|---|---|
| `table1` | 各变量组间分布 + 组间 P | 表 1 基线特征 |
| `logistic` | 单/多因素 OR（95% CI）与 P | 表 2 回归结果 |
| `ml_model` | 各算法 AUC 与准确率（无 CI，note 指明去哪补） | 结果段模型性能 |
| `ml_evaluate` | AUC(95% CI)、灵敏度、特异度、PPV/NPV、F1、阈值 | 表 2 诊断/预测效能 |

实测：一个文件跑 4 次分析 → **45 项数值，全部通过 sha256 校验**。

### 两个「写死就会错」的坑

**1. `table1.xlsx` 的列名按分组值动态生成。** 分组取 0/1 时是 `0_stat`/`1_stat`，
取「治疗/对照」时才是 `Treatment_stat`/`Control_stat`。我最初写死前者，
结果一条都提不到。现按 `*_stat`/`*_n` 模式识别并用产物自身标签——
顺带避免了把 0/1 分组误标成「治疗/对照组」这种会写错论文的错。

**2. 分类变量在 `table1` 里每个 level 写一行且内容完全相同。**
照搬会让用户的表 1 出现重复行。现按「变量基名 + 内容」去重并注明「已合并为一行」。

### 变更

- `webapp/app/backfill.py`：`EXTRACTORS` 由 3 个扩到 7 个；`PENDING_TASKS`
  更新为真正未接入的 5 个（`hypothesis`/`psm`/`subgroup`/`ml_feature_select`/`ml_interpretability`）。
- `webapp/tests/test_backfill.py`：夹具改为真跑 7 个分析；新增 6 项断言
  （动态列名、去重、OR 带 CI、AUC 带 CI、无 CI 时必须提示、覆盖范围显式锁定）。

### 验证

| 项 | 结果 |
|---|---|
| `pytest`（开执行开关） | **728 passed, 2 skipped, 0 failed** |
| `test_backfill.py` | 24/24（7 个分析真跑作夹具） |
| 未开执行开关 | 干净跳过，不假绿 |
| `workbench_smoke.js` | 68/68 |

## [Unreleased] · 2026-11-29 结果回填（只读产物，不改稿件）

闭环最后一步：把**已跑分析的真实数值**连出处交给用户。这一步碰的是全链最敏感的地方
——稿件里的数字——所以边界被压到最保守。

### 边界（比代码重要）

| 做法 | 理由 |
|---|---|
| **只读产物，不改稿件正文** | 写不写、怎么写由作者决定并承担署名责任 |
| **只认已落盘产物** | 没跑过的分析这里为空并明说，绝不按画像估一个"AUC 大概 0.8" |
| **逐条 sha256 校验** | 与 `provenance.json` 登记值不符标 `trusted:false`，防手改表格被当结果 |
| **不做算术** | 只取单元格 + 格式化，不重算、不合并、不插补 |

### 新增

| 文件 | 内容 |
|---|---|
| `webapp/app/backfill.py` | 3 个提取器（descriptive / cox / km）+ 溯源 + 可信校验 + Markdown 清单 |
| `webapp/tests/test_backfill.py` | 18 项契约（**真跑分析作夹具**，未开执行开关时干净跳过） |
| `POST /api/workbench/backfill` | `plan_id` 可选；无运行时返回 200 空清单（业务状态，非错误） |

覆盖：样本量、缺失数、各变量描述统计（表 1）、Cox 各层 HR(95%CI) 与 P（表 2）、
KM 中位生存时间与 log-rank P（图注）。`table1`/`logistic`/`ml_model`/`ml_evaluate`
已跑但未接入，在清单「尚未覆盖」里明说。

### 两个真实踩到的 bug（都值得记）

**1. sha256 校验永远失败。** 我一开始从 `manifest.json` 读产物哈希，但它只有
`name/kind/url/size`——哈希在 `provenance.json` 里（「产物校验」是 provenance 的职责）。
走错文件导致所有条目 `trusted=False`，等于校验功能形同虚设。

**2. `sheet_name=None` 不是"默认第一个表"。** pandas 里它的语义是"读全部工作表"并返回
`dict`，下游 `df.empty` 直接炸。这类默认值陷阱在数据读取代码里非常常见。

### 一个量纲陷阱（差点把错数字送进论文）

`km_results.xlsx` 的 `ci_lower/ci_upper` 实测是**生存概率量纲**（0.1–1.0），
而 `median_survival` 是**月**。拼成 `53.0（0.1–1.0）` 会被当成"中位生存时间的 95% CI"
抄进图注。现在只报点估计并在 note 说明，测试 `test_km_median_not_faked_as_time_ci` 守着。

### 验证

| 项 | 结果 |
|---|---|
| `pytest webapp/tests`（开 `KUNAI_ALLOW_SCRIPT_EXECUTION=1`） | **722 passed, 2 skipped, 0 failed** |
| 新增 `test_backfill.py` | 18/18（真实跑 descriptive + cox + km） |
| 未开执行开关时 | 5 passed / 13 skipped（干净跳过，不假绿） |
| `workbench_smoke.js` | **68/68**（新增 12 项结果清单与校验提示） |
| 真实产物核对 | cox HR `1.002（0.995–1.009）`、log-rank P `0.251`，全部 trusted |

## [Unreleased] · 2026-11-29 研究方案包（可交付物）

前几层把"该做什么、缺什么、往哪写"都算清楚了，但结果**都在屏幕上，拿不走**。
研究生真正需要的是能发给导师、能附标书、能存档的一份文件。

### 新增

| 文件 | 内容 |
|---|---|
| `webapp/app/research_pack.py` | 把五层结果合成一份 Markdown：摘要 / 画像 / 路线候选 / 缺口路径 / 稿件骨架 / 思维链路 / 使用说明 |
| `webapp/tests/test_research_pack.py` | 22 项契约测试 |
| `POST /api/workbench/research-pack` | `plan_id` 可选；数据不足时返回 422 并说明怎么改 |

### 设计取舍

**只做组合，不做新判断。** 包里所有内容都来自前面已过测试的模块，
唯一可能出错的是"组合方式"，所以测试重点放在**结构与层级**：
断言恰好 7 个二级标题、无重复编号、骨架被降到 `####` 层——
否则读者会看到两套"一、二、三"。

**默认 Markdown 而非 Word。** 纯文本能进 git、能被导师直接批注、粘到 Word/Overleaf
不丢结构。做 `.docx` 需引入 python-docx 并处理样式，收益远小于维护成本。

**数据不足时拒绝生成。** 返回 422 并说明"通常是缺结局列或分组列"，
而不是给一份只有标题的空壳让用户以为成功了。

### 变更

- `api/workbench.py`：新增端点。`PlanRequest` 增加可选 `data_name`
  （`save_upload` 只落 `<file_id>.<ext>`、原名不入库，方案包要显示文件名时由前端带回，
  避免为此建元数据表）。
- `pages_chat.js`：论文详情新增「导出研究方案包」；骨架新增「下载 .md」。
  下载走 Blob + `URL.createObjectURL`，与站内其他导出（ADMET / 血液入血）同一范式。
- `index.html`：资源版本号提升。

### 验证

| 项 | 结果 |
|---|---|
| `pytest webapp/tests` | **703 passed, 3 skipped, 0 failed** |
| 新增 `test_research_pack.py` | 22/22 |
| `workbench_smoke.js` | 56/56 |
| `tcm_smoke.js` | 27/27 |
| `dom_smoke.js` | 207/207，JS 错误 0 |
| 实际产物 | 353 行 / 9190 字符 / 78 处待填 / 6 张图 / 1 条必补缺口 |

## [Unreleased] · 2026-11-29 方案库去重与知识图谱补全

修掉本会话唯一一条长期失败的测试（`assert 36 == 18`）。顺着它挖出**三个真实缺陷**，
修复后测试套件首次全绿（681 passed / 0 failed）。

### 缺陷一：16 组方案目录是「内容相同、名字不同」的重复

`solutions/` 里存在两套命名规范的历史遗留（短名 `solN.短描述` 与长名
`solN.任务-中心-模态-设计`），同一套方案被复制成两份，在平台上以两个编号重复出现。

**判据全部客观**：逐文件 SHA-256 比对（排除 `img/ results/ models/ features/` 等可再生产物），
15 对完全一致、1 对（环境暴露）后者是超集。保留优先级：
**目录号 == README 标题里的 solN > 内容是超集 > 规范长名**。

结果：`solutions/` 的 `solN.` 目录 58 → 42。归档至 `_archive/solutions_dup_20261129/`，
带 `MANIFEST.md` 与回滚说明。

> `sol6`、`sol14` 仍各有 2 个目录，但**内容确实不同**（2.5D 分类 vs 病理弱监督；
> 组学+深度融合生存 vs 纯组学生存），属同名不同设计，保留。重新编号需人工决策。

### 缺陷二：22 个方案在知识图谱里「静默消失」

`knowledge.SOLUTION_MAP` 只覆盖编号 1–18。19–40 全部落到 `"其他"` 桶，
而「其他」分类不产出——**磁盘上 42 个方案，图谱里只显示 20 个，且没有任何报错**。

已按各自 README 的实际设计补齐 19–40 的映射。修复后 42 个方案全部可见。

### 缺陷三：2 个方案缺 README，平台只能拿目录名当标题

`sol6.deep-radiomics-fusion`（44 文件）、`sol14.deep-radiomics-survival`（26 文件）
是有实质内容的方案，但没有 README。已据各自 `config.yaml` 实参补齐，并写明
**配置里会引入偏倚的地方**（不是文档瑕疵，是运行前必须定的问题）：

- `sol14` 的 `extractor_settings` 三个开关全为 `False` → 「融合」实际退化为纯深度学习
- `sol14` 用同一数据集 `p<0.05` 筛特征再建模 → 选择偏倚、AUC 虚高

### 变更

| 文件 | 变更 |
|---|---|
| `webapp/app/knowledge.py` | `SOLUTION_MAP` 补齐 19–40（22 条），每条注明实际设计 |
| `webapp/tests/test_api.py` | `test_knowledge_solution_mapping` 重写：**从磁盘推导期望**，不再写死数字 |
| `solutions/sol6.deep-radiomics-fusion/README.md` | 新增 |
| `solutions/sol14.deep-radiomics-survival/README.md` | 新增 |
| `_archive/solutions_dup_20261129/` | 16 个重复目录 + `MANIFEST.md` |

### 为什么把「写死 18」改掉

原断言 `total == 18` 有两层问题：
1. 目录一变就红，但红的原因（编号重排）与真缺陷无关，噪声掩盖信号；
2. 更糟的是它让人以为"只有 18 条方案"，从而**掩盖了 19–40 全部失踪**这件事。

新断言从磁盘读 `solN.` 目录数作为期望值。谁新加方案却忘记更新映射表，这里立刻红，
且错误信息直指原因（"图谱 N 条 vs 磁盘 M 个目录"）。

### 验证

| 项 | 结果 |
|---|---|
| `pytest webapp/tests` | **681 passed, 3 skipped, 0 failed**（首次全绿） |
| `workbench_smoke.js` | 53/53 |
| `tcm_smoke.js` | 27/27 |
| `dom_smoke.js` | **207/207**，JS 错误 0 |
| 方案可见性 | 42/42（修复前 20/42） |

## [Unreleased] · 2026-11-29 稿件骨架（最后一公里）

链路走到「缺口路径」之后，用户手上仍是"该做什么"，不是"能交什么"。本次补上最后一层：
**把选中的论文路线变成可填写的结构**。

### 新增

| 文件 | 内容 |
|---|---|
| `webapp/app/manuscript.py` | 六种原型的稿件骨架：题目 / 摘要四段 / 方法分节 / 结果表模板 / **图注模板** / 讨论 / 声明 / 检查表 / 拒稿点，并输出可复制的 Markdown |
| `webapp/tests/test_manuscript.py` | 23 项契约测试（核心是「不得编造数字与引用」） |
| `GET /api/workbench/manuscript/plans` | 可生成骨架的路线清单（无需上传数据） |
| `POST /api/workbench/manuscript` | 按 `plan_id` 生成骨架；缺 `plan_id` → 422，未知路线 → 404 |

### 三条设计底线（均用测试锁定）

1. **只给占位，不给数字。** 所有数据位为 `【待填】`。正则扫描骨架，出现
   `312 例` / `P = 0.03` / `AUC 0.88` / `85.6%` 这类串即测试失败。
2. **不生成假引用。** 扫描 `(Author, 2020)` / `[12]` 形式引用，出现即失败。
3. **只给条目名，不编条目号。** 报告规范每年修订，写死"第 8b 条"下一版即失效。

### 图注单列的理由

审稿人看 KM 图先找「风险人数表 / 中位生存时间 / 组间检验与 P 值」。
图注模板把这些写进 `must_report`，写稿时照着填，省一轮补图。

17 个 chart id 全部配了图注模板与必须报告项；缺失的图会显式标注「暂无模板」，
不静默省略。

### 变更

- `api/workbench.py`：新增 2 个端点。
- `pages_chat.js`：论文详情新增「生成稿件骨架」，骨架以九分区手风琴渲染，
  支持一键复制 Markdown。切换路线时旧骨架自动失效（避免骨架与路线不一致）。
- `style.css` / `index.html`：骨架样式与版本号。

### 验证

| 项 | 结果 |
|---|---|
| `pytest webapp/tests` | **680 passed**, 3 skipped, 1 failed（既有 `solutions/` 重复项） |
| 新增 `test_manuscript.py` | 23/23 |
| `workbench_smoke.js` | **53/53**（新增 10 项骨架渲染） |
| `tcm_smoke.js` 回归 | 27/27 |
| 六种原型骨架 | 全部生成；占位符 63–80 处；方法节 5–6 个；表 2–3 张 |

## [Unreleased] · 2026-11-29 缺口补齐路径

上一轮留下了明确的断点：缺口只说「缺什么」，没说「怎么补」。用户看到「缺外部验证队列」
只会停滞。本次把它做成可执行的岔路口。

### 新增

| 文件 | 内容 |
|---|---|
| `webapp/app/gap_fix.py` | **24 条缺口**目录：严重度（必补/需大修/会被问）、为什么是硬伤、判定门槛、3–4 条补齐路径 |
| `webapp/tests/test_gap_fix.py` | 13 项完整性测试 |
| `GET /api/workbench/gaps` | 缺口目录端点（未上传数据时也能先看"这类研究普遍缺什么"） |

### 变更

- `paper_plan.py`：`_fit_rule` 改为返回 **gap id** 而非文本，文本由 `gap_fix.text()` 单点生成——
  避免「结论改了但补齐路径没跟上」的漂移。`plans()` 新增 `gaps_detail`、`blockers` 字段，
  `gaps` 保持纯文本向后兼容。
- `pages_chat.js`：缺口清单可点开，展开「为什么是硬伤 / 判定门槛 / 三类路径（含工作量与周期）」。
- `style.css`：缺口列表、路径卡样式。`index.html` 版本号提升到 `20261129e` / `style 20261129c`。

### 两类路径的设计取舍

| 路径 | 用途 | 例 |
|---|---|---|
| `public-data` | 有公开队列可移植 | MIMIC-IV / eICU-CRD / NHANES / UK Biobank / TCGA |
| `consortium` | 需多科室协作 | 联合 2–3 家医院回顾性验证 |
| `prospective` | 需新采数据 | 补采空白对照、补辨证判定 |
| `design-change` | 降级设计 | 时间分割验证（TRIPOD 2a）、用 IPTW 替代 PSM |

### 三条硬规则（测试锁定）

1. **每条缺口至少两条出路**——只有一条等于没有决策空间（测试抓出并修掉了 2 条单路径条目）。
2. **每条 `blocker` 必须提供降级设计**——否则没有多中心资源的单人研究者被卡死。
3. **标 `public-data` 必须写明适用边界与确定性**——专科病种通常无对应公开队列，
   代码里写"有公开数据可用"就是误导，这类路径一律标 `待验证`。

### 验证

| 项 | 结果 |
|---|---|
| `pytest webapp/tests` | **657 passed**, 3 skipped, 1 failed（既有 `solutions/` 重复项） |
| 新增 `test_gap_fix.py` | 13/13 |
| `workbench_smoke.js` | **43/43**（新增 9 项缺口交互） |
| `tcm_smoke.js` 回归 | 27/27 |
| 缺口目录 | 24 条：必补 13 / 需大修 9 / 会被问 2 |

## [Unreleased] · 2026-11-29 科研工作台：从数据到论文

用户目标明确：**用 kunai 出论文**。本次把首页从「能跑什么分析」推进到「能出什么文章」，
并把推荐依据摊开可核验。全文见 [`docs/arch/科研工作台-数据到论文.md`](docs/arch/科研工作台-数据到论文.md)。

### 新增

| 文件 | 内容 |
|---|---|
| `webapp/app/paper_plan.py` | 六种论文原型（预后/诊断/横断面/干预/组学/证候），按数据形态打分，输出「设计 + 必需图表 + 工作流 + 缺口」 |
| `webapp/app/wb_trace.py` | 七阶段思维链路：画像 → 打分 → 路线 → 工作流 → 作图 → 技能 → 合规，每条带 `source` |
| `webapp/tests/test_paper_plan.py` | 20 项契约与不变式测试 |
| `webapp/tests/workbench_smoke.js` | 34 项 DOM 交互测试 |
| `docs/arch/科研工作台-数据到论文.md` | 设计与两条方法学红线的说明 |

### 变更

- `api/workbench.py`：新增 `POST /api/workbench/paper-plan`、`POST /api/workbench/trace`。
- `pages_chat.js`：上传数据后**并行**给出分析路线与论文路线；选中论文路线展开思维链路，
  「用这条路线出论文」把完整工作流写进输入框（不代发）。
- `style.css`：论文路线详情卡、思维链路样式。
- `index.html`：资源版本号提升到 `20261129d`。

### 两条方法学红线（做成可检出的行为）

1. **有随访时间+事件时不得当普通二分类**——会丢弃删失信息、偏倚事件率。
   实现：`diagnosis` 路线降权 0.16 并在 `gaps` 写明。效果：预后 88% 排第一，诊断降到 74%。
2. **证候客观化必须报告一致性（Kappa）**——缺失时该结论在方法学上不成立，写进固定缺口。

### 交互约束（测试锁定）

| 约束 | 状态 |
|---|---|
| 不选模式也能提问 | 原本已实现，本次补 DOM 测试确认 |
| 模式再点一次取消 | 同上 |
| 首页即科研工作台 | 同上 |
| 侧栏可隐藏（`Ctrl+B`） | 同上 |
| 论文路线渲染 / 思维链路渲染 | 新增 34 项 DOM 检查 |

### 验证

| 项 | 结果 |
|---|---|
| `pytest webapp/tests` | **644 passed**, 3 skipped, 1 failed（既有 `solutions/` 重复项，未改） |
| 新增 `test_paper_plan.py` | 20/20 |
| 新增 `workbench_smoke.js` | 34/34 |
| 端到端（合成 420 行随访表） | upload → recommend 3 条 → paper-plan 4 条 → trace 23 步，全 200 |
| 引用资产校验 | 全部 chart id 存在于 217 张图库；全部技能目录存在于 `skills/`（99 个） |

## [Unreleased] · 2026-11-29 中医药统一支撑能力

在既有 `tcm_hub`（八域 × 场景）之上，补齐需求中的「数据治理 / 模型调用 / 成果管理与论文产出」三块，
并把前端从单页升级为四页签工作台（版式对齐 BioNexus：居中标题 + 顶部页签 + 胶囊按钮）。

### 新增

| 文件 | 内容 |
|---|---|
| `webapp/app/tcm_models.py` | 38 个模型槽位，每槽声明 `kind`（规则/传统ML/深度/大模型/检索）、`impl`、`needs`、`callable` |
| `webapp/app/tcm_governance.py` | 7 类数据治理策略（标识符/脱敏/必填元数据/入库质控/伦理/留存）+ 4 道通用关卡 + 4 条原则 |
| `webapp/app/tcm_outputs.py` | 7 类成果登记规范 + 7 条论文产出路线（报告规范→期刊→自查清单→易踩的坑） |
| `webapp/tests/test_tcm_platform.py` | 28 项契约与不变式测试 |
| `docs/arch/中医药统一支撑能力.md` | 需求→实现映射、状态语义、缺口分析、下一步优先级 |

### 变更

- `webapp/app/api/tcm.py`：端点由 2 个扩到 8 个。非法 `domain` 返回 **404 而非空列表**
  （空列表会让前端显示"该域无模型"，掩盖真实原因是参数拼错）。
- `webapp/static/assets/pages_tcm.js`：四页签（能力域 / 模型调用 / 数据治理 / 成果与论文），
  四个接口并发拉取、切页签不打卡。
- `style.css`：新增数字卡、治理卡片、成果三列等样式；`index.html` 资源版本号提升到 `20261129a`。

### 锁定的不变式（测试强制）

1. 标 `ready` 的槽位**必须有** `impl`——不许出现"名字漂亮但背后是空的"
2. 标 `plan` 的槽位**必须有** `needs`——不许只说"规划中"不说缺什么
3. 八域键与七类数据键必须跨模块**完全一致**（多一个域前端找不到标签，少一个域凭空消失）
4. 期刊名**不含数字**（不编造影响因子与分区）
5. 高敏感数据必须同时列出标识符与脱敏手段

### 诚实基线（2026-11-29 实测）

38 个模型槽位：**7 可调 / 15 半可调 / 16 未实现**（可调占比 18.4%）。
分域：药物研发 4/7 可调，中草药 0/5，特色诊断 0/5。缺口最硬的是舌诊/面诊/脉诊，
以及作为一切前提的**证候标签体系**。

## [Unreleased] · 2026-11-29 目录规范化

没有改动任何业务逻辑与接口契约；本次全部变更为**目录结构、文档归档、发布配置**。
验证方式见文末。

### 新增

- `release/`：四端发布层（`web/` `win/` `mac/` `linux/` `common/`），
  把 win / mac / linux / web 的差异收敛到构建配置，不动源码目录。
- `.github/workflows/release.yml`：四端 CI 矩阵骨架。Nuitka 无法交叉编译，
  因此 Windows / macOS / Linux 各用自己的 runner。
- `docs/user/` `docs/arch/` `docs/methods/` `docs/acceptance/` `docs/ops/` `docs/delivery/`
  六类子目录，各含 `index.md` 说明收录标准。
- `webapp/content/tutorials/`：运行时消费的教学教程从 `webapp/docs/教程/` 迁入，
  与纯前端资源分离（`TUTORIALS_DIR` 已同步更新）。
- `tools/check_paths.py`：路径不变量扫描器，区分「真违规」与「已被 legacy_to_current 兼容」，
  可接入 CI（发现真违规退出码非零）。
- `tools/migrate_docs.py`：文档迁移与链接重算工具，附回滚表。

### 变更

- 文档归档：`docs/` 由 56 篇扁平改为六类；`webapp/docs/` 的 25 篇设计文档并入
  `docs/arch/modules/`，16 份 `*.mermaid` 架构图源码同目录；验收证据移入
  `docs/acceptance/assets/`。全仓 55 条相对链接已重算。
- `mkdocs.yml` 导航重建，43 项与磁盘文件一一对应。
- `tools/protect.json`：加密范围明确为 T1/T2 算法包，`enabled` 保持 `false`
  （源码明码可跑可调试），补齐排除项与四端产物路径说明。
- `webapp/run.py`：移除硬编码 `D:/kunai/data`，改为按入口文件位置反推仓库根——
  原写法在 macOS / Linux 与换机部署时必然失效。
- `.env.example`：补齐 `KUNAI_HOME`、`KUNAI_DATA_DIR`、`KUNAI_EXTERNAL_DATA`、
  `KUNAI_ALLOW_SCRIPT_EXECUTION`、`KUNAI_RELEASE_KEY`。
- `webapp/README.md`：目录结构改为「六区」说明，并给出不物理拆分前后端的理由。
- 失效引用修复：`apps/desktop` → `frontend/desktop`（9 处，涉及 `medprotect`、
  `medserver`、`frontend/desktop/*.mjs` 与架构文档）。

### 移除 / 归档

全部可回溯，清单见 `_archive/cleanup_20261129/MANIFEST.md`：

- 27 个 `*.bak_2026*` 时间戳副本
- `webapp/static/_bak_width/`（60 文件，全仓零引用）
- `webapp/web/`（36 个孤立 YAML 清单，无代码加载）
- 5 个代码区 `__pycache__`、10 个 `_archive` 内 pytest 临时目录归位
- 1 个 0 字节 pip 重定向残留文件

### 已知遗留（本次未改，属既有债务）

- `packages/medstat` 内 6 处裸写 `E:/kunai/...` 的数据路径。未改的原因：
  这些路径参与运行期取数，改动会改变分析实际读取的数据集，与「功能不变」冲突。
  逐条位置见 `tools/check_paths.py` 的输出。
- `docs/methods/期刊可视化与结果图规范.md` 中 5 条指向 `../pipeline/...` 与
  `RESULT_FIGURE_SPEC.md` 的链接在迁移前即失效（对应文件从不存在），未臆造补文件。

### 验证

| 项 | 结果 |
|---|---|
| `from app.main import app` | 通过，55 条路由 |
| `STATIC_DIR` / `TUTORIALS_DIR` / `ASSET_DOC` | 三者均 `exists=True`，教程 18 篇 |
| `pytest webapp/tests` | **596 passed, 3 skipped, 1 failed**（失败项见下，属既有） |
| mkdocs 导航 | 43 项全部命中磁盘文件 |
| md 死链检查 | 257 个 md；剩余 8 条均为迁移前既有 |
| `tools/check_paths.py` | 库代码真违规 6 处（既有 medstat 遗留） |

**失败的 1 项**：`tests/test_api.py::test_knowledge_solution_mapping`（`assert 36 == 18`）。

原因不在本次改造：该断言求和 `solutions/` 目录下的方案数，而磁盘上现有 **58 个 `solN.` 目录**，
其中 `sol1`–`sol18` **各存在 2 个不同命名的副本**（如 `sol1.radiomics-clinical-binary` 与
`sol1.radiomics-single_center-clinical` 并存）。测试注释写的是「2026-11-23 由原 40 条合并去重」，
说明去重只做了一半：`_archive/solutions_superseded/` 已归档 22 个"被替代"方案，
但同名副本仍留在 `solutions/`。

**未修的原因**：删哪个留哪个属于内容决策，会直接改变平台列出的方案清单，
与「保持现有功能不变」冲突。需要你确认保留规则后再处理。
