# kunai 沙箱镜像（P0 对内用）
#
# 设计口径
# --------
# 1. **只装跑得出结果的最小依赖**：numpy / pandas / scipy / matplotlib / statsmodels /
#    lifelines。镜像越大，启动越慢，而每个任务都是一次 `docker run --rm`，
#    冷启动成本直接体现为用户等待。
# 2. **不装任何密钥、不放数据**：容器只挂 `<workspace>:/work`，其余全是只读镜像层。
# 3. **中文字体必须装**：不装的话图里的中文全是方块（Noto CJK 约 60 MB，
#    这个钱必须花——科研图没有中文标签等于不能用）。
# 4. **缺省非 root**：容器内用 uid 1000 运行，配合宿主 workspace 权限，
#    即使容器逃逸也只是个普通用户。

FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    MPLBACKEND=Agg \
    PYTHONIOENCODING=utf-8 \
    LANG=C.UTF-8

# 中文字体 + 最小系统库（matplotlib 需要 fontconfig/freetype；TeX 由单独镜像或模板提供）
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates \
        fonts-noto-cjk \
        fonts-noto-cjk-extra \
        fontconfig \
        libpng16-16 \
        libfreetype6 \
        && fc-cache -fv \
        && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \
        numpy==1.26.4 \
        pandas==2.2.2 \
        scipy==1.13.1 \
        matplotlib==3.9.1 \
        seaborn==0.13.2 \
        statsmodels==0.14.2 \
        lifelines==0.29.0 \
        openpyxl==3.1.5 \
        PyMuPDF==1.24.9 \
        networkx==3.3

# 预生成 matplotlib 字体缓存：否则每个新容器第一次画图要多花 5-8 秒扫字体
RUN python -c "import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt; plt.figure(); plt.savefig('/tmp/_warm.png')" \
        && rm -f /tmp/_warm.png

# 非 root 运行：uid 1000 与常见 Linux 宿主用户对齐，挂载目录权限不会打架
RUN useradd -m -u 1000 kunai && mkdir -p /work && chown kunai:kunai /work
USER kunai
WORKDIR /work

# 默认命令只是占位：执行器会覆盖成具体的 python/命令
CMD ["python", "-c", "print('kunai sandbox ready')"]
