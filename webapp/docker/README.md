# Docker 沙箱：构建与自检

> 目标：**一条命令构建镜像，一条命令验证沙箱真的隔离了**。
> 这两件事没被验证过之前，`KUNAI_SANDBOX=docker` 只能算"写了代码"，不能算"能上云"。

---

## 一、构建

```bash
cd webapp/docker
docker build -f kunai-sandbox.Dockerfile -t kunai-sandbox:latest .
```

首次约 3-5 分钟（下 Debian 源 + pip）。之后改代码不用重建。

要真出 PDF 再叠一层（约 +800 MB，含 xelatex 与中文宏包）：

```bash
docker build -f kunai-tex.Dockerfile -t kunai-tex:latest .
# 然后启动时：KUNAI_SANDBOX_IMAGE=kunai-tex:latest
```

## 二、四道自检（全部要有明确输出，不能靠"看起来正常"）

```bash
# 1) 镜像里确实有依赖与中文字体
docker run --rm kunai-sandbox:latest python -c \
  "import numpy,pandas,scipy,matplotlib,statsmodels,lifelines;print('deps ok')"
docker run --rm kunai-sandbox:latest fc-list :lang=zh | head -3

# 2) 网络确实断掉（这是隔离的核心，必须真测）
docker run --rm --network=none kunai-sandbox:latest python -c \
  "import urllib.request as u;u.urlopen('https://pypi.org',timeout=3)" ; echo "exit=$?"
#   期望：非 0（URLError / timeout）。exit=0 说明网络没断，不许上线。

# 3) 只读 rootfs：写 / 之外必须失败
docker run --rm --read-only --tmpfs /tmp:rw,size=64m kunai-sandbox:latest \
  sh -c 'touch /evil && echo BAD || echo "readonly ok"'

# 4) 非 root 运行
docker run --rm kunai-sandbox:latest id
#   期望：uid=1000(kunai)
```

## 三、让 kunai 用上它

```bash
set KUNAI_SANDBOX=docker
set KUNAI_SANDBOX_IMAGE=kunai-sandbox:latest   # 或 kunai-tex:latest
..\.venv_pnp\Scripts\python.exe run.py
```

启动后 `/api/health` 里能看到：

```json
"sandbox": {"kind": "docker", "available": true, "detail": "ok"}
```

`available:false` 时**不会降级到 local**，而是直接拒绝执行任务（见 `app/sandbox.py` 的
`make_driver`）。宁可演示失败，也不能让人以为隔离了其实没有。

## 四、容器内执行长什么样

执行器调用 `driver.run(["python", "figure1_code.py"], cwd=ws)` 时，实际展开为：

```
docker run --rm -i \
  --network none \
  --cpus 2 --memory 4096m --pids-limit 512 \
  --security-opt no-new-privileges \
  -v <webapp>/var/agent/workspaces/<task_id>:/work \
  -w /work \
  -e MPLBACKEND=Agg -e PYTHONIOENCODING=utf-8 \
  --read-only --tmpfs /tmp:rw,size=512m \
  kunai-sandbox:latest python figure1_code.py
```

三个必须注意的地方：

1. **`-w` 用容器路径不是宿主路径**：`cwd` 会被换算成 `/work/<相对路径>`。
   写错的话表现是"文件找不到"，而不是权限错——很容易误判成数据没上传。
2. **只挂 workspace**：`/data` 之类的原始数据目录不挂，防止任务把只读数据写坏。
   要读原始数据，先由控制面复制进 workspace（这一步也顺带做了去标识化检查）。
3. **`--read-only` 与 matplotlib**：matplotlib 要写字体缓存，所以必须给 `/tmp` 挂 tmpfs，
   并把 `MPLCONFIGDIR` 指到 `/tmp`。漏了这条，画图会以"Read-only file system"失败。

## 五、Windows 上的注意事项

本机是 Windows + Git Bash 时：

* 路径要转成 Docker 认的形式（`D:\kunai\...` → `/d/kunai/...` 或 `//d/kunai/...`），
  当前实现直接把宿主绝对路径塞给 `-v`，Docker Desktop 能接受 Windows 路径；
* **首次挂载会提示共享磁盘权限**，需要在 Docker Desktop 设置里勾上 D 盘；
* 若用 WSL2 后端，容器内看到的文件属主可能是 root，此时镜像里的 uid 1000
  写 `-v` 目录会 Permission denied → 给 `KUNAI_VAR_DIR` 换个非 NTFS 的卷，或
  在 Docker Desktop 里开 `--user $(id -u):$(id -g)`（当前实现固定 uid 1000）。

## 六、没装 Docker 时怎么办

本机没 Docker 也能跑（`KUNAI_SANDBOX=local`），但要清楚代价：

| | local | docker |
|---|---|---|
| 任务能跑 | ✅ 全部 | ✅ 全部（tex 镜像才有 PDF） |
| 隔离 | ❌ 与平台同权限 | ✅ 无网络/只读/限额 |
| 用户上传的技能 | ⚠️ 等于让它在平台上跑 | ✅ 关在容器里 |
| 多用户同时跑 | ⚠️ 会抢 GIL 与临时目录 | ✅ 各自容器 |

**结论**：单人本机演示用 local 没问题；一旦开放注册给第二个人，就必须切 docker。
