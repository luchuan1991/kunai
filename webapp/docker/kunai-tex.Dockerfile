# kunai 沙箱镜像（含 TeX）——「编译 PDF」那一步需要的镜像
#
# 为什么单独一层而不是塞进主镜像
# ------------------------------
# TeX Live 全套 4-5 GB，而**只有最后一步编译**需要它。让每个任务都背着 4 GB 跑，
# 冷启动和磁盘占用都不可接受。做法：
#   - 默认用 kunai-sandbox:latest（无 TeX）→ 编译步骤记 skipped；
#   - 需要真出 PDF 时，配 KUNAI_SANDBOX_IMAGE=kunai-tex:latest。
#
# 只装 xelatex 需要的那部分（建议用 texlive-xetex + 中文宏包），不要 texlive-full。

FROM kunai-sandbox:latest

USER root

RUN apt-get update && apt-get install -y --no-install-recommends \
        texlive-xetex \
        texlive-latex-recommended \
        texlive-latex-extra \
        texlive-fonts-recommended \
        texlive-lang-chinese \
        latexmk \
        make \
        && rm -rf /var/lib/apt/lists/*

# 预生成 xelatex 格式文件：第一次编译要 30-60 秒，预生成后降到 2-3 秒
RUN fmtutil-user --byfmt xelatex || true

USER kunai
WORKDIR /work
CMD ["python", "-c", "print('kunai tex sandbox ready')"]
