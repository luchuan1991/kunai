# release/web · 服务器与内网部署

**目标形态**：一台服务器（或医院内网一台机器）跑 uvicorn，多人通过浏览器访问。
代码不编译——代码本来就在服务端，编译对保护没有增量。

## 与前端的 nginx 协作

三层结构，别把 uvicorn 直接暴露到公网：

```
浏览器 ──TLS──▶ nginx ──HTTP──▶ uvicorn 127.0.0.1:8000
                 │                  │
                 ├─ /static/*  由 uvicorn 的 StaticFiles 托管（前端在包内）
                 ├─ /api/*     反代到 uvicorn
                 └─ 大文件上传   client_max_body_size 调大
```

`webapp/app/main.py` 里 `app.mount("/static", StaticFiles(...))` 已经把前端挂在应用内，
所以 nginx **不需要**单独 serve 静态目录——少一份配置，少一处不一致。

## 起服务

```bash
# 方式一：本地直跑（开发 / 单机内网）
python backend/run.py --host 127.0.0.1 --port 8000

# 方式二：docker compose（推荐用于长期运行）
KUNAI_VERSION=$(python release/common/version.py) \
  docker compose -f release/web/docker-compose.yml up -d --build

# 方式三：一键建镜像（版本号从 pyproject 读，不手抄）
bash release/web/build.sh

# 方式四：裸 docker（自己管版本时）
docker build -f release/web/Dockerfile \
  --build-arg KUNAI_VERSION=$(python release/common/version.py) \
  -t kunai-web:$(python release/common/version.py) .
docker run -d -p 8000:8000 -v kunai-data:/data \
  kunai-web:$(python release/common/version.py)
```

> 版本号只在 `webapp/pyproject.toml` 写一次，镜像 tag 与 `org.opencontainers.image.version`
> 标签都由 `release/common/version.py` 派生。查在跑的是哪版：
> `docker inspect --format '{{ index .Config.Labels "org.opencontainers.image.version" }}' kunai-web`

## 必须显式设置的环境变量

| 变量 | 作用 | 不设的后果 |
|---|---|---|
| `KUNAI_DATA_DIR` | 数据根目录 | 回退到包内相对路径，容器重启即丢 |
| `KUNAI_ALLOW_SCRIPT_EXECUTION` | 是否允许"点按钮真跑"分析 | 默认 `false`，临床部署**必须**保持 false |
| `KUNAI_EXTERNAL_DATA` | 外部只读数据源 | 部分数据集页为空 |

`webapp/run.py` 目前有一段把 `D:/kunai/data` 设为默认外部数据源——这是 Windows 单机的
历史便利写法，服务器部署会被 `KUNAI_EXTERNAL_DATA` 覆盖，但**新部署不要依赖它**。

## 多用户与数据隔离

uvicorn 单进程 + 内存态 session 只适合**单人或小团队**。多人场景需要：

| 缺口 | 现状 | 建议 |
|---|---|---|
| 会话持久化 | 内存，重启丢 | 接 Redis 或换 SQLite |
| 用户体系 | 无 | 前置 SSO（医院统一认证），kunai 不自己做账号 |
| 任务并发 | 线程池 | 上任务队列（RQ / Celery） |

这三项**未实现**，不要在没有前置 SSO 的情况下把 web 端直接开给不特定用户。

## 文件

| 文件 | 用途 |
|---|---|
| `Dockerfile` | 单阶段构建，装 `webapp[stat,ml,imaging]` |
| `docker-compose.yml` | 挂载数据卷、设环境变量、健康检查 |
| `nginx.conf.example` | TLS 终止 + 反代 + 上传体积 |
