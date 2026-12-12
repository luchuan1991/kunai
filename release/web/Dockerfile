# syntax=docker/dockerfile:1
# ============================================================================
# kunai · web 端镜像
#
# 构建（在仓库根执行）：
#   bash release/web/build.sh      # 版本号从 webapp/pyproject.toml 读，不手抄
#   或手动：docker build -f release/web/Dockerfile \
#             --build-arg KUNAI_VERSION=$(python release/common/version.py) \
#             -t kunai-web:<版本> .
#
# 为什么从仓库根构建：镜像需要同时 copy webapp/ 与 packages/，
# kunai_runtime 会把 packages/* 注入 sys.path，缺一不可。
# ============================================================================
FROM python:3.11-slim

# 版本号只从 pyproject 来（release/common/version.py 读、build.sh 传）。
# 不写死的好处：镜像自带可追溯的 version label，`docker inspect` 就能看出跑的是哪版。
ARG KUNAI_VERSION=0.0.0-dev
LABEL org.opencontainers.image.title="kunai-web" \
      org.opencontainers.image.version="${KUNAI_VERSION}"
ENV KUNAI_VERSION=${KUNAI_VERSION}

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    KUNAI_DATA_DIR=/data \
    KUNAI_ALLOW_SCRIPT_EXECUTION=false

# SimpleITK / opencv / reportlab 的运行时系统库
RUN apt-get update && apt-get install -y --no-install-recommends \
        libgl1 libglib2.0-0 libgomp1 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# 先只拷贝依赖声明，让 pip 层可被缓存
COPY webapp/pyproject.toml webapp/README.md /app/webapp/
COPY pyproject.toml /app/

# 装平台本体（按需删掉 imaging / ml 可显著减小体积）
RUN pip install --upgrade pip \
 && pip install "/app/webapp[stat,ml,imaging]"

# 再拷源码与算法包
COPY webapp /app/webapp
COPY packages /app/packages
COPY kunai_paths.py kunai_runtime.py /app/

# 运行产物与数据不落进镜像层
VOLUME ["/data"]
RUN mkdir -p /data

WORKDIR /app/webapp
EXPOSE 8000

# 注意：不要用 --host 0.0.0.0 直接对外，外面应有一层 nginx 终止 TLS。
# 容器内必须绑 0.0.0.0，否则宿主机健康检查与反代都连不上。
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
    CMD python -c "import urllib.request,sys; \
sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health',timeout=3).status==200 else 1)"

CMD ["python", "run.py", "--host", "0.0.0.0", "--port", "8000"]
