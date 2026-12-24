from pathlib import Path
import os as _os
import subprocess as _subprocess


def _no_window_kwargs() -> dict:
    """Windows 上隐藏子进程控制台窗口。

    不隐藏的话，每个探测都会闪一个黑窗口；像 R 这种需要"选打开方式"的，
    会直接弹对话框并把服务启动卡住。CREATE_NO_WINDOW 只影响窗口，不影响输出捕获。

    注意：这个函数必须是**模块级**的。它一度写在 ``_probe_runtimes()`` 内部，
    而 ``_probe_manifest()`` 也要用，结果每次启动都抛 NameError —— 实验室目录
    整体加载失败，前端所有卡片显示"未安装"。
    """
    if _os.name != "nt":
        return {}
    return {"creationflags": getattr(_subprocess, "CREATE_NO_WINDOW", 0x08000000)}


# ---------------------------------------------------------------------------
# 实验室目录的种子数据（开箱即用的软件 / 数据库 / 模型）
#
# 口径（2026-12-06 由用户确认）
# ----------------------------
# **实验室目录 = 现在的科研工具箱**。不另编一套清单：调用类工具（技能/软件）
# 由 ``cap_catalog``（253 个已注册能力）与 ``static/tools/``（工具箱算法目录）
# 在运行时读出，本文件只负责**数据**（数据库）与**模型**这两类不存在于工具箱里的东西。
#
# 这样做的直接好处：实验室里出现的每一张卡片，点「使用」后都能真的被 Agent 调用；
# 反过来，工具箱里新增一个能力，实验室自动多一张卡片，不用改两处。
# ---------------------------------------------------------------------------

from . import agent_store

DISCIPLINES = ["通用", "统计与机器学习", "数学", "物理", "化学与材料", "地球与环境",
               "生命科学", "工程", "医学与临床研究", "社会科学与经济", "人文学科"]

#: 能力线的中文名 → 学科。用于把 cap_catalog 的 line 映射到实验室的学科树。
LINE_DISCIPLINE = {
    "stats": "统计与机器学习", "ml": "统计与机器学习", "dl": "统计与机器学习",
    "llm": "通用", "radiomics": "医学与临床研究", "omics": "生命科学",
    "causal": "统计与机器学习", "tcm": "医学与临床研究", "hd": "医学与临床研究",
    "viz": "通用", "kg": "生命科学", "tools": "通用", "figures": "通用",
}

#: 运行时探测命令。键与 RUNTIMES 里的 manifest.probe 对应。
#: 值是"候选可执行文件名"，命中任意一个即视为已安装。
#: latex / r / docker 不在这里——那三个有特殊情况（TeX 可能在注册表 PATH、
#: R 要用 Rscript 而非 R、docker 要看沙箱配置），在 _probe_runtimes 里单独处理。
PROBE_COMMANDS = {
    "python": ("python3", "python"),
    "octave": ("octave", "octave-cli"),
    "nextflow": ("nextflow",),
    "snakemake": ("snakemake",),
    "pandoc": ("pandoc",),
    "pspp": ("pspp", "psppire"),
    "avogadro": ("avogadro", "avogadro2"),
    # OpenFOAM 的命令带版本号（如 foamRun、simpleFoam），没有统一的 --version；
    # 认 foamVersion 这个脚本或 solvers 目录里的典型命令。
    "openfoam": ("foamVersion", "simpleFoam", "foamRun"),
    "freecad": ("freecad", "FreeCAD", "freecadcmd"),
    "paraview": ("paraview", "pvpython"),
    "praat": ("praat", "praat-barren"),
    "mfa": ("mfa",),
    "netlogo": ("netlogo", "NetLogo"),
    "gephi": ("gephi",),
    # FSL 没有统一的 --version；bet/flirt 任一存在即视为已装
    "fsl": ("fslhd", "bet", "flirt", "fslmaths"),
    "dcm2niix": ("dcm2niix",),
    # 神经影像工具普遍没有统一 --version，用代表性命令探测
    "afni": ("afni", "afni_proc.py", "3dinfo"),
    "ants": ("antsRegistration", "N4BiasFieldCorrection", "antsApplyTransforms"),
    "spm": ("spm12", "standalone", "cat12"),
    "fastsurfer": ("run_fastsurfer.sh", "FastSurferCNN"),
    "orthanc": ("Orthanc", "orthanc"),
    "plastimatch": ("plastimatch",),
    "elastix": ("elastix",),
    "eeglab": ("eeglab",),
    "smr": ("smr",),
    "magma": ("magma",),
    "synthea": ("synthea", "synthea.jar"),
    "qupath": ("QuPath", "qupath"),
    "mricrogl": ("mricrogl", "MRICroGL"),
    "weasis": ("weasis",),
    # EDFbrowser / SigViewer 都无 --version，按可执行文件名探测
    "edfbrowser": ("edfbrowser", "EDFBrowser"),
    "sigviewer": ("sigviewer", "SigViewer"),
    # R Commander 是 R 包，靠 Rscript 探测；EZR 为 RcmdrPlugin.EZR
    "rcmdr": ("Rscript", "R"),
    # 生信工具普遍没有统一 --version，按代表性可执行名探测
    "samtools": ("samtools", "bcftools"),
    "salmon": ("salmon", "kallisto"),
    "fastp": ("fastp", "fastqc"),
    "gatk": ("gatk", "gatk-launch"),
    "kraken2": ("kraken2", "bracken"),
    "qiime2": ("qiime",),
    "bakta": ("bakta", "amrfinder"),
    "blast": ("blastn", "blastp", "diamond", "mmseqs"),
    "iqtree": ("iqtree2", "iqtree", "raxml-ng"),
    # MACS3 的可执行名是 macs3，旧版叫 macs；HOMER 的主命令是 findMotifsGenome.pl 与 makeTagDirectory
    "macs3": ("macs3", "findMotifsGenome.pl", "makeTagDirectory"),
    # 比对与计数工具，多数没有统一 --version；用代表性命令探测
    "bedtools": ("bedtools", "bedops"),
    "seqkit": ("seqkit", "seqtk", "csvtk"),
    "bwa": ("bwa", "bwa-mem2"),
    "bowtie2": ("bowtie2", "hisat2"),
    "star": ("STAR", "star"),
    "minimap2": ("minimap2",),
    "featurecounts": ("featureCounts", "stringtie"),
    "multiqc": ("multiqc",),
    # 变异注释与群体遗传
    "picard": ("picard", "picard.jar"),
    "vep": ("vep", "variant_effect_predictor.pl"),
    "snpeff": ("snpEff", "snpEff.jar"),
    "plink": ("plink", "plink2"),
    "regnie": ("regenie",),
    "shapeit5": ("shapeit5", "shapeit4", "beagle.jar", "beagle"),
    "prsice": ("PRSice_linux", "PRSice", "PRSice.R"),
    # 组装与质控
    "spades": ("spades.py", "megahit", "flye", "unicycler"),
    "medaka": ("medaka", "NanoPlot", "racon"),
    "busco": ("busco",),
    "checkm2": ("checkm2", "metabat2", "semibin2", "semiBin2"),
    "prokka": ("prokka",),
    "snippy": ("snippy",),
    # 序列与结构
    "hmmer": ("hmmsearch", "hmmscan", "hmmer", "infernal"),
    "mafft": ("mafft", "muscle", "clustalo"),
    "deeptools": ("bamCoverage", "bigwigCompare", "computeMatrix"),
    "bismark": ("bismark", "bismark_genome_preparation"),
    "crispresso2": ("CRISPResso", "CRISPResso2"),
    "foldseek": ("foldseek", "USalign", "TMalign"),
    "sratoolkit": ("prefetch", "fasterq-dump", "datasets", "esearch"),
    # 桌面应用
    "fiji": ("fiji", "ImageJ", "fiji-linux64"),
    "igv": ("igv", "igv.sh"),
    "cytoscape": ("cytoscape", "Cytoscape"),
    "artemis": ("artemis", "act"),
    "jalview": ("jalview",),
    "cellprofiler": ("cellprofiler", "CellProfiler"),
    "julia": ("julia",),
    # Java 没有统一可执行名，认 java 与 javac；Micromamba 是单文件可执行
    "openjdk": ("java", "javac"),
    "micromamba": ("micromamba",),
    "turing": ("julia",),        # Turing.jl 装在 Julia 里，有 julia 就代表可能可用
    "cmdstan": ("stanc", "cmdstan"),
    "node": ("node",),
    "conda": ("conda",),
    "quarto": ("quarto",),
    "typst": ("typst",),
    "ffmpeg": ("ffmpeg",),
    # ImageMagick 7 起主命令是 magick；6 及之前的 convert 在 Windows 上
    # 还跟系统自带的 convert.exe（磁盘格式转换）撞名，所以只认 magick。
    "imagemagick": ("magick",),
    "tesseract": ("tesseract",),
    "vosviewer": ("VOSviewer", "vosviewer"),
    "gimp": ("gimp", "gimp-console"),
    "inkscape": ("inkscape",),
    "libreoffice": ("soffice", "libreoffice"),
    "chrome": ("google-chrome", "chrome", "chromium", "chromium-browser"),
    "intel-fortran": ("ifx", "ifort"),
    "fpm": ("fpm",),
}

#: 运行时白名单（这些是「软件与工具」里的运行时，不是能力）
RUNTIMES = [
    {"slug": "python", "name": "Python", "version": "v3.12", "category": "运行时",
     "discipline": "通用",
     "summary": "Python 运行时，科学计算栈齐全：NumPy / SciPy / pandas / statsmodels / "
                "scikit-learn / Matplotlib，另有 CPU 版 PyTorch 与 JAX。"
                "少数互相冲突的库放在各自 conda 环境里。无 GPU。",
     "manifest": {"check": "import numpy, scipy, pandas, sklearn, matplotlib",
                  "probe": "python"}},
    {"slug": "r", "name": "R", "version": "v4.6.1", "category": "运行时", "discipline": "通用",
     "summary": "R 运行时，预装 CRAN 与 Bioconductor 3.23 全套。"
                "Seurat / DESeq2 / clusterProfiler / ComplexHeatmap / org.Hs.eg.db 直接加载，"
                "未预编译的包几秒即可装好。可作 Jupyter 内核。",
     "manifest": {"check": "Rscript --version", "probe": "r"}},
    {"slug": "octave", "name": "GNU Octave", "version": "v8.4", "category": "运行时",
     "discipline": "通用",
     "summary": "与 MATLAB 语法兼容的数值计算环境，可直接跑大多数 .m 代码。"
                "带 18 个工具箱（统计、信号、图像、控制），以及 MATPOWER 与 YALMIP。",
     "manifest": {"check": "octave --version", "probe": "octave"}},
    {"slug": "julia", "name": "Julia", "version": "v1.12.7", "category": "运行时",
     "discipline": "通用",
     "summary": "预装 DifferentialEquations / JuMP / ModelingToolkit 等，"
                "常用包已预编译、几秒加载。另有 ControlSystems / Gridap / Ferrite / "
                "Circuitscape / Symbolics / Flux / Turing，JuMP 配 HiGHS 与 Ipopt 求解器。",
     "manifest": {"check": "julia --version", "probe": "julia"}},
    {"slug": "node", "name": "Node.js", "version": "v22", "category": "运行时",
     "discipline": "通用",
     "summary": "JavaScript 运行时。生成 Word / PowerPoint / PDF 所依赖的库、"
                "以及 mermaid 流程图与时序图渲染都要它；也可跑论文附带的 JS 代码。",
     "manifest": {"check": "node --version", "probe": "node"}},
    {"slug": "openjdk", "name": "OpenJDK", "version": "v21 / v17", "category": "运行时",
     "discipline": "通用",
     "summary": "Java 运行时，供 Fiji、IGV、Cytoscape、GATK 等工具使用。"
                "默认是 21 版，17 版供 Cytoscape 等仍要求它的桌面工具使用。"
                "Nextflow、Tabula、VOSviewer 等 Java 工具都在其上运行。",
     "manifest": {"check": "java -version", "probe": "openjdk"}},
    {"slug": "micromamba", "name": "micromamba", "version": "v2.3", "category": "运行时",
     "discipline": "通用",
     "summary": "安装更多 conda 包，环境跨任务保留。"
                "包来自 conda-forge 与 bioconda。环境放在持久盘上，暂停与重启后仍在；"
                "装在系统里的软件在主重置后会丢失。Python 项目也可以用 uv。",
     "manifest": {"check": "micromamba --version", "probe": "micromamba"}},
    {"slug": "latex", "name": "TeX Live", "version": "v2023", "category": "命令行工具",
     "discipline": "通用",
     "summary": "完整 TeX Live，含 latexmk、biber 与支持中文的 XeLaTeX。"
                "期刊与学位论文模板可直接编译，ctex 与 GB/T 7714 参考文献样式齐全。",
     "manifest": {"check": "xelatex --version", "probe": "latex"}},
    {"slug": "pandoc", "name": "Pandoc", "version": "v3.1", "category": "命令行工具",
     "discipline": "通用",
     "summary": "Markdown / Word / LaTeX / HTML 互转。可排参考文献："
                "CSL 官方样式已装，含 GB/T 7714—2015 三种样式及 APA / Chicago / MLA；"
                "也支持 EPUB 与 RTF。",
     "manifest": {"check": "pandoc --version", "probe": "pandoc"}},
    {"slug": "nextflow", "name": "Nextflow + nf-core", "version": "v26.04 / v4.1",
     "category": "命令行工具", "discipline": "通用",
     "summary": "流程引擎与 nf-core 流水线，大型任务可提交到 SSH 集群。"
                "主机上没有 Docker，nf-core 流水线以 conda 配置运行，"
                "首次运行要构建环境、耗时且需下载。FastQC / fastp / MultiQC 已装好。",
     "manifest": {"check": "nextflow -version", "probe": "nextflow"}},
    {"slug": "snakemake", "name": "Snakemake", "version": "v9.x", "category": "命令行工具",
     "discipline": "通用",
     "summary": "Python 规则式流程引擎。每条规则声明输入输出，重跑时只重做输入有变化的步骤；"
                "规则可各带 conda 环境。论文分析流程常用它来共享。",
     "manifest": {"check": "snakemake --version", "probe": "snakemake"}},
    {"slug": "quarto", "name": "Quarto", "version": "v1.10", "category": "命令行工具",
     "discipline": "通用",
     "summary": "可复现出版，支持 R、Python、Julia，输出 PDF、Word 与 HTML。"
                "R Markdown 的继任者；同一份源文件也能做成幻灯片与网站。PDF 输出经内置的 TeX Live 编译。",
     "manifest": {"check": "quarto --version", "probe": "quarto"}},
    {"slug": "typst", "name": "Typst", "version": "v0.15", "category": "命令行工具",
     "discipline": "通用",
     "summary": "现代排版系统，LaTeX 的轻量替代。编译快，标记语法比 LaTeX 简单，"
                "适合报告、海报与简历。期刊模板仍远少于 LaTeX。",
     "manifest": {"check": "typst --version", "probe": "typst"}},
    {"slug": "ffmpeg-imagemagick", "name": "FFmpeg / ImageMagick",
     "version": "v6.1 / v6.9", "category": "命令行工具", "discipline": "通用",
     "summary": "音视频与图像的批量转码、裁切与拼接。FFmpeg 还能抽帧、抽音轨，"
                "ffprobe 读取媒体元数据；ImageMagick 负责批量缩放、格式转换与缩略图拼版。",
     "manifest": {"check": "ffmpeg -version", "probe": "ffmpeg",
                  "probe2": "imagemagick"}},
    {"slug": "tesseract", "name": "Tesseract", "version": "v5.3",
     "category": "命令行工具", "discipline": "通用",
     "summary": "OCR 文字识别，支持简繁中文与竖排、日韩及拉丁文等。"
                "语言包覆盖简繁中文及其竖排、日、韩、拉丁、古希腊、德、法、俄文，适合古籍与多语扫描件。"
                "OCRmyPDF 借它为扫描 PDF 加文字层。",
     "manifest": {"check": "tesseract --version", "probe": "tesseract"}},
    {"slug": "vosviewer", "name": "VOSviewer", "version": "v1.6.21",
     "category": "桌面应用", "discipline": "通用",
     "summary": "文献计量与共现网络可视化。桌面应用，读取 Web of Science、Scopus、Dimensions "
                "与 PubMed 的导出文件，绘制合作者、关键词共现与引用网络。未安装 CiteSpace。",
     "manifest": {"check": "VOSviewer --version", "probe": "vosviewer"}},
    {"slug": "gimp-inkscape", "name": "GIMP / Inkscape", "version": "v2.10 / v1.2",
     "category": "桌面应用", "discipline": "通用",
     "summary": "位图与矢量图编辑，支持 SVG 批量转换。两者都可桌面上打开，用于论文图后期修整；"
                "Inkscape 还能在命令行把 SVG 批量转成 PDF、PNG 或 EPS。",
     "manifest": {"check": "inkscape --version", "probe": "inkscape",
                  "probe2": "gimp"}},
    {"slug": "libreoffice", "name": "LibreOffice", "version": "v24.2",
     "category": "桌面应用", "discipline": "通用",
     "summary": "办公套件，可将 docx、pptx、xlsx 转为 PDF。"
                "Word 文档里写的宋体、黑体、楷体、仿宋等字体已映射到已装的中文字体，"
                "转出的 PDF 与原稿一致；也能打开并转换 .doc、.ppt 等老格式。",
     "manifest": {"check": "soffice --version", "probe": "libreoffice"}},
    {"slug": "chrome", "name": "Chrome + agent-browser", "version": "v151",
     "category": "桌面应用", "discipline": "通用",
     "summary": "智能体的浏览器，有界面或无界面，登录状态保留。"
                "默认在云桌面上以窗口运行，操作过程可以看到；登录过一次的网站，暂停与重启后仍保持登录。"
                "Plotly 与 mermaid 的静态出图也靠它渲染。",
     "manifest": {"check": "google-chrome --version", "probe": "chrome"}},
    {"slug": "cmdstan", "name": "CmdStan / CmdStanPy / PyStan / cmdstanr",
     "version": "v2.40.0 / v1.3.0 / v3.14.0 / v0.9.0", "category": "命令行工具",
     "discipline": "统计与机器学习",
     "summary": "Stan 贝叶斯建模，可从 Python 或 R 编译运行。"
                "Stan 是多个领域常用的贝叶斯建模工具。CmdStanPy 与 cmdstanr 共用同一份 CmdStan，"
                "brms 也可以用它。每个模型首次运行前要先编译。PyStan 是另一套接口，自带一份 Stan。",
     "manifest": {"check": "stanc --version", "probe": "cmdstan"}},
    {"slug": "flux-jl", "name": "Flux.jl / Lux.jl / Optim.jl",
     "version": "v0.16.12 / v1.31.4 / v1.13.3", "category": "命令行工具",
     "discipline": "统计与机器学习",
     "summary": "Julia 神经网络与数值优化。"
                "Flux 用普通的 Julia 代码定义神经网络。Lux 把参数显式分开，常用于神经微分方程等科学机器学习。"
                "Optim 提供 BFGS、L-BFGS、Nelder-Mead 等局部优化器；三者已在共享的 Julia 环境里预编译，"
                "与 DifferentialEquations 同在一处。",
     "manifest": {"check": "julia --version", "probe": "turing"}},
    {"slug": "julia-stats", "name": "GLM.jl / MixedModels.jl / HypothesisTests.jl / Distributions.jl",
     "version": "v1.9.5 / v5.9.1 / v0.12.2 / v0.25.131", "category": "命令行工具",
     "discipline": "统计与机器学习",
     "summary": "Julia 统计：广义线性模型、混合模型、假设检验、分布与绘图。"
                "MixedModels.jl 拟合线性与广义线性混合模型，在带交叉随机效应的大数据上速度快。"
                "GLM.jl、HypothesisTests.jl 与 Distributions.jl 覆盖回归、经典检验与概率分布。"
                "同一环境里装有 StatsPlots 与 Clustering.jl。",
     "manifest": {"check": "julia --version", "probe": "turing"}},
    {"slug": "turing", "name": "Turing.jl / MLJ.jl", "version": "v0.49.0 / v0.23.3",
     "category": "命令行工具", "discipline": "统计与机器学习",
     "summary": "Julia 概率编程与机器学习流水线。"
                "Turing.jl 把概率模型写成普通的 Julia 函数，用 NUTS 等方法采样。"
                "MLJ.jl 为多种模型的拟合、调参与评估提供统一接口。"
                "两者装在独立的 Julia 环境里，另带 DataFrames、CSV 与 StatsPlots。",
     "manifest": {"check": "julia --version", "probe": "turing"}},
    {"slug": "fastsurfer", "name": "FastSurfer", "version": "v2.5.4", "category": "命令行工具",
     "discipline": "医学与临床研究",
     "summary": "深度学习脑分区，输出与 FreeSurfer 兼容。"
                "把 T1 像分割为 95 类，涵盖 DKT 皮层分区与皮层下结构，另有小脑与下丘脑模块可选。"
                "这里只能做分割；曲面重建需要 FreeSurfer，而 FreeSurfer 要许可文件，未安装。"
                "分割在 4 GB 档可跑，但在 CPU 上比 GPU 慢得多。",
     "manifest": {"check": "run_fastsurfer.sh --version", "probe": "fastsurfer"}},
    {"slug": "orthanc", "name": "Orthanc", "version": "v1.12", "category": "命令行工具",
     "discipline": "医学与临床研究",
     "summary": "轻量 DICOM 服务器，支持 DICOMweb 与病理切片。"
                "在云主机上作为小型本地 PACS 运行：经 DICOM 协议接收检查，并通过 REST API 与网页界面提供访问。"
                "已装 DICOMweb、全切片病理与 GDCM 解码插件。适合测试 DICOM 流程、搭建小型影像库。",
     "manifest": {"check": "Orthanc --version", "probe": "orthanc"}},
    {"slug": "plastimatch", "name": "plastimatch / elastix", "version": "v1.9 / v5.1",
     "category": "命令行工具", "discipline": "医学与临床研究",
     "summary": "放疗图像配准、DVH 计算与格式转换。"
                "plastimatch 把 DICOM-RT 结构集与剂量转换为图像与掩膜，计算 DVH、比较剂量分布，并做 B 样条形变配准。"
                "elastix 以参数文件驱动刚体、仿射与 B 样条配准，在医学图像配准研究中广泛使用。",
     "manifest": {"check": "plastimatch --version", "probe": "plastimatch"}},
    {"slug": "eeglab", "name": "EEGLAB / FieldTrip / matRad (Octave)",
     "version": "v2026.0 / 20251218 / v3.2", "category": "命令行工具", "discipline": "医学与临床研究",
     "summary": "脑电、电生理与放疗计划工具箱，在 Octave 中运行。"
                "EEGLAB 带 ICLabel、clean_rawdata、firfilt、DIPFIT 与 EEG-BIDS 插件及示例数据。"
                "FieldTrip 覆盖脑电与脑磁的时频分析、源分析与基于簇的置换检验。"
                "matRad 用于光子、质子与碳离子放疗计划。三者都以脚本方式在 Octave 中运行，个别 MATLAB 专有函数可能缺失。",
     "manifest": {"check": "octave --version", "probe": "eeglab"}},
    {"slug": "smr", "name": "SMR / MAGMA / PharmCAT", "version": "v1.4.3 / v1.10 / v3.4",
     "category": "命令行工具", "discipline": "医学与临床研究",
     "summary": "汇总数据孟德尔随机化（eQTL）、基因集分析与药物基因组报告。"
                "SMR 及其 HEIDI 检验借助 BESD 格式的 eQTL 汇总数据，判断 GWAS 信号是否经由基因表达起作用。"
                "MAGMA 基于 GWAS 汇总统计做基因与基因集分析。PharmCAT 从 GRCh38 VCF 判定药物基因的双倍型，"
                "并生成附 CPIC 与 DPWG 用药建议的报告。SMR 所需的 eQTL 数据与 MAGMA 所需的基因注释文件未内置。",
     "manifest": {"check": "smr --version", "probe": "smr"}},
    {"slug": "synthea", "name": "Synthea", "version": "v4.0", "category": "命令行工具",
     "discipline": "医学与临床研究",
     "summary": "生成合成电子病历（FHIR、CSV），用于演示与测试。"
                "按疾病模块模拟每位病人的一生，含就诊、诊断、用药、操作与检验结果。默认输出 FHIR，可开启 CSV 导出。"
                "人口学特征默认按美国马萨诸塞州生成，不反映中国人群，也不涉及任何真实病人。",
     "manifest": {"check": "synthea --version", "probe": "synthea"}},
    {"slug": "afni", "name": "AFNI", "version": "v26.2", "category": "命令行工具",
     "discipline": "医学与临床研究",
     "summary": "AFNI 功能磁共振全套，含 afni_proc.py、SUMA 与官方图谱。"
                "afni_proc.py 生成完整的单被试 fMRI 处理脚本，从层间时间校正、头动校正到回归分析，"
                "并输出 HTML 质控报告。SUMA 在皮层表面上显示结果。官方图谱已包含，教程数据集未包含。",
     "manifest": {"check": "afni -ver", "probe": "afni"}},
    {"slug": "ants", "name": "ANTs / MRtrix3 / Workbench", "version": "v2.6.5 / v3.0.8 / v2.2",
     "category": "命令行工具", "discipline": "医学与临床研究",
     "summary": "ANTs 配准、MRtrix3 纤维追踪与 HCP Workbench 工具。"
                "ANTs 的 SyN 配准、N4 偏场校正以及脑提取与皮层厚度流程在神经影像中广泛使用，Python 中可用 ANTsPy。"
                "MRtrix3 覆盖弥散预处理、约束球面反卷积、纤维追踪与连接组构建，畸变与涡流校正调用 FSL 完成。"
                "Workbench 读取并处理 HCP 的 CIFTI 与皮层表面文件。",
     "manifest": {"check": "antsRegistration --version", "probe": "ants"}},
    {"slug": "spm-cat", "name": "SPM 25 + CAT 26", "version": "v25 · 26.0rc4",
     "category": "命令行工具", "discipline": "医学与临床研究",
     "summary": "SPM 25 与 CAT 26 独立版，用于 VBM，无需 MATLAB 许可。"
                "CAT 把 T1 像分割为灰质、白质与脑脊液，估算颅内总体积（TIV）与皮层厚度，并生成 VBM 所需的图像。"
                "SPM 25 也能以批处理脚本完成 fMRI 预处理与一阶统计。每次启动需十几秒载入 MATLAB Runtime。",
     "manifest": {"check": "spm12 -h", "probe": "spm"}},
    {"slug": "fsl", "name": "FSL", "version": "v6.0.7", "category": "命令行工具",
     "discipline": "医学与临床研究",
     "summary": "FSL 神经影像全套：去颅骨、配准、fMRI、弥散与 FSLeyes。"
                "含 FEAT、MELODIC、FDT（bedpostx 与 probtrackx）、FIRST、FAST、TBSS、randomise、XTRACT、"
                "用于 ASL 的 BASIL，以及 Harvard-Oxford 等标准图谱。只装了 CPU 版，eddy 与 bedpostx 运行较慢。"
                "FSL 对非商业用途免费。",
     "examples": [
         "用 FSL 的 BET 给我上传的 T1 像去颅骨，报告脑体积",
         "用 FSL 的 FLIRT 与 FNIRT 把我上传的 T1 配准到 MNI152 空间，并输出一张叠加图检查配准效果",
         "用 FSL 的 dtifit 对我上传的单被试 DTI 数据拟合张量，生成 FA 与 MD 图"],
     "manifest": {"check": "bet --version", "probe": "fsl"}},
    {"slug": "dcm2niix", "name": "dcm2niix / DCMTK / GDCM", "version": "v1.0.20260724 / v3.6 / v3.0",
     "category": "命令行工具", "discipline": "医学与临床研究",
     "summary": "DICOM 转 NIfTI，另含 DICOM 读写与网络工具。"
                "dcm2niix 为每个 NIfTI 同时写出 BIDS 格式的 JSON 附带文件。所装是近期版本，新机型的数据也能正确转换。"
                "DCMTK 另提供读文件头的 dcmdump 与 storescu、findscu 等 DICOM 网络工具，"
                "GDCM 用于在各种传输语法之间转换，含压缩格式。",
     "examples": [
         "用 dcm2niix / DCMTK / GDCM 把我上传的 DICOM 文件夹转成压缩 NIfTI，每个序列一个文件，并附 BIDS JSON",
         "用 dcm2niix / DCMTK / GDCM 列出我上传的 DICOM 文件夹里的各个序列，附协议名、层厚与体素大小",
         "用 dcm2niix / DCMTK / GDCM 去掉我上传的 DICOM 文件里的病人姓名与 ID，再用 dcmdump 确认这些标签已清空"],
     "manifest": {"check": "dcm2niix --version", "probe": "dcm2niix"}},
    {"slug": "qupath", "name": "QuPath", "version": "v0.6", "category": "桌面应用",
     "discipline": "医学与临床研究",
     "summary": "数字病理切片分析。"
                "打开 SVS、NDPI 等常见格式的全切片图像。可标注区域、检测与分类细胞，并统计阳性细胞用于免疫组化评分。"
                "Groovy 脚本可对整个项目批量执行同一分析。以桌面应用方式运行，未内置切片图像。",
     "manifest": {"check": "QuPath --version", "probe": "qupath"}},
    {"slug": "mricrogl", "name": "MRICroGL / DSI Studio", "version": "v1.2 / 2026.7",
     "category": "桌面应用", "discipline": "医学与临床研究",
     "summary": "脑影像三维渲染与纤维追踪可视化。"
                "MRICroGL 三维渲染脑体积与统计叠加图，可排出论文配图用的切片拼图，内置脚本面板。"
                "DSI Studio 用 DTI 与 GQI 重建弥散数据，进行纤维追踪与自动纤维束识别，也有命令行模式。所装 DSI Studio 为 CPU 版。",
     "manifest": {"check": "mricrogl --version", "probe": "mricrogl"}},
    {"slug": "weasis", "name": "Weasis", "version": "v4.7", "category": "桌面应用",
     "discipline": "医学与临床研究",
     "summary": "DICOM 阅片器。"
                "打开一个 DICOM 文件夹即可浏览序列、调节窗宽窗位、测量，并查看多平面重建。"
                "也可配置为查询同一主机上 Orthanc 等 DICOM 节点。适合在处理前后核对影像。",
     "manifest": {"check": "weasis --version", "probe": "weasis"}},
    {"slug": "edfbrowser", "name": "EDFbrowser / SigViewer", "version": "v2.06 / v0.6",
     "category": "桌面应用", "discipline": "医学与临床研究",
     "summary": "脑电、多导睡眠与心电信号查看。"
                "EDFbrowser 打开 EDF、EDF+ 与 BDF 记录，支持导联组合、滤波、标注与功率谱，"
                "并能把 PhysioNet MIT 等格式转换为 EDF+。SigViewer 读取 GDF、EDF 与 BDF，可编辑事件标记。"
                "Sleep-EDF 等大型睡眠库未内置。",
     "manifest": {"check": "edfbrowser --version", "probe": "edfbrowser", "probe2": "sigviewer"}},
    {"slug": "rcmdr", "name": "R Commander + EZR", "version": "v2.14 / v1.70",
     "category": "桌面应用", "discipline": "医学与临床研究",
     "summary": "菜单式 R 统计，含 EZR 医学统计插件。"
                "R Commander 用菜单完成常用统计，并显示每一步对应的 R 代码。EZR 出自日本自治医科大学，"
                "补充生存分析、ROC 曲线、样本量等医学统计菜单，在医学生中常用。两者都在云桌面的窗口中打开。",
     "manifest": {"check": "Rscript -e 'library(Rcmdr)'", "probe": "rcmdr"}},
    {"slug": "fiji", "name": "Fiji / ImageJ", "version": "v2.16",
     "category": "桌面应用", "discipline": "生命科学",
     "summary": "显微图像分析，支持无界面运行宏。"
                "标准 Fiji 发行版，带 Bio-Formats（读取各厂商显微镜格式）与 TrackMate 等插件。"
                "可在云桌面上打开，也可无窗口运行宏与脚本做批处理。Python 流程另可用已装的 scikit-image 与 Cellpose。",
     "manifest": {"check": "fiji --version", "probe": "fiji"}},
    {"slug": "igv", "name": "IGV", "version": "v2.19",
     "category": "桌面应用", "discipline": "生命科学",
     "summary": "基因组浏览器，支持无界面批量出图。"
                "在云桌面上打开，对照内置的 hg38 或 mm10 序列查看 BAM、VCF 与 bigWig 轨道。"
                "批处理脚本可无窗口把指定区域截图存为 PNG 或 SVG。另装有 igv-reports，可生成静态 HTML 变异报告。",
     "manifest": {"check": "igv --version", "probe": "igv"}},
    {"slug": "cytoscape", "name": "Cytoscape", "version": "v3.10",
     "category": "桌面应用", "discipline": "生命科学",
     "summary": "网络分析与可视化。"
                "在云桌面上打开，对蛋白互作、共表达等网络做布局与样式设置，网络可从表格、SIF 或 GraphML 文件导入。"
                "脚本分析可用已装的 igraph 与 NetworkX，R 的 STRINGdb 可在线获取互作网络。",
     "manifest": {"check": "cytoscape --version", "probe": "cytoscape"}},
    {"slug": "artemis", "name": "Artemis / ACT", "version": "v18.2",
     "category": "桌面应用", "discipline": "生命科学",
     "summary": "基因组注释浏览与比较基因组。"
                "Artemis 出自 Wellcome Sanger 研究所，显示 EMBL、GenBank 或 GFF 文件中的注释序列与六框翻译，并可叠加 BAM 与 VCF 轨道。"
                "ACT 借助 BLAST 比对文件并排对照两个或多个基因组，显示重排、插入与缺失。两者都在云桌面上打开。",
     "manifest": {"check": "artemis --version", "probe": "artemis"}},
    {"slug": "jalview", "name": "Jalview", "version": "v2.11",
     "category": "桌面应用", "discipline": "生命科学",
     "summary": "多序列比对查看与编辑。"
                "在云桌面上打开，可按保守性或残基性质给比对着色、手工编辑，并在旁边查看树图。"
                "可读取 FASTA、Clustal、Stockholm 等格式，即 MAFFT、MUSCLE 与 Clustal Omega 输出的格式。",
     "manifest": {"check": "jalview --version", "probe": "jalview"}},
    {"slug": "cellprofiler", "name": "CellProfiler", "version": "v4.2",
     "category": "桌面应用", "discipline": "生命科学",
     "summary": "高通量细胞图像分析流水线。"
                "搭建模块化流程，分割细胞并在成千上万张图像上测量强度、形态与纹理。"
                "流程在云桌面上设计，再无窗口批量运行。另装有 Cellpose，可在 Python 中用深度学习分割，在 CPU 上运行。",
     "manifest": {"check": "cellprofiler --version", "probe": "cellprofiler"}},
    {"slug": "samtools", "name": "samtools / bcftools", "version": "v1.19",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "SAM/BAM/CRAM 与 VCF/BCF 的读写、排序、索引与统计。"
                "也能统计深度、覆盖度与 flagstat 摘要；bcftools 负责变异检测、过滤、标准化与合并。"
                "另装有压缩与索引 VCF、BED 文件的 bgzip 与 tabix，以及并行处理 BAM 的 sambamba。",
     "examples": [
         "用 samtools / bcftools 统计我上传的每个 BAM 的比对率、正确配对率与平均深度，汇成一张表",
         "用 samtools / bcftools 从我上传的 BAM 中取出覆盖 BRCA1 的读段，报告其各外显子上的逐碱基深度",
         "用 samtools / bcftools 保留我上传的 VCF 中 QUAL 大于 30 的 PASS 变异，统计 SNP 与 Indel 数量"],
     "manifest": {"check": "samtools --version", "probe": "samtools", "probe2": "bcftools"}},
    {"slug": "salmon", "name": "salmon / kallisto", "version": "v1.10 / v0.50",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "免比对转录本定量，4 GB 内存即可运行，内置 GENCODE 索引。"
                "直接把 RNA-seq 读段定量到转录本，通常再经 tximport 接 DESeq2 或 edgeR。"
                "预建索引覆盖 hg38 的 GENCODE v50 与 mm10 的 M25，并附转录本到基因的对照表，可汇总到基因水平。",
     "examples": [
         "用 salmon / kallisto 对我上传的双端 RNA-seq FASTQ 做定量，用内置的 GENCODE v50 人类索引，并汇总成基因水平计数",
         "用 salmon / kallisto 把我上传的 6 个小鼠样本对 GENCODE M25 索引做定量，给出带基因名的 TPM 表",
         "用 salmon / kallisto 定量我上传的读段，再用 DESeq2 比较处理组与对照组"],
     "manifest": {"check": "salmon --version", "probe": "salmon", "probe2": "kallisto"}},
    {"slug": "fastp", "name": "fastp / FastQC / Trim Galore", "version": "v0.23 / v0.12 / v2.3",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "测序质控与接头修剪。"
                "fastp 一次完成接头去除与读段过滤，并生成 HTML 报告。FastQC 给出常见的单样本质量报告；"
                "Trim Galore 自动识别接头类型并修剪低质量末端。另装有 Trimmomatic、BBMap 与 Cutadapt。",
     "examples": [
         "用 fastp / FastQC / Trim Galore 去掉我上传的双端 FASTQ 中的接头与低质量碱基，报告保留了多少读段",
         "用 fastp / FastQC / Trim Galore 里的 FastQC 检查这个文件夹里的所有 FASTQ，列出逐碱基质量不合格的样本"],
     "manifest": {"check": "fastp --version", "probe": "fastp"}},
    {"slug": "gatk", "name": "GATK", "version": "v4.6",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "变异检测：HaplotypeCaller、Mutect2 与 BQSR。"
                "Broad 研究所的工具集，胚系与体细胞短变异检测分析流程的基础。"
                "hg38 与 mm10 附带 GATK 所需的 FASTA 索引与序列字典。BQSR 与 VQSR 用的 dbSNP、Mills indel，以及 Mutect2 用的 gnomAD 等资源未内置。",
     "examples": [
         "用 GATK 的 HaplotypeCaller 对我上传的 hg38 BAM 做胚系变异检测，只看 BRCA1 区域",
         "用 GATK 按 GATK 推荐阈值对我上传的 VCF 做 SNP 与 Indel 硬过滤，统计通过的数量"],
     "manifest": {"check": "gatk --version", "probe": "gatk"}},
    {"slug": "kraken2", "name": "Kraken2 + Bracken", "version": "v2.1 / v3",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "宏基因组物种分类与丰度估计，内置标准库与病毒库。"
                "Kraken2 按 k-mer 精确匹配给读段分类，Bracken 再据其结果重估物种丰度。standard-8 库上限 8 GB：Pro 及以上方案可整库载入，"
                "4 GB 方案用内存映射从磁盘读取，速度较慢。病毒库各方案都能用，另装有 Krona 绘制交互式分类图。",
     "examples": [
         "用 Kraken2 + Bracken 对我上传的肠道宏基因组读段用 standard-8 库分类，再用 Bracken 估计物种水平丰度",
         "用 Kraken2 + Bracken 的病毒库检查我上传的 RNA-seq 读段里有没有病毒序列，列出检出的病毒"],
     "manifest": {"check": "kraken2 --version", "probe": "kraken2", "probe2": "bracken"}},
    {"slug": "qiime2", "name": "QIIME 2 amplicon", "version": "v2025.7",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "扩增子微生物组分析，内置 SILVA 与 Greengenes2 分类器。"
                "16S 等扩增子读段从导入、DADA2 或 Deblur 降噪，到物种注释、建树与 α、β 多样性都可完成，并记录每一步的来源信息。"
                "内置的 SILVA 与 Greengenes2 分类器无需重新训练即可使用。未内置 UNITE 等 ITS 分类器。",
     "examples": [
         "用 QIIME 2 amplicon 对我上传的双端 16S 读段做 DADA2 降噪，用内置的 SILVA 分类器注释物种，画属水平柱状图",
         "用 QIIME 2 amplicon 按我上传的特征表与样本信息，比较各组的 α 与 β 多样性并做显著性检验"],
     "manifest": {"check": "qiime --version", "probe": "qiime2"}},
    {"slug": "bakta", "name": "bakta + AMRFinderPlus", "version": "v1.11",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "细菌基因组注释与耐药基因检索，数据库已内置。"
                "注释细菌基因组与质粒，条目带数据库交叉引用，输出 GFF3、GenBank、EMBL 与蛋白序列等文件，可用于提交或下游分析。"
                "内置的是轻量版数据库，未带完整版。AMRFinderPlus 检索获得性耐药基因与已知点突变；另装有 fastANI，可按平均核苷酸一致性核对物种。",
     "examples": [
         "用 bakta + AMRFinderPlus 注释我上传的细菌组装序列，列出 AMRFinderPlus 检出的耐药基因",
         "用 bakta + AMRFinderPlus 注释我上传的 5 个肺炎克雷伯菌基因组，列表比较每个基因组的编码基因、rRNA 与 tRNA 数量"],
     "manifest": {"check": "bakta --version", "probe": "bakta", "probe2": "amrfinder"}},
    {"slug": "blast", "name": "BLAST+ / DIAMOND / MMseqs2", "version": "v2.12 / v2.1 / v15",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "序列相似性搜索，内置 Swiss-Prot 与 16S 库。"
                "BLAST+ 是灵敏搜索的参照标准；DIAMOND 处理大批蛋白查询快得多，MMseqs2 还能做序列聚类。"
                "预建库包括供 BLAST 与 DIAMOND 用的 Swiss-Prot，以及供 BLAST 用的 NCBI 16S rRNA。未内置 nr 与 nt。",
     "examples": [
         "用 BLAST+ / DIAMOND / MMseqs2 把我上传的蛋白序列与 Swiss-Prot 比对，给出每条序列的最佳匹配、一致性与 E 值",
         "用 BLAST+ / DIAMOND / MMseqs2 把我上传的 16S Sanger 测序结果与 NCBI 16S rRNA 库比对，报告最接近的物种"],
     "manifest": {"check": "blastn -version", "probe": "blast"}},
    {"slug": "iqtree", "name": "IQ-TREE / RAxML-NG / FastTree / MrBayes",
     "version": "v2.2 / v2 / v2.1 / v3.2",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "最大似然与贝叶斯建树。"
                "IQ-TREE 用 ModelFinder 选择替代模型，用超快自展评估分支支持度。RAxML-NG 是另一常用的最大似然工具，"
                "FastTree 能快速处理超大比对的树，MrBayes 做贝叶斯推断。另装有 BEAST 2、PhyML 与树查看器 FigTree，R 的 ggtree 可画论文用的树图。",
     "examples": [
         "用 IQ-TREE / RAxML-NG / FastTree / MrBayes 先以 MAFFT 比对我上传的蛋白序列，再选模型建最大似然树，做 1000 次超快自展",
         "用 IQ-TREE / RAxML-NG / FastTree / MrBayes 对我上传的核心 SNP 比对建最大似然树，画出带自展支持值的树图"],
     "manifest": {"check": "iqtree2 --version", "probe": "iqtree"}},
    {"slug": "macs3", "name": "MACS3 / HOMER / MEME Suite", "version": "v3.0 / v5 / v5.5",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "ChIP-seq、ATAC-seq 峰检出与 motif 发现。MACS 仅限学术使用。"
                "MACS3 是 ChIP-seq 与 ATAC-seq 的标准峰检出工具，支持窄峰与宽峰模式。"
                "HOMER 寻找已知与从头 motif，并把峰注释到邻近基因；未装 HOMER 的基因组包，可改用内置的 hg38 或 mm10 FASTA。"
                "MEME Suite 另提供 STREME、FIMO 与 Tomtom，用于 motif 发现、扫描与比对。",
     "examples": [
         "用 MACS3 / HOMER / MEME Suite 对我上传的 ChIP-seq BAM 以 input 为对照检出峰，报告峰数与 FRiP 值",
         "用 MACS3 / HOMER / MEME Suite 里的 HOMER 在我上传的峰 BED 文件中找富集 motif，基因组用内置的 hg38"],
     "manifest": {"check": "macs3 --version", "probe": "macs3"}},
    {"slug": "bedtools", "name": "bedtools / bedops", "version": "v2.31",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "基因组区间的交集、并集与差集运算。"
                "在基因组学中广泛用于 BED、GFF、VCF 与 BAM 文件的重叠、覆盖度、最近基因与窗口查询。"
                "bedops 对已排序文件做同类运算，内存占用低。区间对应的序列可从内置的 hg38 与 mm10 基因组中提取。",
     "manifest": {"check": "bedtools --version", "probe": "bedtools", "probe2": "bedops"}},
    {"slug": "seqkit", "name": "seqkit / seqtk / csvtk", "version": "v2.x",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "FASTA/FASTQ 与表格的快速处理。"
                "seqkit 对 FASTA 与 FASTQ（含 gzip 压缩文件）做统计、过滤、抽样、去重与格式转换，支持多线程。"
                "seqtk 是抽样与修剪读段的轻量工具。csvtk 在命令行处理 CSV 与 TSV 表格，支持连接、汇总与快速作图。",
     "manifest": {"check": "seqkit version", "probe": "seqkit", "probe2": "seqtk"}},
    {"slug": "bwa", "name": "BWA / bwa-mem2", "version": "v0.7.17 / v2.3",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "短读段基因组比对，索引已内置。hg38 与 mm10 比对需 Pro 及以上方案。"
                "BWA-MEM 是全基因组、外显子组等短读段 DNA 数据的常用比对工具。"
                "bwa-mem2 输出相同、速度约快一倍，但不含其人类索引，自建约需 28 GB 内存。细菌等小基因组在任何方案上都能建索引。",
     "manifest": {"check": "bwa", "probe": "bwa", "probe2": "bwa-mem2"}},
    {"slug": "bowtie2", "name": "Bowtie2 / HISAT2", "version": "v2.5 / v2.2",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "DNA 与剪接感知 RNA 短读段比对，内置 hg38 与 mm10 索引。"
                "Bowtie2 适合 ChIP-seq、ATAC-seq 等短读段 DNA 数据；HISAT2 做跨剪接位点的 RNA-seq 比对，内存远少于 STAR。"
                "内置的 HISAT2 索引不含 SNP 与剪接位点信息。比到 hg38 或 mm10 需 Pro 及以上方案。",
     "manifest": {"check": "bowtie2 --version", "probe": "bowtie2", "probe2": "hisat2"}},
    {"slug": "star", "name": "STAR", "version": "v2.7.11",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "RNA-seq 剪接感知比对，人鼠比对需 32 GB 内存。"
                "nf-core/rnaseq 等 RNA-seq 流程中的常用比对工具，两轮比对模式可发现新的剪接位点。不含任何索引；"
                "人与小鼠数据可改用带内置索引的 HISAT2，或用 salmon 定量，内存够用。酵母等小基因组在任何方案上都能建索引并比对。",
     "manifest": {"check": "STAR --version", "probe": "star"}},
    {"slug": "minimap2", "name": "minimap2", "version": "v2.26",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "长读段与组装序列比对。"
                "纳米孔与 PacBio 读段的常用比对工具，也用于组装序列比对与长读段 RNA 的剪接比对。"
                "没有预建索引，直接读内置的 hg38 与 mm10 序列现建。比对到 hg38 全基因组需 Pro 及以上方案。",
     "manifest": {"check": "minimap2 --version", "probe": "minimap2"}},
    {"slug": "featurecounts", "name": "featureCounts / StringTie", "version": "v2.0 / v2.2",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "读段计数与转录本组装。"
                "featureCounts 来自 Subread 软件包，按基因统计比对读段，生成差异表达用的计数矩阵。"
                "StringTie 从剪接比对结果（如 HISAT2 的输出）组装转录本并估计丰度。两者都可直接读内置的 hg38 与 mm10 GENCODE 注释。",
     "manifest": {"check": "featureCounts -v", "probe": "featurecounts", "probe2": "stringtie"}},
    {"slug": "multiqc", "name": "MultiQC", "version": "v1.3x",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "多样本质控汇总报告。"
                "扫描分析目录，把 FastQC、fastp、STAR、salmon、Picard、samtools 等上百种工具的输出合并成一份交互式 HTML 报告。"
                "适合在下游分析前找出异常样本。",
     "manifest": {"check": "multiqc --version", "probe": "multiqc"}},
    {"slug": "picard", "name": "Picard", "version": "v3.1",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "BAM 去重、指标统计与格式整理。"
                "常用于标记 PCR 重复、添加 read group，以及在变异检测前统计比对、插入片段与捕获效率指标。"
                "同样的工具也可经 GATK 调用。",
     "manifest": {"check": "picard --version", "probe": "picard"}},
    {"slug": "vep", "name": "Ensembl VEP", "version": "v116",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "变异功能注释，约 15 GB 缓存在首次运行时下载。"
                "预测每个变异对基因、转录本与蛋白的影响，并可从缓存中加注 SIFT、PolyPhen 与等位基因频率。"
                "缓存从 EBI 下载到持久盘，北京区常常很慢。只需临床意义时，可改用内置的 ClinVar 数据注释。",
     "manifest": {"check": "vep --help", "probe": "vep"}},
    {"slug": "snpeff", "name": "SnpEff", "version": "v5.1",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "变异功能注释，基因组库在首次使用时下载。"
                "快速注释变异对基因与蛋白的影响，预建基因组库有数千个，涵盖大量细菌与植物。"
                "列表里没有的基因组，可以用 FASTA 与 GTF 自建库。",
     "manifest": {"check": "snpEff -version", "probe": "snpeff"}},
    {"slug": "plink", "name": "PLINK 1.9 / 2.0", "version": "v2.0",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "GWAS 与群体遗传数据处理。"
                "基因型质控、LD 修剪、PCA、关联检验以及 VCF、BED、PGEN 格式互转的常用工具。"
                "两个版本都装了，因为许多已发表的流程仍调用 PLINK 1.9。内置的 1000 Genomes 五大人群 LD 参考即为 PLINK 格式。",
     "manifest": {"check": "plink2 --version", "probe": "plink"}},
    {"slug": "regnie", "name": "regenie / GCTA / KING / ADMIXTURE",
     "version": "v4 / v1.94 / v2.3 / v1.3",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "GWAS、遗传力与亲缘分析。GCTA 与 KING 限学术使用。"
                "regenie 用全基因组回归做大样本 GWAS，支持数量性状与二分类性状。"
                "GCTA 估计 SNP 遗传力，并可基于汇总统计做条件分析；KING 推断亲缘关系；ADMIXTURE 估计祖先成分比例。",
     "manifest": {"check": "regenie --version", "probe": "regnie"}},
    {"slug": "shapeit5", "name": "SHAPEIT5 / Beagle", "version": "v5.1 / v5.5",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "单倍型分型与基因型填补。"
                "SHAPEIT5 用于大样本队列分型，含罕见变异；Beagle 可一步完成分相与填补。"
                "未内置参考面板与遗传图谱，填补前需先下载或上传参考面板，如 1000 Genomes。",
     "manifest": {"check": "shapeit5 --help", "probe": "shapeit5", "probe2": "beagle"}},
    {"slug": "prsice", "name": "PRSice-2", "version": "v2.3.5",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "多基因风险评分。"
                "以 GWAS 汇总统计与 PLINK 格式的目标基因型为输入，用 clumping 加阈值法计算多基因评分，并挑出拟合最好的 P 值阈值。"
                "附带的 R 脚本画出柱状图与阈值图。内置的 1000 Genomes LD 参考可作为 clumping 的 LD 面板。",
     "manifest": {"check": "PRSice_linux --version", "probe": "prsice"}},
    {"slug": "spades", "name": "SPAdes / MEGAHIT / Flye / Unicycler / QUAST",
     "version": "v4.3 / v1.2.9 / v2.9.6 / v0.5 / v5.3",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "基因组与宏基因组组装（短读、长读、混合）及质量评估。"
                "SPAdes 是细菌短读段组装的常用选择，MEGAHIT 以较少内存组装宏基因组，Flye 处理长读段，"
                "Unicycler 用混合数据组装完整细菌基因组。QUAST 与 MetaQUAST 评估组装质量，"
                "另装有 Canu、ABySS、Velvet 与组装图查看器 Bandage。4 GB 方案可组装细菌、病毒与酵母基因组。",
     "manifest": {"check": "spades.py --version", "probe": "spades"}},
    {"slug": "medaka", "name": "medaka / NanoPlot / Racon", "version": "v2.0",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "纳米孔读段的一致性纠错与质控。"
                "medaka 对 Flye 等工具的组装结果做纠错，也可检测变异；这里在 CPU 上运行，比 GPU 慢。"
                "NanoPlot 画出读段长度与质量分布。未安装碱基识别软件，需从已完成碱基识别的 FASTQ 开始。",
     "manifest": {"check": "medaka --version", "probe": "medaka"}},
    {"slug": "busco", "name": "BUSCO", "version": "v6",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "组装与注释完整性评估，内置 odb12 谱系，可离线运行。"
                "统计保守单拷贝基因中完整、重复、片段化与缺失的比例，适用于基因组、转录组或蛋白集。"
                "内置 11 个谱系：bacteria、archaea、eukaryota、fungi、viridiplantae、embryophyta、metazoa、"
                "arthropoda、vertebrata、mammalia 与 saccharomycetes。其他谱系需另行下载。",
     "manifest": {"check": "busco --version", "probe": "busco"}},
    {"slug": "checkm2", "name": "CheckM2 / MetaBAT2 / SemiBin2", "version": "v1.1 / v2.17 / v2.5",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "宏基因组分箱与 MAG 质量评估，数据库已内置。"
                "常见流程是先组装，再比对核算 contig 深度，用 MetaBAT2 或 SemiBin2 分箱，"
                "最后用 CheckM2 评估每个 MAG 的完整度与污染度。CheckM2 基于机器学习，参考基因组少的谱系也能评估。SemiBin2 在 CPU 上运行。",
     "manifest": {"check": "checkm2 --version", "probe": "checkm2"}},
    {"slug": "prokka", "name": "Prokka", "version": "v1.14",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "细菌基因组快速注释。"
                "细菌、古菌与病毒注释的老牌标准，许多已发表流程都在用。其 GFF 输出可直接交给 Panaroo 等泛基因组工具，Panaroo 已安装。"
                "需要基于数据库的新式注释时，可用同装的 bakta。",
     "manifest": {"check": "prokka --version", "probe": "prokka"}},
    {"slug": "snippy", "name": "snippy", "version": "v4.6",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "细菌参考比对变异检测与核心 SNP 建树。"
                "常用于暴发与传播研究。把每个分离株的读段比对到参考序列，检出 SNP 与小 indel；再把各株合并成核心 SNP 比对，"
                "可交给 IQ-TREE 或 FastTree 建树。已装 snp-sites，未装用于去除重组的 Gubbins。",
     "manifest": {"check": "snippy --version", "probe": "snippy"}},
    {"slug": "hmmer", "name": "HMMER / Infernal", "version": "v3.4 / v1.1",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "基于 HMM 的蛋白结构域与 RNA 家族搜索，内置 Pfam。"
                "HMMER 用 profile HMM 搜索蛋白序列，完整的 Pfam-A 库已预建，可直接做结构域注释。"
                "Infernal 用协方差模型搜索 RNA 家族；未内置 Rfam，需先下载。pyhmmer 可在 Python 中调用 HMMER。",
     "manifest": {"check": "hmmsearch -h", "probe": "hmmer"}},
    {"slug": "mafft", "name": "MAFFT / MUSCLE / Clustal Omega", "version": "v7.5 / v5.1 / v1.2",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "多序列比对。"
                "MAFFT 是常用的默认选择：序列上千条时用快速模式，条数少时用更慢但更准的迭代模式。"
                "MUSCLE 与 Clustal Omega 可作替代。trimAl 在建树前剔除比对不佳的列，另装有 Jalview 用于查看。",
     "manifest": {"check": "mafft --version", "probe": "mafft"}},
    {"slug": "deeptools", "name": "deepTools + UCSC 工具", "version": "v3.5",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "覆盖度轨道、bigWig 文件与坐标转换。"
                "deepTools 把 BAM 转成标准化的 bigWig 轨道，并画出 TSS 或峰附近的热图与曲线图。"
                "UCSC 工具在 bedGraph、bigWig 与 bigBed 之间转换，在基因组版本之间转换坐标，并可运行 BLAT。"
                "未内置 liftOver 所需的 chain 文件；UCSC 工具仅限非商业使用。",
     "manifest": {"check": "bamCoverage --version", "probe": "deeptools"}},
    {"slug": "bismark", "name": "Bismark", "version": "v0.24",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "甲基化测序比对与甲基化位点提取。"
                "用 Bowtie2 或 HISAT2 比对亚硫酸氢盐测序读段，去除重复，提取 CpG、CHG 与 CHH 甲基化位点，并生成 HTML 汇总报告。"
                "未内置亚硫酸氢盐转换后的基因索引，需先自建，hg38 耗时较长。下游可用 R 的 methylKit、bsseq 与 DSS 检验差异甲基化。",
     "manifest": {"check": "bismark --version", "probe": "bismark"}},
    {"slug": "crispresso2", "name": "CRISPResso2", "version": "v2.3",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "基于扩增子测序定量 CRISPR 编辑结果，限学术使用。"
                "把扩增子读段比对到预期序列，报告 indel、HDR 与碱基编辑结果，并为每个样本出图。"
                "CRISPRessoBatch 与 CRISPRessoPooled 可一次处理多个样本或扩增子，CRISPRessoCompare 比较两种条件。",
     "manifest": {"check": "CRISPResso --version", "probe": "crispresso2"}},
    {"slug": "foldseek", "name": "Foldseek / US-align / TM-align", "version": "v10",
     "category": "命令行工具", "discipline": "生命科学",
     "summary": "蛋白结构快速搜索与结构比对。"
                "Foldseek 把三维结构编码成序列字母表，几秒内搜完大型结构库。US-align 与 TM-align 计算两个蛋白之间的 TM-score，"
                "US-align 还能处理复合物与 RNA。未内置结构数据库，搜索对象是上传的结构，或先下载的 PDB、AlphaFold DB 子集等数据库。",
     "manifest": {"check": "foldseek version", "probe": "foldseek"}},
    {"slug": "sratoolkit", "name": "SRA Toolkit / Entrez Direct / NCBI datasets",
     "version": "v3.x", "category": "命令行工具", "discipline": "生命科学",
     "summary": "从 NCBI 获取数据：SRA 读段、E-utilities 检索与基因组下载。"
                "prefetch 与 fasterq-dump 按 SRA 编号获取原始读段，Entrez Direct 在命令行检索 PubMed、GEO 等 Entrez 数据库，"
                "datasets 按编号或物种下载基因组与注释。Python 侧另装有 pysradb、gget 与 genomepy，可完成同类工作。北京区下载大文件常常很慢。",
     "manifest": {"check": "prefetch --version", "probe": "sratoolkit"}},
    {"slug": "netlogo", "name": "NetLogo", "version": "v7.0", "category": "桌面应用",
     "discipline": "社会科学与经济",
     "summary": "主体建模桌面环境，支持无界面批量运行。"
                "教学与研究中常用的主体建模环境，带完整的样例模型库。模型可在云桌面上打开，"
                "BehaviorSpace 实验可无界面批量运行做参数扫描。也可从 Python 经 pynetlogo、从 R 经 nlrx 驱动。",
     "manifest": {"check": "netlogo --version", "probe": "netlogo"}},
    {"slug": "gephi", "name": "Gephi", "version": "v0.11", "category": "桌面应用",
     "discipline": "社会科学与经济",
     "summary": "网络可视化与分析的桌面软件。"
                "桌面应用，在云桌面上打开。用 ForceAtlas2 等算法布局大型网络，计算模块度与中心性，"
                "导出论文用图。Python 或 R 里构建的网络可导出为 GEXF 或 GraphML 再在其中打开。",
     "manifest": {"check": "gephi --version", "probe": "gephi"}},
    {"slug": "praat", "name": "Praat / MFA / eSpeak NG", "version": "v6.4 / v3.4 / v1.51",
     "category": "命令行工具", "discipline": "人文学科",
     "summary": "语音声学分析、强制对齐与语音合成。"
                "Praat 是声学语言学的常用工具：语谱图、音高、共振峰、强度与嗓音质量，可写脚本批量运行，"
                "也可在云桌面上操作。MFA 用内置的普通话与英语模型，把录音与转写稿在词和音素层面对齐。"
                "eSpeak NG 可合成多种语言的语音，也是 phonemizer 转国际音标的后端。",
     "examples": [
         "用 Praat / MFA / eSpeak NG 测量我上传的 wav 与 TextGrid 里每个标注元音的平均基频和前两个共振峰，导出 csv",
         "用 Praat / MFA / eSpeak NG 把我上传的普通话录音与转写稿对齐，输出音素层的 TextGrid",
         "用 Praat / MFA / eSpeak NG 画出我上传的录音里普通话四个声调的音高曲线"],
     "manifest": {"check": "praat --version", "probe": "praat"}},
    {"slug": "avogadro", "name": "Avogadro / Jmol / XCrySDen", "version": "v1.99",
     "category": "桌面应用", "discipline": "化学与材料",
     "summary": "分子建模与晶体结构查看。"
                "Avogadro 搭建与编辑分子，用力场优化几何，并生成量化程序的输入文件。"
                "Jmol 查看 CIF、PDB 中的分子与晶体，XCrySDen 显示晶体结构、布里渊区路径与 Quantum ESPRESSO 文件。"
                "同装有 Gabedit、GDIS 与 XDrawChem。",
     "manifest": {"check": "avogadro --version", "probe": "avogadro"}},
    {"slug": "openfoam", "name": "OpenFOAM", "version": "ESI v2512 · Foundation 14",
     "category": "命令行工具", "discipline": "工程",
     "summary": "计算流体力学，ESI 与基金会两个发行版并存，支持 MPI。"
                "科研与工业中广泛使用的开源 CFD 工具箱。两个发行版的官方教程算例都在，后处理用 ParaView。"
                "百万网格以内的算例 4 GB 方案可跑，三维 CFD 需 Pro 及以上方案。",
     "examples": [
         "用 OpenFOAM 跑顶盖驱动方腔流教程算例，用 ParaView 出速度场云图",
         "用 OpenFOAM 对二维 NACA 0012 翼型做 5° 攻角的稳态绕流，计算升力与阻力系数",
         "用 OpenFOAM 把我上传的算例改成 4 进程并行，比较串行与并行的耗时"],
     "manifest": {"check": "foamVersion", "probe": "openfoam"}},
    {"slug": "freecad", "name": "FreeCAD", "version": "v1.1", "category": "桌面应用",
     "discipline": "工程",
     "summary": "参数化三维 CAD，含有限元与工程图。"
                "FreeCAD 由带约束的草图生成零件，保留完整的特征历史便于修改，并内置装配功能。"
                "FEM 工作台以 CalculiX 求解，TechDraw 由模型生成二维工程图。"
                "可从远程桌面的应用菜单打开，脚本也可无窗口建模与导出。",
     "manifest": {"check": "freecad --version", "probe": "freecad"}},
    {"slug": "paraview", "name": "ParaView", "version": "v6.1", "category": "桌面应用",
     "discipline": "工程",
     "summary": "科学数据后处理与可视化，支持离屏出图。"
                "ParaView 出自 Kitware 与美国国家实验室，是 CFD 与有限元后处理的常用工具。"
                "它读取 OpenFOAM 算例、VTK、Exodus 等多种格式。应用可在远程桌面中打开，"
                "Python 脚本也可无窗口渲染图片与动画。",
     "manifest": {"check": "paraview --version", "probe": "paraview"}},
    {"slug": "orange", "name": "Orange", "version": "v3.40.0", "category": "桌面应用",
     "discipline": "统计与机器学习",
     "summary": "拖拽式工作流的可视化数据挖掘。"
                "Orange 在画布上连接部件来搭建分析：读取数据、预处理、分类、回归、聚类与交互式图表，"
                "调整设置后结果随之更新。常用于数据挖掘课程。可从云桌面打开，"
                "同样的模型也可在它的独立环境里用 Python 脚本调用。",
     "manifest": {"modules": ["Orange"]}},
    {"slug": "pspp", "name": "PSPP", "version": "v2.0", "category": "桌面应用",
     "discipline": "统计与机器学习",
     "summary": "类 SPSS 的菜单统计软件，读写 .sav 文件。"
                "PSPP 是 SPSS 的免费替代品。可运行 .sps 语法文件，也可通过桌面菜单操作："
                "描述统计、t 检验、方差分析、回归、因子分析与非参数检验。也可在命令行运行。",
     "manifest": {"check": "pspp --version", "probe": "pspp"}},
    {"slug": "intel-fortran", "name": "Intel oneAPI / fpm",
     "version": "v2026.1 / v0.13.0", "category": "命令行工具", "discipline": "通用",
     "summary": "Intel ifx Fortran 编译器与 MKL，另有 fpm。"
                "用于编译面向 Intel 编译器的 Fortran 代码，并链接 MKL 做线性代数与 FFT；"
                "产物运行时需要 oneAPI 运行库，静态链接则不需要。fpm 构建 Fortran 项目，"
                "fortls 是 Fortran 语言服务器。",
     "manifest": {"check": "ifx --version", "probe": "intel-fortran",
                  "probe2": "fpm"}},
    {"slug": "shell", "name": "Shell", "version": "", "category": "命令行工具",
     "discipline": "通用", "summary": "受控 shell：命令白名单 + 不经 shell 拼接。",
     # 这是平台内置执行器，不依赖外部安装，恒可用。
     # 原来没有 available 字段，卡片既不显示"已就绪"也不显示"未安装"。
     "manifest": {"allow": ["ls", "cat", "grep", "wc", "find", "pwd", "echo"],
                  "available": True, "detail": "内置执行器"}},
    {"slug": "browser", "name": "浏览器自动化", "version": "Playwright",
     "category": "命令行工具", "discipline": "通用",
     "summary": "真实浏览器访问公开接口（PubMed / Crossref），全程留痕。",
     # Playwright 驱动的是系统里的 Chrome，所以可用性跟着 chrome 走。
     # 原来只有 hosts 没有 probe，available 一直是 None，前端既不标"已就绪"
     # 也不标"未安装"——又是一张没有状态的卡片。
     "manifest": {"hosts": ["eutils.ncbi.nlm.nih.gov", "api.crossref.org"],
                  "probe": "chrome"}},
    {"slug": "docker", "name": "Docker 沙箱", "version": "SandboxDriver",
     "category": "运行时", "discipline": "通用",
     "summary": "任务在容器内执行（--network=none、只读 rootfs），只对内使用。",
     "manifest": {"env": "KUNAI_SANDBOX=docker", "probe": "docker"}},
]

DATABASES = [
    {"slug": "sklearn-datasets", "name": "scikit-learn 数据集", "version": "内置",
     "discipline": "统计与机器学习", "summary": "加州房价、20 Newsgroups、鸢尾花等，离线加载。",
     "manifest": {"loader": "sklearn.datasets"}},
    {"slug": "seaborn-data", "name": "seaborn 样例数据", "version": "内置",
     "discipline": "统计与机器学习", "summary": "企鹅、小费、泰坦尼克等演示数据。",
     "manifest": {"loader": "seaborn.load_dataset"}},
    {"slug": "pmid-cache", "name": "PubMed 检索缓存", "version": "本地",
     "discipline": "医学与临床研究", "summary": "本项目已抓取的文献条目，可离线复用与去重。",
     "manifest": {"dir": "var/agent/workspaces"}},
    {"slug": "kunai-external", "name": "kunai 外部数据目录", "version": "",
     "discipline": "生命科学", "summary": "仓库根 data/ 下的本地数据集（存在才启用）。",
     "manifest": {"dir": "data"}},
    {"slug": "tcmsp", "name": "中药系统药理学库 TCMSP", "version": "本地导入",
     "discipline": "医学与临床研究", "summary": "中药-成分-靶点关系，用于网络药理学。",
     "manifest": {"loader": "app.tcmsp_import"}},
    {"slug": "openml", "name": "OpenML 数据集", "version": "在线",
     "discipline": "统计与机器学习", "summary": "公开基准数据集（需出网授权）。",
     # 远程服务，不在本机。启动时不去联网探测（会拖慢启动，而且受网络波动影响），
     # 直接标成"需联网"而不是给出一个假的本地可用性。
     "manifest": {"hosts": ["api.openml.org"], "available": True,
                  "detail": "远程服务，需出网授权"}},
    # ------------------------------------------------------------------
    # 云主机 /opt/refdata 下的参考数据库。
    #
    # 这些条目的探测走 manifest.refdata：给出该库的根目录，seed 时检查目录
    # 是否存在（且非空）。为什么不留空 manifest：前端只对 available === false
    # 标"未安装"，留空会显示成一张没有状态的卡片，用户点「使用」才发现本机
    # 根本没这个库——和之前的 plink 假阳性是同一类问题，只是换了个方向。
    # ------------------------------------------------------------------
    {"slug": "chgis", "name": "CHGIS 中国历史地理信息系统", "version": "V6",
     "discipline": "人文学科", "summary": "哈佛 CHGIS V6：历代政区与年号表。"
        "府级政区为公元前 222 年至 1911 年的时序数据，每条带起止年份。"
        "1820 年与 1911 年两个断面另有省、县与镇，1820 年还有河流与湖泊。附数据字典与历代年号表。坐标为 WGS84。",
     "examples": [
         "用 CHGIS 中国历史地理信息系统 画出公元 1080 年存在的府州并统计数量",
         "用 CHGIS 中国历史地理信息系统 画 1820 年的府级政区图，以点标出县治，叠加河流与湖泊",
         "用 CHGIS 中国历史地理信息系统 的年号表把我上传的 csv 里的年号纪年换算成公元年"],
     "manifest": {"refdata": "chgis"}},
    {"slug": "cbdb", "name": "CBDB 中国历代人物传记资料库", "version": "2026-10-03",
     "discipline": "人文学科", "summary": "中国历代人物传记资料库 SQLite 版：人物、亲属、官职与籍贯。"
        "收录 60 万以上人物，以唐至清为主。记录亲属、社会关系、历任官职、科举出身与籍贯。"
        "地点带坐标，可以把人物落到同样内置的 CHGIS 历史政区上。",
     "examples": [
         "在 CBDB 中国历代人物传记资料库里查苏轼的亲属和历任官职，按时间整理成表",
         "统计 CBDB 中国历代人物传记资料库 中北宋进士的籍贯分布，画在 CHGIS 的宋代政区图上",
         "找出 CBDB 中国历代人物传记资料库 里与王安石有书信往来的人，画成关系网络图"],
     "manifest": {"refdata": "cbdb"}},
    {"slug": "symmap", "name": "SymMap 中医药库", "version": "v2.0",
     "discipline": "医学与临床研究", "summary": "SymMap 2.0：中药、症状、成分、靶点与疾病的关联。"
        "中药、中医与现代医学症状、成分、靶点、疾病各有 Excel 表，并各带一张键表。"
        "常用作网络药理学的起点，从中药到成分、靶点再到疾病。HERB 与 BATMAN-TCM 未收录。",
     "examples": [
         "用 SymMap 中医药库 列出黄芪的成分与靶点，对靶点做 GO 富集分析",
         "用 SymMap 中医药库 构建丹参参与三七的中药、成分、靶点网络，按度数设节点大小画图",
         "用 SymMap 中医药库 找出黄连与 2 型糖尿病的共同靶点，画韦恩图"],
     "manifest": {"refdata": "tcm"}},
    {"slug": "mr-ld-ref", "name": "孟德尔随机化 LD 参考", "version": "1000 Genomes · 五大人群",
     "discipline": "医学与临床研究", "summary": "1000 Genomes 五大人群 LD 参考，可离线 clumping。"
        "IEU OpenGWAS 项目提供的 EUR、AFR、AMR、EAS、SAS 五个人群 PLINK 参考面板。"
        "用它们对工具变量做 clumping 在本地经 PLINK 完成，不调用 OpenGWAS 服务器。"
        "GWAS 汇总统计不含在内：从 OpenGWAS 获取需个人令牌，上传的汇总统计可直接使用。",
     "examples": [
         "用 孟德尔随机化 LD 参考 的东亚人群面板，对我上传的暴露 GWAS 中 p < 5e-8 的 SNP 做 clumping，阈值 r² < 0.001",
         "用 孟德尔随机化 LD 参考 的 EUR 面板从我上传的暴露汇总统计中筛出独立工具变量，再对我上传的结局 GWAS 做 IVW、MR-Egger 与加权中位数分析"],
     "manifest": {"refdata": "mr"}},
    {"slug": "pgx-kb", "name": "药物基因组知识库", "version": "CPIC v1.54 · PharmGKB",
     "discipline": "医学与临床研究", "summary": "CPIC 指南数据库与 PharmGKB 临床注释。"
        "CPIC 数据导出含指南推荐、基因-药物对、等位基因定义与表型映射，可恢复进 PostgreSQL。"
        "PharmGKB 临床注释为每条变异-药物关联标出 1A 到 4 级证据等级。"
        "另装有 PharmCAT，可把 VCF 转成星号等位基因分型与 CPIC 用药建议。",
     "manifest": {"refdata": "pgx"}},
    {"slug": "mimic-code", "name": "MIMIC 衍生变量代码", "version": "mimic-code v3.0.1",
     "discipline": "医学与临床研究", "summary": "MIMIC 官方衍生变量 SQL，数据需自备 PhysioNet 资质。"
        "衍生变量查询可算出 SOFA、Sepsis-3、KDIGO 急性肾损伤、生命体征、化验组合等，"
        "建库脚本可把 MIMIC 的 CSV 导入 PostgreSQL 或 DuckDB。数据本身不含在内：需在 PhysioNet 取得资质后自行获取，且北京区从 PhysioNet 下载常常很慢。",
     "manifest": {"refdata": "mimic-code"}},
    {"slug": "mesh", "name": "MeSH 主题词", "version": "2026",
     "discipline": "医学与临床研究", "summary": "MeSH 2026 主题词与副主题词，用于编写检索式。"
        "每个主题词带树状号、入口词与范围注释，起草 PubMed 或系统综述检索式时，可据此把一个概念扩展到下位词与同义词。"
        "补充概念记录未收录。在 PubMed 上执行检索仍需联网。",
     "manifest": {"refdata": "mesh"}},
    {"slug": "icd", "name": "ICD 编码表", "version": "ICD-11 中英 2025-01 · ICD-10-CM 2026",
     "discipline": "医学与临床研究", "summary": "ICD-11 中英文编码表与 ICD-10-CM 2026 编码表。"
        "ICD-11 表列出 MMS 全部编码及其标题与章节、区块层级，中英两版对照，便于在两种语言之间对应诊断。"
        "ICD-10-CM 是美国临床修订版，含编码与完整描述。国家临床版 ICD-10 与 ICD-10 到 ICD-11 的官方映射表未收录。",
     "manifest": {"refdata": "icd"}},
    {"slug": "hpo-mondo", "name": "HPO / Mondo / Orphanet", "version": "v2026-09-01",
     "discipline": "医学与临床研究", "summary": "HPO 人类表型本体、Mondo 疾病本体与 Orphanet 罕见病。"
        "HPO 附疾病与基因注释，是按表型诊断罕见病、计算患者相似度的基础。"
        "Mondo 把 OMIM、Orphanet、DOID 等来源的疾病编号统一起来。Orphanet 提供罕见病名称与交叉引用，以及相关表型和基因。",
     "manifest": {"refdata": "ontology"}},
    {"slug": "scispacy-ref", "name": "scispaCy 实体链接库", "version": "UMLS 2022AB · MeSH · RxNorm · GO · HPO",
     "discipline": "医学与临床研究", "summary": "UMLS、MeSH、RxNorm、GO 与 HPO 实体链接库。"
        "把生物医学文本里的提及链接到 UMLS CUI、MeSH 主题词、HPO 术语等概念编号。"
        "配合已装的 scispaCy 模型使用：三个通用管线与四个 NER 模型，其中 BC5CDR 识别化学物与疾病。完整的 UMLS 元叙词表需 UTS 账号，未收录。",
     "manifest": {"refdata": "scispacy"}},
    {"slug": "bakta-db", "name": "bakta 库", "version": "db-light · AMRFinderPlus 2026-08",
     "discipline": "生命科学", "summary": "bakta 轻量库与 AMRFinderPlus 耐药基因库。"
        "注释细菌基因组、MAG 与质粒，并经 AMRFinderPlus 报告耐药基因。轻量库对部分蛋白的注释不如完整库详细，换来小得多的体积。"
        "输出 GFF3、GenBank 与 EMBL 文件，可直接用于提交。",
     "manifest": {"refdata": "bakta"}},
    {"slug": "checkm2-db", "name": "CheckM2 库", "version": "uniref100.KO.1",
     "discipline": "生命科学", "summary": "评估 MAG 完整性与污染度的 DIAMOND 库。"
        "用机器学习模型代替谱系特异的标记基因集，参考基因组少的类群也能评估。"
        "其完整度与污染度是发表 MAG 时 MIMAG 质量分级的核心指标，可直接评估 MetaBAT2、SemiBin2 的分箱结果。",
     "manifest": {"refdata": "checkm2"}},
    {"slug": "qiime2-classifier", "name": "QIIME2 分类器", "version": "SILVA 138 · Greengenes2 2024.09",
     "discipline": "生命科学", "summary": "与内置 QIIME 2 版本匹配的朴素贝叶斯分类器，无需重新训练。"
        "在 QIIME 2 中给 DADA2 或 Deblur 得到的 16S ASV 做物种注释。两个分类器都用 16S 全长序列训练，适用于任何扩增区段。"
        "Greengenes2 较新，其分类体系以全基因组系统发育为基准。",
     "manifest": {"refdata": "qiime2"}},
    {"slug": "uniprot-swissprot", "name": "UniProt Swiss-Prot", "version": "2026_04",
     "discipline": "生命科学", "summary": "人工审阅的 Swiss-Prot 蛋白序列，FASTA 格式。"
        "内置 BLAST 与 DIAMOND 库都由这份文件建成。序列标题带蛋白名、物种与基因名，便于按物种或基因家族取出子集，比如做质谱搜库用的数据库。不含 TrEMBL。",
     "manifest": {"refdata": "uniprot"}},
    {"slug": "diamond-swissprot", "name": "DIAMOND swissprot", "version": "2026-09",
     "discipline": "生命科学", "summary": "DIAMOND 格式的 Swiss-Prot，用于蛋白比对。"
        "与 BLAST 库由同一版 Swiss-Prot 建成。在整个蛋白组、宏基因组预测基因这类大批量查询上，DIAMOND 比 BLASTP 快得多，其高灵敏模式的灵敏度与 BLASTP 接近。",
     "manifest": {"refdata": "diamond"}},
    {"slug": "hg38-genome", "name": "hg38 · GRCh38", "version": "iGenomes UCSC · GENCODE v50",
     "discipline": "生命科学", "summary": "人类参考基因组，含注释与比对、定量索引。比对需 Pro 及以上方案。"
        "带 bwa、Bowtie2 与 HISAT2 比对索引，salmon 与 kallisto 转录组索引，以及供 tximport 用的转录本到基因对照表，无需下载或建索引。"
        "基因组序列的 chr 命名与 GENCODE 注释一致。转录本定量 4 GB 内存即可；不含 STAR 索引（需 32 GB）。",
     "examples": [
         "用 hg38 · GRCh38 的 salmon 索引给我上传的 RNA-seq fastq 做转录本定量，再汇总到基因层面",
         "把这对外显子测序 fastq 用 bwa 比对到 hg38 · GRCh38，用 GATK HaplotypeCaller 检测变异，输出 VCF",
         "从 hg38 · GRCh38 的 GENCODE 注释里取出 TP53 的所有转录本，列出外显子坐标"],
     "manifest": {"refdata": "hg38"}},
    {"slug": "kraken2-db", "name": "Kraken2 库", "version": "standard-8 · viral 2026-06",
     "discipline": "生命科学", "summary": "物种分类标准库与病毒库，含 Bracken 文件。"
        "standard-8 是压缩到 8 GB 的标准库（细菌、古菌、病毒、质粒与人类），灵敏度略有损失。"
        "Pro 及以上方案可整库载入，较低方案可用内存映射方式运行，速度较慢；病毒库任何方案都能用。不含 70 GB 的完整标准库。",
     "examples": [
         "用 Kraken2 库 的病毒库检查我上传的 RNA-seq 读段里有没有病毒序列，按物种汇总命中",
         "用 Kraken2 库 的 standard-8 库给我的宏基因组读段做物种分类，再用 Bracken 估计物种丰度",
         "用 Kraken2 库 比较我六个肠道宏基因组样本在属水平的组成，画堆叠柱状图"],
     "manifest": {"refdata": "kraken2"}},
    {"slug": "blast-db", "name": "BLAST 库", "version": "swissprot · 16S_ribosomal_RNA",
     "discipline": "生命科学", "summary": "预建的 Swiss-Prot 与 16S rRNA 库。"
        "Swiss-Prot 的命中都带人工审阅的可靠注释，体量只有 nr 的一小部分。"
        "16S 库收录细菌与古菌模式菌株的 RefSeq 精选序列，可用于鉴定分离株。不含 nr 与 nt。",
     "examples": [
         "用 BLAST 库 的 16S 库鉴定我上传的 16S Sanger 测序序列，列出前五个匹配及其一致度",
         "用 BLAST 库 的 swissprot 库搜索我上传的蛋白序列，每条保留 E 值小于 1e-10 的最佳命中"],
     "manifest": {"refdata": "blast"}},

    # ------------------------------------------------------------------
    # 公开临床与组学数据库（占位条目）。
    #
    # 这些库全部要注册申请或签署数据使用协议才能拿到，平台**不预置任何数据**，
    # 也不去联网探测——探测只会得到"没有"，和真正的"需要申请"是两回事。
    # 所以 manifest 里用 apply_url + access 表达获取方式，available 恒为 False，
    # 前端据此显示「需注册申请」而不是「缺少依赖」，并在卡片上给出官网入口。
    #
    # 为什么不让 available 为 None：那样前端不显示任何状态，用户以为条目是坏的，
    # 也不知道该去哪申请。明确标"需注册申请"并给链接，用户才知道下一步做什么。
    # ------------------------------------------------------------------
    {"slug": "mimic-iv", "name": "MIMIC-IV 重症监护数据库", "version": "v3.1 · 2008–2019",
     "discipline": "医学与临床研究",
     "summary": "麻省理工学院与 Beth Israel Deaconess 医学中心共建的公开重症监护数据库，"
        "覆盖 2008–2019 年、超过 40 万名患者与约 5 万次 ICU 住院记录，"
        "含内科、外科、心脏外科等多个 ICU 单元。数据高度详细、时间分辨率高、跨模块关联强，"
        "是重症与围术期真实世界研究的首选库。需在 PhysioNet 完成认证并通过 CITI 培训。",
     "examples": [
         "用 MIMIC-IV 重症监护数据库 提取 ICU 患者的液体出入量与乳酸，评估液体平衡对 28 天死亡的影响",
         "用 MIMIC-IV 重症监护数据库 按 SOFA 评分分层，比较早期与延迟机械通气患者的预后"],
     "manifest": {"apply_url": "https://physionet.org/content/mimiciv/3.1/",
                  "access": "需注册 PhysioNet 账号、完成 CITI 研究诚信培训并通过实名认证后申请",
                  "available": False, "detail": "需注册申请", "placeholder": True}},
    {"slug": "charls", "name": "CHARLS 中国健康与养老追踪调查", "version": "2011–2020 多期",
     "discipline": "医学与临床研究",
     "summary": "面向中国中老年人群的大规模跨学科追踪调查，探讨中老年常见病的发病规律、"
        "危险因素与长期预后。已跨越十余年追踪，覆盖全国 28 个省（区、市），"
        "约 1.24 万户家庭、近 1.9 万名受访者，含体格检查、血检与问卷。需注册后申请下载。",
     "examples": [
         "用 CHARLS 中国健康与养老追踪调查 分析中老年人群中抑郁症状与心血管事件的关联",
         "用 CHARLS 中国健康与养老追踪调查 构建老年综合征的预测模型并做内部验证"],
     "manifest": {"apply_url": "https://charls.pku.edu.cn/",
                  "access": "需在 CHARLS 官网注册账号并提交数据使用申请",
                  "available": False, "detail": "需注册申请", "placeholder": True}},
    {"slug": "nhanes", "name": "NHANES 美国国家健康与营养调查", "version": "1999 年起连续调查",
     "discipline": "医学与临床研究",
     "summary": "美国 CDC 主导的国家健康与营养调查，每位参与者都有详尽的体检测量、"
        "实验室检测与问卷信息。自 1999 年进入连续调查阶段，含约 10 个周期、"
        "超过 5 万名参与者，研究变量超过 5 万个，是研究疾病风险因素与制定临床指南的重要依据。",
     "examples": [
         "用 NHANES 美国国家健康与营养调查 分析美国成人中血清尿酸与代谢综合征的关系",
         "用 NHANES 美国国家健康与营养调查 比较不同种族人群的糖尿病患病率与血糖控制情况"],
     "manifest": {"apply_url": "https://www.cdc.gov/nchs/nhanes/",
                  "access": "公开数据可直接下载，无需申请；部分限制数据需向 NCHS 提交申请",
                  "available": False, "detail": "需注册申请", "placeholder": True}},
    {"slug": "uk-biobank", "name": "UK Biobank  UKB", "version": "50 万人 · 随访 20 年+",
     "discipline": "医学与临床研究",
     "summary": "英国大型前瞻性人群研究数据库，50 万名 40–69 岁志愿者，已完成超过 20 年随访。"
        "整合超大规模遗传数据与深度表型数据：问卷、体检、基因分型，部分参与者有全基因组（WGS）"
        "与全外显子组（WES）测序，另有脑、心脏、腹部 MRI 与全身 DEXA 影像，以及血液生物标志物。"
        "需机构申请并签署数据使用协议。",
     "examples": [
         "用 UK Biobank  UKB 分析 BMI 与全因死亡的剂量反应关系，并按基因型做分层",
         "用 UK Biobank  UKB 的心脏 MRI 影像与临床表型，评估左心室质量与心衰风险的关联"],
     "manifest": {"apply_url": "https://www.ukbiobank.ac.uk/enable-your-research/apply-for-access",
                  "access": "需由机构提交申请、签署数据使用协议并支付费用",
                  "available": False, "detail": "需注册申请", "placeholder": True}},
    {"slug": "seer", "name": "SEER 美国癌症监测数据库", "version": "覆盖美国 48% 人口",
     "discipline": "医学与临床研究",
     "summary": "美国最具权威的癌症监测数据库之一，覆盖地区人口约占美国总人口的 48%，"
        "含数百万例癌症患者。提供诊断年份、原发部位、肿瘤分期、组织学类型、"
        "初诊治疗方式（手术、放疗、化疗）与生存随访等变量，并持续更新。"
        "需注册并签署数据使用协议。",
     "examples": [
         "用 SEER 美国癌症监测数据库 分析不同分期的胰腺癌患者手术与未手术的 5 年生存差异",
         "用 SEER 美国癌症监测数据库 按组织学类型分层，估计罕见肿瘤的长期生存趋势"],
     "manifest": {"apply_url": "https://seer.cancer.gov/data/access.html",
                  "access": "需注册 SEER 账号并签署数据使用协议（DUA）后申请",
                  "available": False, "detail": "需注册申请", "placeholder": True}},
    {"slug": "faers", "name": "FAERS FDA 不良事件报告系统", "version": "数千万份报告",
     "discipline": "医学与临床研究",
     "summary": "FDA 建立并维护的药物安全监测系统，收集全球自发上报的药品与治疗性生物制品"
        "不良事件报告。每条报告含患者基本信息、怀疑药品、合并用药、不良反应与事件结局，"
        "为药物警戒与合理用药提供真实世界证据。公开数据可按季度下载。",
     "examples": [
         "用 FAERS FDA 不良事件报告系统 统计某药物上报的肝损伤事件数，并计算报告比值比（ROR）",
         "用 FAERS FDA 不良事件报告系统 比较两种同类药物的不良反应谱差异"],
     "manifest": {"apply_url": "https://www.fda.gov/drugs/fdas-adverse-event-monitoring-system-faers",
                  "access": "公开季度数据可直接下载；个案数据需通过 FDA 开放数据接口获取",
                  "available": False, "detail": "需注册申请", "placeholder": True}},
    {"slug": "gbd", "name": "GBD 全球疾病负担研究", "version": "1990 年起 · 204 个国家",
     "discipline": "医学与临床研究",
     "summary": "系统性、全球性的科学研究项目，量化自 1990 年以来覆盖全球 204 个国家和地区的"
        "年度数据，涵盖超过 350 种疾病与伤害、80 多种风险因素的健康影响。"
        "可用于揭示某种疾病或风险因素在特定地区、年龄段与时期的真实负担和变化趋势。",
     "examples": [
         "用 GBD 全球疾病负担研究 绘制 1990–2021 年中国慢性肾病年龄标化死亡率的变化趋势",
         "用 GBD 全球疾病负担研究 比较不同国家糖尿病伤残调整寿命年（DALY）的差异"],
     "manifest": {"apply_url": "https://vizhub.healthdata.org/gbd-results/",
                  "access": "结果查询工具可直接使用；批量数据需注册 IHME 账号后申请下载",
                  "available": False, "detail": "需注册申请", "placeholder": True}},
    {"slug": "tcga", "name": "TCGA 癌症基因组图谱", "version": "33 种癌症类型",
     "discipline": "生命科学",
     "summary": "美国国家癌症研究所与国家人类基因组研究所联合发起的大型癌症研究计划，"
        "覆盖 33 种常见癌症类型，整合基因组测序、基因表达、甲基化、蛋白质组、"
        "病理分期与生存数据。可用于探索癌症机制、分析基因突变与差异表达基因、"
        "挖掘潜在治疗靶点，并通过生存分析明确基因与患者生存的联系。",
     "examples": [
         "用 TCGA 癌症基因组图谱 比较某基因在肿瘤与癌旁组织中的表达差异，并做生存分析",
         "用 TCGA 癌症基因组图谱 按突变负荷分层，评估免疫治疗潜在获益人群"],
     "manifest": {"apply_url": "https://portal.gdc.cancer.gov/",
                  "access": "开放数据可经 GDC 数据门户直接下载；受保护数据需申请 dbGaP 授权",
                  "available": False, "detail": "需注册申请", "placeholder": True}},
    {"slug": "geo", "name": "GEO 基因表达综合数据库", "version": "NCBI 维护",
     "discipline": "生命科学",
     "summary": "由美国国家生物技术信息中心（NCBI）权威维护的基因表达综合数据库，"
        "开放共享海量高通量数据，涵盖 RNA-seq、基因芯片、DNA 甲基化等多类型数据，"
        "覆盖人类、小鼠等多物种。可用于基因差异表达分析、筛选疾病相关生物标志物、"
        "探究生物学过程、挖掘疾病分子机制与筛选药物靶点。",
     "examples": [
         "用 GEO 基因表达综合数据库 下载某疾病的 RNA-seq 数据集，做差异表达分析并画火山图",
         "用 GEO 基因表达综合数据库 筛选某通路的关键基因，并在独立数据集中验证"],
     "manifest": {"apply_url": "https://www.ncbi.nlm.nih.gov/geo/",
                  "access": "公开数据可通过 NCBI GEO 界面或 E-utilities 接口直接下载",
                  "available": False, "detail": "需注册申请", "placeholder": True}},
    {"slug": "uniprot", "name": "UniProt 蛋白质序列数据库", "version": "1.5 亿+ 条序列",
     "discipline": "生命科学",
     "summary": "由欧洲生物信息研究所（EBI）、瑞士生物信息研究所（SIB）与美国国家生物技术"
        "信息中心（NCBI）共同维护的蛋白质序列数据库，整合 1.5 亿条以上蛋白质序列，"
        "涵盖从人类到微生物的多物种数据。可用于解析疾病相关蛋白质功能、筛选癌症靶点、"
        "预测药物相互作用，以及大规模蛋白质鉴定与定量分析。",
     "examples": [
         "用 UniProt 蛋白质序列数据库 查询某蛋白的结构域、功能注释与亚细胞定位",
         "用 UniProt 蛋白质序列数据库 批量获取一组靶点蛋白的序列，用于分子对接"],
     "manifest": {"apply_url": "https://www.uniprot.org/",
                  "access": "公开数据可通过网站或 REST API 直接下载；本平台已内置 Swiss-Prot 子集",
                  "available": False, "detail": "需注册申请", "placeholder": True}},
    {"slug": "tcmid", "name": "TCMID 中医药信息数据库", "version": "4.7 万处方 · 8159 草药",
     "discipline": "医学与临床研究",
     "summary": "由新加坡国立大学药学系生物信息学与药物设计（BIDD）小组维护的综合性中医药数据库。"
        "汇聚超过 4.7 万条经典处方、8159 种草药、2.5 万余种化合物，"
        "关联 6828 种药物、3791 种疾病与 1.7 万多个靶点，可用于解析中药复方机理、"
        "筛选活性成分，常用于网络药理学研究。",
     "examples": [
         "用 TCMID 中医药信息数据库 检索某经方的组成与活性成分，构建成分-靶点网络",
         "用 TCMID 中医药信息数据库 筛选某中药的活性成分并预测作用靶点，做网络药理学分析"],
     "manifest": {"apply_url": "http://www.megabionet.org/tcmid/",
                  "access": "需在 TCMID 官网注册账号后下载完整数据集",
                  "available": False, "detail": "需注册申请", "placeholder": True}},
    {"slug": "gwas-catalog", "name": "GWAS Catalog 全基因组关联研究库", "version": "3300+ 篇研究 · 6 万 SNP-性状",
     "discipline": "生命科学",
     "summary": "由美国国家人类基因组研究所（NHGRI）与欧洲生物信息研究所（EBI）联合打造。"
        "汇聚超过 3300 篇已发表的全基因组关联研究论文，囊括近 6 万种独特 SNP-性状关联，"
        "覆盖癌症、心血管病、糖尿病等常见疾病以及身高、体重等复杂性状。"
        "主要用于挖掘与复杂疾病相关的基因变异、研究疾病遗传机制，"
        "也是孟德尔随机化研究的核心数据来源。",
     "examples": [
         "用 GWAS Catalog 全基因组关联研究库 检索某疾病的显著 SNP，作为孟德尔随机化的工具变量",
         "用 GWAS Catalog 全基因组关联研究库 汇总某性状相关的遗传变异，做富集分析"],
     "manifest": {"apply_url": "https://www.ebi.ac.uk/gwas/",
                  "access": "公开数据可通过网站或 REST API 直接下载；本平台已内置 MR 工具变量参考集",
                  "available": False, "detail": "需注册申请", "placeholder": True}},
]

MODELS = [
    {"slug": "qwen-plus", "name": "通义千问 Qwen-Plus", "version": "云端",
     "discipline": "通用", "summary": "默认文本模型，中文医学语料覆盖好。",
     "manifest": {"provider": "dashscope"}},
    {"slug": "deepseek-flash", "name": "DeepSeek V4.1 Flash", "version": "云端",
     "discipline": "通用", "summary": "长上下文与代码任务，支持图片输入。",
     "manifest": {"provider": "deepseek"}},
    {"slug": "ollama-qwen", "name": "Ollama 本地模型", "version": "127.0.0.1:11434",
     "discipline": "通用", "summary": "不配置也能用的本机模型，数据不出机。",
     "manifest": {"provider": "ollama"}},
    {"slug": "whisper", "name": "Whisper 语音转写", "version": "small / large-v3-turbo",
     "discipline": "通用", "summary": "访谈录音转文字（选装 faster-whisper）。",
     "manifest": {"check": "import faster_whisper"}},
    # ------------------------------------------------------------------
    # 云主机 /opt/refdata 下的预训练模型权重。
    #
    # 和前两批的数据库一样走 refdata 判定：目录存在且非空才算可用。
    # 为什么不留空 manifest：前端只对 available === false 标"未安装"，
    # 留空就是一张没有状态的卡片，用户点「使用」才发现权重不在本机。
    # 注意与已有 whisper 条目的区别：那条是"whisper CLI 能不能用"（import
    # faster_whisper），这条是"云主机上的权重文件在不在"，两件事分别判。
    # ------------------------------------------------------------------
    {"slug": "totalsegmentator-models", "name": "TotalSegmentator 模型",
     "version": "v2.18 · 51 个免费任务", "discipline": "医学与临床研究",
     "summary": "TotalSegmentator 全部免费模型：CT 与 MR 共 117 类结构、51 个任务。"
        "除全身 CT 与 MR 模型外，免费模型还覆盖肺血管与气道、肝段与肝病灶、椎骨、头颈结构、肺结节与肾囊肿。"
        "需商用许可的 19 个任务未收录。3 mm 快速档在 4 GB 内存即可运行，全分辨率建议 Pro 及以上方案。",
     "manifest": {"refdata": "totalsegmentator"}},
    {"slug": "medical-pretrained", "name": "医学预训练模型",
     "version": "BiomedBERT · MedCPT · BiomedCLIP · Phikon-v2 · MedSAM2",
     "discipline": "医学与临床研究",
     "summary": "医学文本、图像与病理预训练模型，可离线加载。"
        "共十个模型：BiomedBERT，用于 PubMed 检索的 MedCPT 查询、文章与重排三个编码器，"
        "用于术语归一的 SapBERT，Bio_ClinicalBERT，中文医学 BERT，做图文任务的 BiomedCLIP，"
        "提取病理图块特征的 Phikon-v2，以及 MedSAM2 的全部权重。全部从本地加载，无需联网，在 CPU 上推理。",
     "manifest": {"refdata": "hf"}},
    {"slug": "text-pretrained", "name": "文本预训练模型",
     "version": "bge · MiniLM · SikuBERT · GuwenBERT · LTP 4",
     "discipline": "人文学科",
     "summary": "中文、多语与古汉语文本预训练模型，可离线加载。"
        "句向量：bge-small-zh（中文，512 维）、bge-m3（多语、长文本，1024 维）与多语 MiniLM（384 维）。"
        "掩码语言模型：bert-base-chinese 与 chinese-roberta-wwm-ext，古汉语用 SikuBERT 与 GuwenBERT，另有 LTP 4 小型模型。"
        "bge-m3 需 Pro 及以上方案，4 GB 档用 bge-small-zh。",
     "manifest": {"refdata": "textmodels"}},
    {"slug": "celltypist-models", "name": "CellTypist 模型", "version": "2026-09 全集",
     "discipline": "生命科学",
     "summary": "全部官方细胞类型注释模型，可离线加载。"
        "模型覆盖跨组织的免疫细胞，以及肺、肠道、发育期脑等器官图谱，以人类为主，另有部分小鼠模型。"
        "输入应为每个细胞归一化到 10,000 计数后取 log1p 的表达量，即 scanpy 标准流程的结果。注释结果写回 AnnData 对象，可直接作图。",
     "examples": [
         "用 CellTypist 模型 里的 Immune_All_Low 模型给我的 PBMC 数据注释细胞类型，结果写回 h5ad",
         "列出 CellTypist 模型 里有哪些模型，挑最适合人肺组织的那个给我的数据做注释"],
     "manifest": {"refdata": "celltypist"}},
    {"slug": "yolo-weights", "name": "YOLO 权重", "version": "YOLO26 n/s · YOLO11n",
     "discipline": "统计与机器学习",
     "summary": "YOLO26 nano 的 5 类视觉任务权重，另有 YOLO26s 与 YOLO11n。"
        "Ultralytics YOLO 是图像与视频目标检测的常用选择。nano 权重覆盖检测、分割、分类、姿态与旋转框，按名字即可离线加载。"
        "nano 模型在 CPU 上推理速度可用。其他权重首次使用时下载。",
     "examples": [
         "用 YOLO 权重 检测并统计我上传的照片里有多少人，保存标注后的图片",
         "用 YOLO 权重 估计我上传的视频帧里的人体关键点，画出膝关节角度随时间的变化",
         "用 YOLO 权重 分割我上传的显微图像中的目标，报告每个实例的面积"],
     "manifest": {"refdata": "yolo"}},
    {"slug": "tabpfn-weights", "name": "TabPFN 权重", "version": "v2",
     "discipline": "统计与机器学习",
     "summary": "分类与回归默认权重；更新版本需登录 Prior Labs 接受许可。"
        "TabPFN 是面向小型表格的预训练模型：一次前向即可预测，无需训练循环或调参。"
        "最适合几千行以内的数据集。v2 分类与回归模型在 CPU 上离线运行。",
     "manifest": {"refdata": "tabpfn"}},
    {"slug": "chroma-embedding", "name": "Chroma 嵌入模型", "version": "all-MiniLM-L6-v2",
     "discipline": "统计与机器学习",
     "summary": "Chroma 默认嵌入模型，向量检索可离线使用。"
        "all-MiniLM-L6-v2 以 ONNX 形式把英文句子映射为 384 维向量。"
        "有了它，Chroma 无需联网即可建库与检索。中文文本更适合用内置的 bge-small-zh 等模型。",
     "manifest": {"refdata": "chroma"}},
    {"slug": "whisper-weights", "name": "Whisper 语音转写模型", "version": "small · large-v3-turbo",
     "discipline": "通用",
     "summary": "Whisper small 与 large-v3-turbo，在 CPU 上转写录音。"
        "Whisper 语音识别的两档模型（faster-whisper 格式）：small 快、占内存少；large-v3-turbo 更准，建议 Pro（8 GB）及以上方案。"
        "在 CPU 上把录音、视频转成文字或带时间戳的字幕。",
     "examples": [
         "用 Whisper 语音转写模型 把我上传的讲座录音转成带时间戳的 SRT 字幕",
         "把这段英文访谈用 Whisper 语音转写模型 转写，再翻译成中文，整理成问答格式",
         "用 Whisper 语音转写模型 的 small 模型批量转写这个文件夹里的 20 段录音，汇总成一份文档"],
     "manifest": {"refdata": "whisper"}},
]


#: Python 包（云主机预装）。与 RUNTIMES 的区别：这不是可执行程序，
#: 而是装在某个运行时里的库，所以探测方式是 import 而不是 which。
#: module 字段写**用于 import 的名字**，不一定等于显示名——
#: 例如 PyMuPDF 的包名是 pymupdf、trafilatura 是 trafilatura、camelot 是 camelot。
PY_PACKAGES = [
    {"slug": "numpy-scipy", "name": "NumPy / SciPy", "version": "v2.5 / v1.18",
     "discipline": "通用",
     "summary": "数组、线性代数与科学计算。几乎所有 Python 科学计算库的底座；"
                "SciPy 补上优化、积分、插值、信号处理、稀疏矩阵与统计检验。",
     "manifest": {"modules": ["numpy", "scipy"]}},
    {"slug": "pandas", "name": "pandas", "version": "v2.3", "discipline": "通用",
     "summary": "基于 DataFrame 的表格数据分析。可读 CSV、Excel（含公式 .xls）、"
                "Parquet，以及 SPSS 与 Stata 文件。超出内存的数据更适合用 DuckDB 或 Polars 查询。",
     "manifest": {"modules": ["pandas"]}},
    {"slug": "matplotlib-seaborn", "name": "Matplotlib / seaborn",
     "version": "v3.11 / v0.13", "discipline": "通用",
     "summary": "静态绘图，已配置中文字体。默认字体是 Noto Sans CJK SC，"
                "中文标签无需额外设置即可显示；seaborn 补上箱线图、小提琴图、回归图等统计图。",
     "manifest": {"modules": ["matplotlib", "seaborn"]}},
    {"slug": "plotly-kaleido", "name": "Plotly + kaleido", "version": "v7.1 / v1.4",
     "discipline": "通用",
     "summary": "交互式图表，经 Kaleido 导出静态图。图表可缩放、悬停查看数值，"
                "并存为 HTML 分享；Kaleido 借助内置的 Chrome 导出 PNG、SVG 或 PDF。",
     "manifest": {"modules": ["plotly", "kaleido"]}},
    {"slug": "duckdb-polars", "name": "DuckDB / Polars", "version": "v1.5 / v1.44",
     "discipline": "通用",
     "summary": "用 SQL 查询大型 CSV 与 Parquet 文件。两者都不必把文件整体读入内存，"
                "4 GB 方案上也能处理数 GB 的表；DuckDB 直接对文件跑 SQL，"
                "Polars 提供高速的 DataFrame 接口。",
     "manifest": {"modules": ["duckdb", "polars"]}},
    {"slug": "jupyterlab", "name": "JupyterLab", "version": "v4.6", "discipline": "通用",
     "summary": "Notebook 环境，含 Python 与 R 内核及 papermill。除 Python 与 R 外，"
                "另有 Julia、Octave 与 SageMath 内核。papermill 可带新参数把 notebook "
                "从头跑到尾，是复现论文附带 notebook 的常用方式。",
     "manifest": {"modules": ["jupyterlab"], "bin": ["jupyter"]}},
    {"slug": "web-scraping", "name": "trafilatura / newspaper4k / Scrapy",
     "version": "v2.2 / v0.9 / v2.17", "discipline": "通用",
     "summary": "网页正文抽取、新闻采集与爬虫框架。trafilatura 从网页抽取干净的正文与元数据，"
                "newspaper4k 解析新闻文章，Scrapy 适合多页面批量抓取。"
                "需要登录的页面以及北京访问慢的网站，受网络条件限制。",
     "manifest": {"modules": ["trafilatura", "newspaper", "scrapy"]}},
    {"slug": "asr", "name": "faster-whisper / FunASR", "version": "v1.2 / v1.4",
     "discipline": "通用",
     "summary": "访谈与讲座录音转写，支持说话人分离。faster-whisper 离线读取内置的 Whisper 模型；"
                "FunASR 适合中文访谈，带标点恢复与 CAM++ 说话人分离；"
                "其模型约 2 GB，首次使用时从魔搭下载。",
     "manifest": {"modules": ["faster_whisper", "funasr"]}},
    {"slug": "pdf-extract", "name": "PyMuPDF / OCRmyPDF / camelot",
     "version": "v1.28 / v17.13 / v2.0", "discipline": "通用",
     "summary": "PDF 文本与表格抽取，为扫描件添加可检索文字层。表格抽取另有 pdfplumber 与 Tabula；"
                "OCRmyPDF 可同时识别简体与繁体中文，扫描书籍处理后便可检索、可复制。",
     "manifest": {"modules": ["pymupdf", "ocrmypdf", "camelot", "pdfplumber"]}},
    {"slug": "statsmodels", "name": "statsmodels", "version": "v0.15",
     "discipline": "统计与机器学习",
     "summary": "回归、时间序列与假设检验，输出统计报表。statsmodels 是 Python 中做估计与推断的"
                "标准库：OLS、广义线性模型、ARIMA 与状态空间模型，支持 R 风格公式。"
                "summary 表给出系数、标准误与诊断量，接近 R 或 Stata 的输出。",
     "examples": [
         "用 statsmodels 对我上传的 csv 做 OLS 回归，使用稳健标准误并检查残差",
         "用 statsmodels 对我上传的 csv 中的月度序列拟合季节性 ARIMA，并预测未来 12 个月",
         "用 statsmodels 对 titanic 数据做逻辑回归，报告比值比及 95% 置信区间"],
     "manifest": {"modules": ["statsmodels"]}},
    {"slug": "scikit-learn", "name": "scikit-learn", "version": "v1.9",
     "discipline": "统计与机器学习",
     "summary": "经典机器学习：分类、回归与聚类。Python 经典机器学习的标准库，"
                "含分类、回归、聚类、降维、特征工程与模型评估。另装有 XGBoost、LightGBM 与 CatBoost，"
                "并有 8 个经典数据集可离线加载，直接拿来练手。",
     "examples": [
         "用 scikit-learn 对我上传的 csv 做 5 折交叉验证，比较随机森林、逻辑回归和梯度提升",
         "用 scikit-learn 给这批客户数据做 K-means 聚类，选出合适的簇数并画轮廓系数图",
         "用 scikit-learn 搭一个包含缺失值填补和独热编码的流水线，调参后报告测试集指标"],
     "manifest": {"modules": ["sklearn"]}},
    {"slug": "boosting", "name": "XGBoost / LightGBM / CatBoost",
     "version": "v3.4 / v4.7 / v1.2", "discipline": "统计与机器学习",
     "summary": "表格数据的梯度提升，CPU 版本。梯度提升树是表格数据预测的常用方法，"
                "三者都提供 scikit-learn 风格的接口，另装有 SHAP 与 Optuna 用于解释与调参。"
                "R 中同样可用这三个库。",
     "examples": [
         "用 XGBoost / LightGBM / CatBoost 在 adult 数据集上预测收入，比较三个库的 AUC 并画 SHAP 特征重要性",
         "用 XGBoost / LightGBM / CatBoost 预测加州房价，配合早停调学习率与树深度"],
     "manifest": {"modules": ["xgboost", "lightgbm", "catboost"]}},
    {"slug": "pymc-arviz", "name": "PyMC + ArviZ", "version": "v6.3 / v1.3",
     "discipline": "统计与机器学习",
     "summary": "贝叶斯建模与后验诊断。PyMC 在 Python 中构建概率模型，并用 NUTS 采样；"
                "ArviZ 负责诊断与绘图，如 R-hat、有效样本量、轨迹图与后验预测检验。"
                "nutpie 已装好，并默认用它采样。",
     "examples": [
         "用 PyMC + ArviZ 对我上传的 csv 按学校拟合成绩的分层模型，检查 R-hat 与轨迹图",
         "用 PyMC + ArviZ 对这组转化计数做贝叶斯 A/B 检验，报告 B 优于 A 的概率"],
     "manifest": {"modules": ["pymc", "arviz"]}},
    {"slug": "pytorch", "name": "PyTorch", "version": "v2.13 CPU",
     "discipline": "统计与机器学习",
     "summary": "CPU 版深度学习：加载权重，运行小规模推理。多数科研代码都会导入 PyTorch，"
                "这个版本用于跑论文代码、加载已发布的权重与训练小模型。torchvision 随之安装，"
                "Keras 3 默认以 PyTorch 为后端。没有 GPU，大模型与长时间训练不现实。",
     "examples": [
         "用 PyTorch 在 CPU 上用 MNIST 训练一个小型 CNN，报告测试准确率与混淆矩阵",
         "用 PyTorch 在我上传的 csv 上训练一个带早停的 MLP，画出损失曲线"],
     "manifest": {"modules": ["torch", "torchvision"]}},
    {"slug": "darts", "name": "Darts", "version": "v0.47.0",
     "discipline": "统计与机器学习",
     "summary": "统一接口的时间序列预测，从 ARIMA 到深度模型，含回测。"
                "经典模型、树模型与深度模型共用一套 fit 与 predict 接口，可以放进同一次回测比较。"
                "支持协变量、多序列与概率预测。N-BEATS、TFT 等深度模型在 CPU 上训练，宜用小规模模型。",
     "examples": [
         "用 Darts 以 ARIMA、Theta 与 LightGBM 预测 seaborn flights 乘客数的最后 24 个月，比较各自的 MAPE",
         "用 Darts 在我上传的日销量 csv 上训练小型 N-BEATS 模型，预测未来 30 天并给出 80% 区间",
         "用 Darts 对我上传的月度序列做指数平滑的滚动回测，报告每个预测起点的 MAE"],
     "manifest": {"modules": ["darts"]}},
    {"slug": "tabpfn-tabnet", "name": "TabPFN / TabNet", "version": "v9.1.0 / v4.1.0",
     "discipline": "统计与机器学习",
     "summary": "表格深度学习：适合小数据的预训练 TabPFN 与 TabNet。"
                "TabPFN 对新表格只需一次前向计算即可预测，不必针对每个数据集训练，"
                "在小数据上常与调好的梯度提升相当。v2 权重离线可用，适合不超过 1 万行、500 个特征的表格；"
                "更新的权重需在 Prior Labs 网站接受许可，未包含在内。"
                "TabNet 是基于注意力的网络，需在每个数据集上从头训练。",
     "examples": [
         "用 TabPFN / TabNet 对 scikit-learn 自带的乳腺癌数据集做分类，与 XGBoost 比较五折交叉验证的 AUC",
         "用 TabPFN / TabNet 预测我上传的 300 名患者 csv 中的结局列，给出准确率与混淆矩阵",
         "用 TabPFN / TabNet 在 scikit-learn 自带的糖尿病数据集上做回归，画出预测值对观测值的散点图"],
     "manifest": {"modules": ["tabpfn", "pytorch_tabnet"]}},
    {"slug": "autogluon", "name": "AutoGluon / GluonTS", "version": "v1.6.2 / v0.17.0",
     "discipline": "统计与机器学习",
     "summary": "表格、多模态与时间序列的自动机器学习，另有 GluonTS。"
                "AutoGluon 出自 Amazon，几行代码即可训练 LightGBM、CatBoost、XGBoost、随机森林与神经网络，"
                "并堆叠成集成模型。TimeSeriesPredictor 对预测任务做同样的事，GluonTS 另提供 DeepAR 等概率模型。"
                "文本与图像的多模态模型没有 GPU 会很慢。",
     "examples": [
         "用 AutoGluon / GluonTS 在 OpenML 的 credit-g 数据集上训练，限时 10 分钟，展示模型排行榜",
         "用 AutoGluon / GluonTS 为我上传的长表销量 csv 中的每家门店预测未来 14 天，报告加权分位数损失",
         "用 AutoGluon / GluonTS 预测 OpenML house_prices 数据集中的房屋售价，按置换重要性给特征排序"],
     "manifest": {"modules": ["autogluon", "gluonts"]}},
    {"slug": "fairlearn-aif360", "name": "Fairlearn / AIF360", "version": "v0.14.0 / v0.6.1",
     "discipline": "统计与机器学习",
     "summary": "模型公平性指标与偏差缓解。Fairlearn 用 MetricFrame 按群体比较各项指标，"
                "用 ExponentiatedGradient 与 ThresholdOptimizer 缩小差距。"
                "AIF360 出自 IBM，另有数十种公平性指标，以及预处理、训练中与后处理三个阶段的缓解方法，"
                "如重加权与拒绝选项分类。常用作基准的 OpenML adult 收入数据离线可用。",
     "examples": [
         "用 Fairlearn / AIF360 在 OpenML adult 数据集上按性别比较逻辑回归的选择率与真阳性率",
         "用 Fairlearn / AIF360 对我上传的贷款 csv 上的 LightGBM 模型施加均等几率约束的 ThresholdOptimizer，报告前后的准确率与差距"],
     "manifest": {"modules": ["fairlearn", "aif360"]}},
    {"slug": "keras", "name": "Keras 3 / keras3 (R)", "version": "v3.15.1 / v1.5.1",
     "discipline": "统计与机器学习",
     "summary": "多后端深度学习接口，默认用 PyTorch 后端；R 里用 keras3。"
                "同一份模型代码在默认 Python 里跑在 PyTorch 上，在 TensorFlow 环境里跑在 TensorFlow 上。"
                "R 中的 keras3 调用同一个库。An Introduction to Statistical Learning 深度学习实验所用的 "
                "ISLR2 数据也已装好。训练只用 CPU，适合小型网络与 Fashion-MNIST 这类数据集。",
     "examples": [
         "用 Keras 3 / keras3 (R) 在 torchvision 的 Fashion-MNIST 上训练小型 CNN，报告测试准确率与混淆矩阵",
         "用 Keras 3 / keras3 (R) 在我上传的小时级传感器 csv 上训练 LSTM 预测下一小时，画出测试集上的预测与实测对比",
         "在 R 里用 Keras 3 / keras3 (R) 对 ISLR2 的 Hitters 数据拟合小型神经网络预测薪水，与 lasso 比较测试误差"],
     "manifest": {"modules": ["keras"]}},
    {"slug": "ultralytics", "name": "Ultralytics YOLO", "version": "v8.4.174",
     "discipline": "统计与机器学习",
     "summary": "YOLO26 与 YOLO11：目标检测、分割、分类与姿态估计。"
                "除推理外，也能在 YOLO 格式的自有数据集上训练与验证模型，报告 mAP。"
                "YOLO26 各任务的 nano 权重以及 YOLO26s、YOLO11n 可离线加载。"
                "CPU 上训练适合小数据集；用量上报默认关闭。",
     "examples": [
         "用 Ultralytics YOLO 在我上传的 YOLO 格式数据集上训练 yolo26n 30 轮，报告验证集的 mAP50",
         "用 Ultralytics YOLO 统计我上传的交通视频每一帧里的汽车数量，画出数量随时间的变化",
         "用 Ultralytics YOLO 的旋转框模型检测我上传的航拍图像中的船只，保存标注后的图片"],
     "manifest": {"modules": ["ultralytics"]}},
    {"slug": "sdv", "name": "SDV", "version": "v1.38.5", "discipline": "统计与机器学习",
     "summary": "合成表格与关系型数据，含质量报告。SDV 学习表格的分布与相关结构，"
                "用高斯 Copula、CTGAN 或 TVAE 模型生成新行；也能处理多表数据库与序列数据。"
                "SDMetrics 报告从列分布与两两关系上比较合成数据与原始数据。"
                "表很大时，CTGAN 等深度模型在 CPU 上训练较慢。",
     "examples": [
         "用 SDV 对我上传的患者表拟合高斯 Copula，生成 1000 行合成数据并出质量报告",
         "用 SDV 在 OpenML adult 数据集的 5000 行样本上，按质量分比较高斯 Copula 与 CTGAN"],
     "manifest": {"modules": ["sdv"]}},
    {"slug": "pyextremes", "name": "pyextremes / Copulas / pyvinecopulib",
     "version": "v2.5.0 / v0.14.1 / v1.0.1", "discipline": "统计与机器学习",
     "summary": "极值分析与 Copula 模型，含藤 Copula。"
                "pyextremes 以区块最大值或超阈值法提取极值，用极大似然或 MCMC 拟合 GEV 与广义 Pareto 分布，"
                "并画出带置信区间的重现水平图。Copulas 拟合高斯与阿基米德族 Copula，"
                "pyvinecopulib 为多变量拟合藤 Copula。常见用途有洪水与降雨频率、风荷载与金融联合风险。",
     "examples": [
         "用 pyextremes / Copulas / pyvinecopulib 对我上传的日降雨序列取年最大值拟合 GEV，报告 50 年与 100 年一遇的重现水平及 95% 区间",
         "用 pyextremes / Copulas / pyvinecopulib 对我上传的逐时风速拟合超阈值模型，画出重现水平曲线",
         "用 pyextremes / Copulas / pyvinecopulib 对我上传的降雨与河道水位数据拟合 Copula，估计两者同时超过各自 99 分位数的频率"],
     "manifest": {"modules": ["pyextremes", "copulas", "pyvinecopulib"]}},
    {"slug": "ydata-profiling", "name": "ydata-profiling / Sweetviz / skimpy",
     "version": "v4.18.4 / v2.3.3 / v0.0.21", "discipline": "统计与机器学习",
     "summary": "自动探索性数据分析报告与数据概览。"
                "ydata-profiling 为每张表生成一份 HTML 报告：列统计、分布、相关性、缺失模式、重复行与警示。"
                "Sweetviz 比较两个数据集，例如训练集与测试集，或围绕目标变量做分析；"
                "skimpy 在控制台打印简洁的概览。ydata-profiling 在独立的 Python 环境里运行；"
                "表很大时用 minimal 模式更快。",
     "examples": [
         "用 ydata-profiling / Sweetviz / skimpy 为我上传的 csv 生成 HTML 数据概览报告，列出因缺失值或高相关被标记的列",
         "用 ydata-profiling / Sweetviz / skimpy 的 Sweetviz 比较我上传的训练集与测试集，指出分布不一致的特征"],
     "manifest": {"modules": ["ydata_profiling", "sweetviz", "skimpy"]}},
    {"slug": "chroma-hnswlib", "name": "Chroma / hnswlib", "version": "v1.5.9 / v0.8.0",
     "discipline": "统计与机器学习",
     "summary": "向量数据库与近邻检索，用于 RAG。"
                "Chroma 把文本块连同嵌入向量与元数据存在内存或磁盘上，按查询返回最相近的文本块，"
                "可按元数据过滤。默认的英文嵌入模型离线可用；中文文本更适合用内置的 bge-small-zh 等模型。"
                "hnswlib 是做快速近似检索的 HNSW 索引库，另已装有 faiss-cpu 与 sentence-transformers。",
     "examples": [
         "用 Chroma / hnswlib 按段落为我上传的英文 PDF 建索引，找出与样本量计算最相关的五段",
         "用 Chroma / hnswlib 存入我上传的 csv 里的摘要，返回与查询词 causal inference in epidemiology 最接近的十篇论文"],
     "manifest": {"modules": ["chromadb", "hnswlib"]}},
    {"slug": "transformers-datasets", "name": "Transformers + datasets",
     "version": "v5.17 / v5.0", "discipline": "统计与机器学习",
     "summary": "Hugging Face 模型与数据集库，权重首次使用时下载。"
                "调用 Hugging Face Hub 上文本、视觉与语音预训练模型的通用入口，另有 sentence-transformers "
                "与 faiss 用于向量化与检索。模型从 Hub 下载，北京区走镜像，可能较慢。"
                "bge-m3、bert-base-chinese 等多个中文与多语文本模型已内置，可离线加载。",
     "examples": [
         "用 Transformers + datasets 加载 bert-base-chinese，对我上传的中文文本做句向量并计算两两相似度",
         "用 Transformers + datasets 的 datasets 库把我上传的 csv 转成 Dataset 并统计各标签分布"],
     "manifest": {"modules": ["transformers", "datasets"]}},
    {"slug": "tsfresh", "name": "tsfresh / sktime / tslearn", "version": "v0.21 / v1.2 / v0.9",
     "discipline": "统计与机器学习",
     "summary": "时间序列特征提取与建模。"
                "tsfresh 从每条序列提取数百个特征，并保留与分类或回归相关的部分。"
                "sktime 覆盖预测与时间序列分类；tslearn 补充 DTW 距离与聚类。"
                "内置的轴承故障数据与 NASA C-MAPSS 发动机数据适合故障诊断与剩余寿命预测。",
     "examples": [
         "用 tsfresh / sktime / tslearn 对我上传的振动信号做特征提取，用随机森林做故障分类并列出最重要的十个特征",
         "用 tsfresh / sktime / tslearn 的 sktime 在我上传的多变量时序上比较 ARIMA 与指数平滑的滚动预测误差"],
     "manifest": {"modules": ["tsfresh", "sktime", "tslearn"]}},
    {"slug": "gymnasium-sb3", "name": "Gymnasium + Stable-Baselines3", "version": "v1.3 / v2.9",
     "discipline": "统计与机器学习",
     "summary": "强化学习环境与算法（PPO、SAC 等），CPU 训练。"
                "Gymnasium 是强化学习的标准环境接口，Stable-Baselines3 提供经过测试的 PPO、SAC、DQN 等实现，"
                "sb3-contrib 补充更多算法。已装有 MuJoCo、Atari、MiniGrid 与 PettingZoo 环境。"
                "经典控制任务在 CPU 上几分钟即可训练完；基于图像的任务较慢。",
     "examples": [
         "用 Gymnasium + Stable-Baselines3 在 CartPole 上训练 PPO，画出回报曲线并评估 100 回合的成功率",
         "用 Gymnasium + Stable-Baselines3 对我上传的控制系统参数做 SAC 调参实验，比较三组超参的收敛速度"],
     "manifest": {"modules": ["gymnasium", "stable_baselines3"]}},
    {"slug": "pymc-extras", "name": "pymc-extras / PreliZ / nutpie / BlackJAX",
     "version": "v0.15.1 / v0.28.0 / v0.16.11 / v1.7.1", "discipline": "统计与机器学习",
     "summary": "PyMC 扩展：先验设定、快速 NUTS 采样与 JAX 采样器。"
                "PreliZ 帮助选择先验并可视化。nutpie 是快速的 NUTS 采样器，这里也是 PyMC 的默认采样器。"
                "BlackJAX 提供用 JAX 写的采样器，pymc-extras 补充实验性的分布与模型类型。",
     "examples": [
         "用 pymc-extras / PreliZ / nutpie / BlackJAX 的 PreliZ 为我上传数据的回归系数选择先验并画出先验预测",
         "用 pymc-extras / PreliZ / nutpie / BlackJAX 在同一个模型上分别用 nutpie 与 BlackJAX 采样，比较有效样本量与耗时"],
     "manifest": {"modules": ["pymc_extras", "preliz", "nutpie", "jax"]}},
    {"slug": "bambi", "name": "Bambi / PyMC-Marketing", "version": "v0.21.0 / v1.2.0",
     "discipline": "统计与机器学习",
     "summary": "基于 PyMC 的公式式贝叶斯回归与营销组合模型。"
                "Bambi 用 lme4 风格的公式拟合贝叶斯混合模型。PyMC-Marketing 覆盖营销组合模型与客户生命周期价值。"
                "两者装在独立的 conda 环境里，与系统 Python 分开。",
     "examples": [
         "用 Bambi / PyMC-Marketing 用公式语法对我上传的临床数据拟合贝叶斯混合模型，报告各系数的后验分布",
         "用 Bambi / PyMC-Marketing 的 PyMC-Marketing 对我上传的各渠道投放与销量数据估计边际回报"],
     "manifest": {"modules": ["bambi", "pymc_marketing"]}},
    {"slug": "sbi", "name": "sbi", "version": "v0.27.0", "discipline": "统计与机器学习",
     "summary": "基于模拟的推断：为模拟器做神经后验估计。"
                "sbi 在模拟器的输出上训练神经网络，用于似然函数写不出来时近似后验。实现了 NPE、NLE 与 NRE。"
                "训练在 CPU 上进行，模拟次数宜适中。",
     "examples": [
         "用 sbi 为我上传的 ODE 模型做神经后验估计，比较两组参数的先验与后验",
         "用 sbi 对一批模拟数据做 NPE 训练，报告后验预测检验的结果"],
     "manifest": {"modules": ["sbi"]}},
    {"slug": "glum", "name": "glum / skglm / abess", "version": "v3.4.1 / v0.5 / v0.4.11",
     "discipline": "统计与机器学习",
     "summary": "带惩罚的广义线性模型、稀疏回归与最优子集选择。"
                "glum 能快速拟合带 lasso 与弹性网惩罚的大型广义线性模型，常用于保险定价。"
                "skglm 以 scikit-learn 接口提供更快的求解器与非凸惩罚。abess 直接搜索最优的预测变量子集。",
     "examples": [
         "用 glum / skglm / abess 对我上传的保险理赔数据拟合带弹性网惩罚的 Poisson GLM，比较三个库的系数与耗时",
         "用 glum / skglm / abess 的 abess 从 200 个预测变量中选出最优子集，报告入选变量与交叉验证误差"],
     "manifest": {"modules": ["glum", "skglm", "abess"]}},
    {"slug": "pygam", "name": "pyGAM", "version": "v0.12.0", "discipline": "统计与机器学习",
     "summary": "Python 广义可加模型。pyGAM 用样条拟合平滑的非线性效应，每一项仍可解释。"
                "支持线性、逻辑、泊松与伽马模型，并可画出每一项的偏依赖图。"
                "需要混合效应或更多平滑类型时，R 的 mgcv 更全面。",
     "manifest": {"modules": ["pygam"]}},
    {"slug": "causal-learn", "name": "causal-learn / pgmpy / Tigramite",
     "version": "v0.1.4.8 / v1.1.2 / v5.2.10.1", "discipline": "统计与机器学习",
     "summary": "因果发现、贝叶斯网络与时间序列因果图。"
                "causal-learn 实现 PC、FCI、GES 等因果发现算法。pgmpy 用于构建、学习与查询贝叶斯网络。"
                "Tigramite 用 PCMCI 在多变量时间序列中寻找因果联系。R 中的 pcalg 与 bnlearn 覆盖类似内容。",
     "manifest": {"modules": ["causal_learn", "pgmpy", "tigramite"]}},
    {"slug": "causallib", "name": "CausalML", "version": "v0.17.0", "discipline": "统计与机器学习",
     "summary": "增益建模与异质处理效应，基于元学习器。"
                "CausalML 用 S、T、X、R 学习器与增益树估计处理效应在个体间的差异。"
                "常用于营销与政策定向，目标是找出谁会对干预有反应。",
     "manifest": {"modules": ["causallib"]}},
    {"slug": "dowhy", "name": "DoWhy / LingAM / CausalPy", "version": "v0.14 / v1.12.2 / v0.9.0",
     "discipline": "统计与机器学习",
     "summary": "因果推断与反驳检验、LiNGAM 因果发现与准实验分析。"
                "DoWhy 用因果图写明假设，估计效应后再用安慰剂处理等反驳检验核查。"
                "LiNGAM 从非高斯数据中学习因果顺序，CausalPy 处理双重差分、中断时间序列等准实验。"
                "EconML 与它们一同装在独立的 conda 环境里。",
     "manifest": {"modules": ["dowhy", "lingam", "causalpy"]}},
    {"slug": "neuralforecast", "name": "NeuralForecast / MLForecast / pytorch-forecasting",
     "version": "v3.3.0 / v1.1.0 / v1.5.0", "discipline": "统计与机器学习",
     "summary": "神经网络与机器学习预测：N-HiTS、TFT 与滞后特征模型。"
                "NeuralForecast 与 MLForecast 出自 Nixtla，和同样已装的 StatsForecast 共用一种长表格式。"
                "MLForecast 把滞后与日期特征交给 LightGBM 或 XGBoost，可处理成千上万条序列。"
                "包括 pytorch-forecasting 在内的神经网络模型只能在 CPU 上训练，预测步长与序列数宜适中。",
     "manifest": {"modules": ["neuralforecast", "mlforecast", "pytorch_forecasting"]}},
    {"slug": "chronos-timesfm", "name": "Chronos / TimesFM", "version": "v2.3.2 / v3.0.2",
     "discipline": "统计与机器学习",
     "summary": "预训练时序基础模型零样本预测，权重首次使用时下载。"
                "Chronos 出自 Amazon，TimesFM 出自 Google。两者无需训练即可预测新序列，"
                "可在拟合模型之前快速得到基线。权重来自 Hugging Face，北京区经镜像站下载；"
                "Chronos-Bolt 等较小的版本在 CPU 上运行顺畅。",
     "manifest": {"modules": ["chronos", "timesfm"]}},
    {"slug": "pmdarima", "name": "pmdarima / pykalman / ruptures",
     "version": "v2.1.1 / v0.9.7 / v1.1.10", "discipline": "统计与机器学习",
     "summary": "自动 ARIMA、卡尔曼滤波与变点检测。"
                "pmdarima 把 R 中 forecast 包的 auto.arima 定阶搜索带到 Python，含季节阶数。"
                "pykalman 对线性状态空间模型做滤波与平滑，并用 EM 估计参数。"
                "ruptures 离线检测变点，提供 PELT、二分分割与动态规划等算法。",
     "manifest": {"modules": ["pmdarima", "pykalman", "ruptures"]}},
    {"slug": "aeon", "name": "aeon", "version": "v1.6.0", "discipline": "统计与机器学习",
     "summary": "时间序列分类、聚类、回归与异常检测。"
                "源自 sktime 的分支，专注时间序列机器学习：ROCKET 与 MiniRocket、HIVE-COTE 2，"
                "以及 DTW 等弹性距离。GunPoint、ItalyPowerDemand 等小型 UCR 数据集随包附带；"
                "UCR 与 UEA 档案的其余数据按需下载。",
     "manifest": {"modules": ["aeon"]}},
    {"slug": "flaml", "name": "FLAML / TPOT", "version": "v2.7.0 / v1.1.0",
     "discipline": "统计与机器学习",
     "summary": "自动机器学习：低成本模型搜索与遗传算法流水线搜索。"
                "FLAML 出自 Microsoft，在固定的时间预算内搜索 LightGBM、XGBoost、随机森林等学习器，"
                "小内存存档也用得上。TPOT 用遗传编程演化整条 scikit-learn 流水线（含预处理），"
                "搜索更广，耗时也更长。",
     "manifest": {"modules": ["flaml", "tpot"]}},
    {"slug": "h2o", "name": "H2O", "version": "v3.46.0.12", "discipline": "统计与机器学习",
     "summary": "本地 H2O 集群上的机器学习与 AutoML，Python 与 R 同版。"
                "在云主机上启动 Java 机器学习服务，Python 与 R 连接同一个集群。"
                "AutoML 训练 GLM、随机森林、GBM 与深度学习模型，再堆叠成集成，统一在排行榜上排名。"
                "数据全在服务进程内存中，4 GB 档宜限定具内存并使用较小的数据。",
     "manifest": {"modules": ["h2o"]}},
    {"slug": "ax-botorch", "name": "Ax / BoTorch", "version": "v1.3.1 / v0.18.1",
     "discipline": "统计与机器学习",
     "summary": "基于 PyTorch 的贝叶斯优化与自适应实验。"
                "两者均出自 Meta。Ax 负责建议、运行与记录试验的循环，支持约束、多目标与批量试验；"
                "BoTorch 提供底层的高斯过程模型与采集函数。除了调参，也用于规划实验与仿真，"
                "适合每次评估代价高、预算有限的场景。",
     "manifest": {"modules": ["ax", "botorch"]}},
    {"slug": "smac", "name": "SMAC / Hyperopt / Nevergrad / BayesianOptimization",
     "version": "v2.4.1 / v0.3.0 / v1.0.12 / v3.4.0", "discipline": "统计与机器学习",
     "summary": "超参数调优与黑箱优化。"
                "四种常用调参工具，策略各不相同。SMAC 以随机森林作代理模型，支持 Hyperband 等多保真搜索；"
                "Hyperopt 用 TPE 算法采样；Nevergrad 出自 Meta，提供 CMA-ES、差分进化等无梯度方法；"
                "BayesianOptimization 在连续区间上做高斯过程搜索。另装有 Optuna。",
     "manifest": {"modules": ["smac", "hyperopt", "nevergrad", "bayes_opt"]}},
    {"slug": "category-encoders", "name": "category_encoders / feature-engine",
     "version": "v2.11.1 / v1.9.4", "discipline": "统计与机器学习",
     "summary": "scikit-learn 流水线的类别编码与特征工程。"
                "category_encoders 提供目标编码、WOE、James-Stein、CatBoost 式、二进制与哈希编码，"
                "适合独热编码列数过多的情形。feature-engine 另有缺失值填补、离散化、离群值截尾与特征选择。"
                "两者都作为 scikit-learn 转换器使用，保留 pandas 列名。",
     "manifest": {"modules": ["category_encoders", "feature_engine"]}},
    {"slug": "mlxtend", "name": "mlxtend", "version": "v0.25.0", "discipline": "统计与机器学习",
     "summary": "关联规则、模型堆叠与特征选择。"
                "由 Sebastian Raschka 编写。Apriori 与 FP-Growth 用于购物篮分析中的频繁项集挖掘，"
                "顺序前向与后向选择用于挑选特征子集。另有堆叠分类器、偏差与方差分解、"
                "比较分类器的 McNemar 检验与决策区域图。",
     "manifest": {"modules": ["mlxtend"]}},
    {"slug": "imodels", "name": "imodels", "version": "v3.0.4", "discipline": "统计与机器学习",
     "summary": "可解释模型：规则列表、稀疏树与 FIGS。"
                "出自 UC Berkeley 郁彬团队。收录可以完整读懂的模型，如 RuleFit、贝叶斯规则列表与"
                "贪心规则列表、FIGS，以及树模型的层次收缩，均采用 scikit-learn 接口。"
                "适合临床与政策等需要人工核对简短规则集的场合。",
     "manifest": {"modules": ["imodels"]}},
    {"slug": "yellowbrick", "name": "Yellowbrick / dtreeviz", "version": "v1.5 / v2.3.2",
     "discipline": "统计与机器学习",
     "summary": "模型诊断图与决策树可视化。"
                "Yellowbrick 把 scikit-learn 模型包装成可视化器：ROC 与精确率-召回率曲线、学习曲线与验证曲线、"
                "残差图、类别分布，以及选择 k 的肘部法。dtreeviz 绘制 scikit-learn、XGBoost 与 LightGBM 的决策树，"
                "在每个分裂处显示特征分布，并可追踪单个预测的路径。",
     "manifest": {"modules": ["yellowbrick", "dtreeviz"]}},
    {"slug": "onnx-deploy", "name": "ONNX / skl2onnx / OpenVINO / skops",
     "version": "v1.23.2 / v1.20.0 / v2026.4.1 / v0.16.0", "discipline": "统计与机器学习",
     "summary": "模型导出与部署：ONNX、OpenVINO 与安全的 scikit-learn 存档。"
                "skl2onnx 把 scikit-learn 流水线转为 ONNX，onnxmltools 转换 LightGBM、XGBoost 与 CatBoost 模型；"
                "转换后可用同样已装的 ONNX Runtime 推理，不再依赖原库。OpenVINO 出自 Intel，在 CPU 上加速推理。"
                "skops 以加载前可检查的格式保存 scikit-learn 模型，规避 pickle 的风险。",
     "manifest": {"modules": ["skl2onnx", "onnx", "openvino", "skops"]}},
    {"slug": "river", "name": "River", "version": "v0.26.1", "discipline": "统计与机器学习",
     "summary": "数据流上的在线机器学习。"
                "模型逐条样本更新，数据流再长内存也不增长。涵盖线性模型、Hoeffding 树、自适应随机森林、"
                "聚类与异常检测，另有 ADWIN 等漂移检测器。Phishing 等几个小型数据流随包附带，较大的首次使用时下载。",
     "manifest": {"modules": ["river"]}},
    {"slug": "pyod", "name": "PyOD", "version": "v3.6.6", "discipline": "统计与机器学习",
     "summary": "离群点与异常检测算法。"
                "检测器从 LOF、孤立森林、单类 SVM 等经典方法，到 ECOD、COPOD 与自编码器。"
                "所有检测器共用 fit 与 decision_function 接口，可以在同一份数据上比较或组合多种方法。"
                "深度检测器在 CPU 上运行，大表格用经典方法更快。",
     "manifest": {"modules": ["pyod"]}},
    {"slug": "pomegranate", "name": "pomegranate / kmodes / MiniSom",
     "version": "v1.1.2 / v0.12.2 / v2.3.6", "discipline": "统计与机器学习",
     "summary": "混合模型与隐马尔可夫模型、类别数据聚类与自组织映射。"
                "pomegranate 以概率分布为构件，搭建混合模型、隐马尔可夫模型、马尔可夫链与贝叶斯网络，"
                "底层基于 PyTorch。kmodes 用 k-modes 聚类类别数据，用 k-prototypes 聚类数值与类别混合的数据。"
                "MiniSom 是自组织映射的小型 NumPy 实现。",
     "manifest": {"modules": ["pomegranate", "kmodes", "minisom"]}},
    {"slug": "opentsne", "name": "openTSNE / PaCMAP / TriMap / PHATE",
     "version": "v1.0.4 / v0.9.1 / v1.2.0 / v2.0.0", "discipline": "统计与机器学习",
     "summary": "降维可视化：t-SNE、PaCMAP、TriMap 与 PHATE。"
                "openTSNE 可在大数据集上快速运行 t-SNE，并能把新样本放进已有嵌入。"
                "PaCMAP 与 TriMap 在保留局部邻域的同时兼顾全局结构。PHATE 出自 Krishnaswamy 实验室，"
                "用于展示连续轨迹，常见于单细胞研究。另装有 UMAP。",
     "manifest": {"modules": ["openTSNE", "pacmap", "trimap", "phate"]}},
    {"slug": "lime-dice", "name": "LIME / DiCE", "version": "v0.2.0.1 / v0.12",
     "discipline": "统计与机器学习",
     "summary": "任意模型的局部解释与反事实样例。"
                "LIME 在单个预测附近拟合一个简单的局部模型，显示是哪些特征推动了结果，适用于表格、文本与图像。"
                "DiCE 出自 Microsoft，为一个预测生成多个不同的反事实样例，说明改变哪些特征会翻转结果。"
                "另装有 SHAP，用于全数据集上的特征归因。",
     "manifest": {"modules": ["lime", "dice_ml"]}},
    {"slug": "mapie", "name": "MAPIE / crepes / PUNCC", "version": "v1.5.0 / v0.9.1 / v0.8.0",
     "discipline": "统计与机器学习",
     "summary": "共形预测：带覆盖率保证的预测区间与预测集。"
                "包装任意已训练的模型，在留出数据上校准区间或预测集，使覆盖率在设定水平下成立，不依赖分布假设。"
                "MAPIE 处理回归、分类与时间序列；crepes 构建输出完整预测分布的共形预测系统；"
                "PUNCC 出自 DEEL 项目，另涵盖异常检测与目标检测。",
     "manifest": {"modules": ["mapie", "crepes", "puncc"]}},
    {"slug": "gpytorch", "name": "GPyTorch / GPy", "version": "v1.15.2 / v1.14.2",
     "discipline": "统计与机器学习",
     "summary": "高斯过程回归与分类。"
                "GPyTorch 在 PyTorch 上构建高斯过程，以变分与结构化核近似处理较大的数据，也是 BoTorch 的底层。"
                "GPy 出自 Sheffield 机器学习组，提供稀疏 GP、多输出 GP 与 GP-LVM 等经典模型。"
                "精确 GP 的计算量随样本数立方增长，在 CPU 上精确拟合宜控制在几千个点以内。",
     "manifest": {"modules": ["gpytorch", "GPy"]}},
    {"slug": "tensorflow", "name": "TensorFlow / TensorFlow Probability / TFDS",
     "version": "v2.21.0 / v0.25.0 / v4.9.10", "discipline": "统计与机器学习",
     "summary": "CPU 版 TensorFlow，含 TensorFlow Probability 与 Datasets。"
                "装在独立的环境里，与默认的 PyTorch 分开，其中的 Keras 使用 TensorFlow 后端。"
                "tf-keras 可运行旧的 Keras 2 代码。TensorFlow Probability 提供概率分布、HMC 与 NUTS 的 MCMC、"
                "变分推断与结构时间序列。TFDS 目录中的数据集首次使用时下载。",
     "manifest": {"modules": ["tensorflow", "tensorflow_probability", "tensorflow_datasets"]}},
    {"slug": "peft-trl", "name": "Accelerate / PEFT / TRL / Evaluate",
     "version": "v1.15.0 / v0.21.2 / v1.14.2 / v0.4.6", "discipline": "统计与机器学习",
     "summary": "Hugging Face 微调：LoRA、偏好对齐与评测指标。"
                "这几个库建立在 Transformers 之上：PEFT 提供 LoRA 等适配器，TRL 支持 SFT、DPO 与奖励模型训练，"
                "Accelerate 让同一份训练脚本适配不同设备与精度，Evaluate 计算常用评测指标。"
                "没有 GPU，微调只适合小模型。模型权重与多数指标脚本首次使用时从 Hugging Face 下载。",
     "manifest": {"modules": ["accelerate", "peft", "trl", "evaluate"]}},
    {"slug": "diffusers", "name": "Diffusers", "version": "v0.41.0", "discipline": "统计与机器学习",
     "summary": "扩散模型图像生成，权重首次使用时下载。"
                "Diffusers 运行 Stable Diffusion、SDXL 等扩散模型管线，做文生图、图生图与局部重绘。"
                "没有 GPU，生成较慢，SDXL 这类大模型可能超出内存。小模型或蒸馏模型更合适。",
     "manifest": {"modules": ["diffusers"]}},
    {"slug": "pykeen", "name": "PyKEEN", "version": "v1.11.1", "discipline": "统计与机器学习",
     "summary": "知识图谱嵌入与链接预测。"
                "PyKEEN 在同一套训练与排名评估（MRR、Hits@k）流程下实现了 TransE、RotatE、ComplEx、"
                "DistMult 等数十种嵌入模型。内置数据集从小型基准到 Hetionet 等生物医学图谱，多数首次使用时下载。"
                "小图谱在 CPU 上可训练，百万级三元组的图谱较慢。",
     "manifest": {"modules": ["pykeen"]}},
    {"slug": "opacus", "name": "Opacus / diffprivlib", "version": "v1.6.0 / v0.6.6",
     "discipline": "统计与机器学习",
     "summary": "差分隐私：PyTorch 训练与经典机器学习模型。"
                "Opacus 用 DP-SGD 训练 PyTorch 模型，并在训练过程中跟踪隐私预算 epsilon。"
                "diffprivlib 出自 IBM，提供逻辑回归、朴素贝叶斯、随机森林、k-means 等 scikit-learn 模型的"
                "差分隐私版本，以及拉普拉斯、高斯噪声等基础机制。两者都用来考察准确率与隐私之间的权衡。",
     "manifest": {"modules": ["opacus", "diffprivlib"]}},
    {"slug": "sb3-contrib", "name": "sb3-contrib / PettingZoo / MiniGrid / ALE",
     "version": "v2.9.0 / v1.27.0 / v3.1.0 / v0.12.1", "discipline": "统计与机器学习",
     "summary": "更多强化学习算法，另有多智能体、网格世界与 Atari 环境。"
                "sb3-contrib 在 Stable-Baselines3 之外补充更多算法，含 TRPO、QR-DQN、TQC、ARS、循环 PPO，"
                "以及能屏蔽无效动作的 MaskablePPO。PettingZoo 是 Gymnasium 的多智能体对应接口，"
                "MiniGrid 提供用于探索与课程学习研究的网格世界，ALE 提供 Atari 游戏。"
                "Atari 智能体从像素学习，没有 GPU 训练较慢。",
     "manifest": {"modules": ["sb3_contrib", "pettingzoo", "minigrid", "ale_py"]}},
    {"slug": "implicit", "name": "implicit / Surprise", "version": "v0.7.3 / v1.1.5",
     "discipline": "统计与机器学习",
     "summary": "推荐系统：隐式反馈与评分的协同过滤。"
                "implicit 用 ALS、BPR 与 Logistic 矩阵分解处理点击、播放这类用户与物品的交互矩阵，"
                "在稀疏数据上速度快。Surprise 面向显式评分，提供 SVD、SVD++、NMF 与近邻方法，"
                "并以 RMSE、MAE 做交叉验证。Surprise 首次使用时获取 MovieLens 与 Jester 数据集。",
     "manifest": {"modules": ["implicit", "surprise"]}},
    {"slug": "scikit-fda", "name": "scikit-fda", "version": "v0.10.1", "discipline": "统计与机器学习",
     "summary": "函数型数据分析：平滑、配准与函数型回归。"
                "scikit-fda 把每条曲线，例如生长曲线、光谱或日温度廓线，当作一个观测。"
                "它涵盖 B 样条或 Fourier 基平滑、含弹性对齐的配准、函数型主成分分析、基于深度的离群检测，"
                "以及函数型分类与回归，接口与 scikit-learn 一致。示例数据集首次使用时下载。",
     "manifest": {"modules": ["sklearn_fda"]}},
    {"slug": "ibis", "name": "Ibis / pyjanitor", "version": "v12.0.0 / v0.32.17",
     "discipline": "统计与机器学习",
     "summary": "跨 DuckDB、Spark 与 SQL 的数据框接口，另含数据清洗。"
                "Ibis 的数据框表达式写一次，即可作为 SQL 在 DuckDB、Polars、Spark 等引擎上运行。"
                "查询是惰性的，大于内存的 CSV 或 Parquet 文件可经 DuckDB 筛选与聚合，不必读进 pandas。"
                "pyjanitor 把 R janitor 的 clean_names、remove_empty 等清洗函数带到 pandas 的链式写法里。",
     "manifest": {"modules": ["ibis", "janitor"]}},
    # sparklyr 是 R 侧接口，不是 Python 模块——名称里保留但只探测 pyspark。
    # 若把 sparklyr 也塞进 modules，导入必然失败，整个条目会永远显示不可用。
    {"slug": "pyspark", "name": "PySpark / sparklyr", "version": "v4.2.0 / v1.9",
     "discipline": "统计与机器学习",
     "summary": "本地模式的 Apache Spark，可从 Python 与 R 调用。"
                "Spark 在单台主机上以本地模式运行，没有集群，数据规模受方案内存限制。"
                "主要用来开发之后要上集群的 Spark SQL、DataFrame 与 MLlib 代码，或读懂调用 Spark 的代码与数据。"
                "sparklyr 用 dplyr 写法从 R 驱动同一个 Spark。",
     "manifest": {"modules": ["pyspark"]}},
    {"slug": "mlflow", "name": "MLflow / DVC / W&B", "version": "v3.17.0 / v3.67.1 / v0.30.0",
     "discipline": "统计与机器学习",
     "summary": "实验追踪与数据版本管理，W&B 需自备账号。"
                "MLflow 为每次运行记录参数、指标与输出文件，可在网页界面里比较运行并登记模型；"
                "默认把运行记录存在本地 SQLite 文件里。DVC 配合 Git 为大型数据文件与流水线做版本管理。"
                "W&B 需要自备账号并联网；三者的用量上报都已关闭。",
     "manifest": {"modules": ["mlflow", "dvc", "wandb"]}},
    {"slug": "streamlit", "name": "Streamlit / Gradio / Shiny / FastAPI",
     "version": "v1.65.0 / v6.29.1 / v1.8.0 / v0.142.4", "discipline": "统计与机器学习",
     "summary": "数据应用、模型演示与 Web API，另有 Voilà 笔记本应用。"
                "Streamlit 与 Gradio 把 Python 脚本做成交互应用与模型演示，Shiny for Python 构建响应式应用，"
                "FastAPI 把模型发布成 Web API，Voilà 把 Jupyter 笔记本变成应用。R 的 Shiny 也已装好。"
                "应用在云主机上运行，在云桌面的浏览器里打开；用量上报已关闭。",
     "manifest": {"modules": ["streamlit", "gradio", "shiny", "fastapi", "voila"]}},
    {"slug": "openml", "name": "openml / ucimlrepo / Kaggle API / ISLP",
     "version": "v0.15.1 / v0.0.7 / v2.2.4 / v0.4.1", "discipline": "统计与机器学习",
     "summary": "OpenML、UCI 与 Kaggle 数据集取数，Kaggle 需自备账号。"
                "openml 从 OpenML 获取数据集、任务与已发布的基准运行结果，ucimlrepo 按编号加载 UCI 数据集及其元数据。"
                "ISLP 自带《An Introduction to Statistical Learning》Python 版的数据集。"
                "adult、mnist_784 等六个常用 OpenML 数据集可经 scikit-learn 的 fetch_openml 离线加载；"
                "其他数据集运行时下载，Kaggle 需要个人账号的令牌。",
     "manifest": {"modules": ["openml", "ucimlrepo", "kaggle", "ISLP"]}},
    {"slug": "llm-sdks", "name": "OpenAI / Anthropic / Google Gen AI SDK",
     "version": "v3.26.1 / v1.12.1 / v2.29.0", "discipline": "统计与机器学习",
     "summary": "大模型官方 API 客户端，需自备 API 密钥。"
                "研究脚本常用它们批量标注文本、从文档中抽取结构化字段，或在基准上比较不同模型。"
                "每个 SDK 都需要自备对应厂商的 API 密钥，费用由厂商按用量收取。"
                "Google Gen AI SDK 在独立的 Python 环境里运行。",
     "manifest": {"modules": ["openai", "anthropic", "google.genai"]}},
    {"slug": "litellm", "name": "LiteLLM / LangChain", "version": "v1.83.0 / v1.3.2",
     "discipline": "统计与机器学习",
     "summary": "统一调用各家大模型接口，搭建大模型应用。"
                "LiteLLM 用同一种 OpenAI 风格的请求调用 OpenAI、Anthropic、Gemini 等多家厂商，"
                "并按包内自带的价表估算费用。LangChain 与 LangGraph 用来搭建调用链、RAG 流程与智能体，"
                "已装 OpenAI 与 Anthropic 的集成包。两者调用的都是托管模型，需要对应厂商的 API 密钥。",
     "manifest": {"modules": ["litellm", "langchain"]}},
    {"slug": "llama-cpp", "name": "llama-cpp-python", "version": "v0.3.36",
     "discipline": "统计与机器学习",
     "summary": "在 CPU 上本地运行 GGUF 语言模型。"
                "它加载 Llama、Qwen、Gemma 等模型的 GGUF 量化版本，离线生成文本与嵌入向量，"
                "提供 OpenAI 风格的对话接口。只自带一个很小的测试模型；实际模型从 Hugging Face 下载，北京区走镜像站。"
                "没有 GPU，小型量化模型最实用，大模型可能超出方案内存。",
     "manifest": {"modules": ["llama_cpp"]}},
    {"slug": "rdkit", "name": "RDKit", "version": "v2026.03", "discipline": "化学与材料",
     "summary": "化学信息学：SMILES、描述符与子结构搜索。"
                "化学信息学里读分子、算指纹、生成构象与处理反应的标准工具包。"
                "同装有 mordred 描述符、datamol 与 molfeat 特征化，以及可在 CPU 上训练的性质预测模型 Chemprop。",
     "examples": [
         "用 RDKit 计算我上传的 csv 里每个 SMILES 的分子量、logP、TPSA 与 Lipinski 违规数",
         "用 RDKit 找出我上传的 SDF 里含磺酰胺基团的分子，排成网格图",
         "用 RDKit 按 Morgan 指纹与阿司匹林的相似度给我上传的化合物列表排序，保留前 20 个"],
     "manifest": {"modules": ["rdkit"]}},
    {"slug": "fenicsx", "name": "FEniCSx", "version": "v0.11", "discipline": "工程",
     "summary": "有限元求解偏微分方程，支持 MPI 并行。"
                "问题按变分形式书写，贴近数学表达，经 PETSc 求解。"
                "同带 gmsh、meshio 与 PyVista，用于剖分与绘图。百万网格以内 4 GB 方案可跑，更大的网格需 Pro 及以上方案。",
     "examples": [
         "用 FEniCSx 求解 L 形板在边界定温下的稳态导热，画出温度场",
         "用 FEniCSx 计算三维钢悬臂梁在自重下的挠度，并与梁理论对比"],
     "manifest": {"modules": ["dolfinx"]}},
    {"slug": "openturns", "name": "OpenTURNS / chaospy", "version": "v1.27 / v4.3",
     "discipline": "工程",
     "summary": "不确定性量化与可靠性分析：多项式混沌、失效概率。"
                "OpenTURNS 出自 EDF、Airbus 与 Phimeca，覆盖概率建模、蒙特卡罗、FORM 与 SORM。"
                "chaospy 用纯 Python 构建多项式混沌展开。",
     "manifest": {"modules": ["openturns", "chaospy"]}},
    {"slug": "bertopic", "name": "BERTopic / sentence-transformers", "version": "v0.17 / v6.1",
     "discipline": "人文学科",
     "summary": "基于句向量的主题模型与语义检索。"
                "BERTopic 按语义给帖子、开放题回答等短文本聚类，再用关键词给每个主题命名。"
                "中文搭配内置的 bge-small-zh 句向量，4 GB 档即可运行。"
                "sentence-transformers 也可用于语义检索与相似度计算。",
     "manifest": {"modules": ["bertopic", "sentence_transformers"]}},
    {"slug": "gensim", "name": "gensim / jieba", "version": "v4.4 / v0.42", "discipline": "人文学科",
     "summary": "主题模型与中文分词。"
                "gensim 可在较小内存下对大量语料训练 LDA 主题模型、word2vec 与 doc2vec。"
                "jieba 是常用的中文分词工具，支持自定义词典与关键词提取。R 里可用 jiebaR 做同样的分词。",
     "manifest": {"modules": ["gensim", "jieba"]}},
    {"slug": "hanlp", "name": "HanLP / LTP / Stanza", "version": "v2.1 / v4.2 / v1.15",
     "discipline": "人文学科",
     "summary": "中文分词、词性、实体识别与句法分析，含古汉语。"
                "三者都用内置模型离线运行。HanLP 另有语义角色、语义依存与古汉语模型。LTP 4 做分词、词性"
                "与命名实体。Stanza 输出 Universal Dependencies。另装有 SnowNLP、cn2txt、OpenCC、"
                "pypinyin 与 sxtwl。HanLP 多任务模型需 Pro 及以上方案。",
     "examples": [
         "用 HanLP / LTP / Stanza 给我上传的文言文分词并标词性，统计各个虚词的频次",
         "用 HanLP / LTP / Stanza 抽取我上传的新闻稿里的人名、地名与机构名，按频次排序",
         "用 HanLP / LTP / Stanza 对我上传的 txt 逐句做依存句法分析，列出主谓宾三元组"],
     "manifest": {"modules": ["hanlp", "ltp", "stanza"]}},
    {"slug": "pyfixest", "name": "pyfixest / linearmodels / DoubleML / EconML",
     "version": "v0.60 / v7.0 / v0.11 / v0.17", "discipline": "社会科学与经济",
     "summary": "计量经济：高维固定效应、面板与工具变量、双重机器学习。"
                "pyfixest 把 R fixest 的写法搬到 Python，带聚类标准误与双重差分的事件研究估计。"
                "linearmodels 覆盖面板、工具变量与联立方程估计。DoubleML 与 EconML 用机器学习估计处理效应，"
                "EconML 还能估计异质效应。",
     "examples": [
         "用 pyfixest / linearmodels / DoubleML / EconML 对我上传的企业面板跑双向固定效应模型，标准误聚类到企业",
         "用 pyfixest / linearmodels / DoubleML / EconML 对 linearmodels 自带的 wage_panel 数据分别跑混合 OLS、随机效应与固定效应，并用 Hausman 检验比较",
         "用 pyfixest / linearmodels / DoubleML / EconML 的 EconML 因果森林估计我上传的实验数据里的异质处理效应，说明哪些协变量造成差异"],
     "manifest": {"modules": ["pyfixest", "linearmodels", "doubleml", "econml"]}},
    {"slug": "networkx", "name": "NetworkX / igraph / CDlib / pyvis",
     "version": "v3.6 / v1.0 / v0.4 / v0.3", "discipline": "社会科学与经济",
     "summary": "社会网络分析、社区发现与交互式网络图。"
                "NetworkX 负责建图、中心性、路径与聚类；大图用 igraph 更快。"
                "CDlib 把 Louvain、Leiden 等几十种社区发现算法放在同一接口下，并带评价指标。"
                "pyvis 导出可交互的 HTML 网络图。",
     "examples": [
         "用 NetworkX / igraph / CDlib / pyvis 从我上传的边表构建合作者网络，计算度中心性与中介中心性，列出前 10 位作者",
         "用 NetworkX / igraph / CDlib / pyvis 对 Zachary 空手道俱乐部网络分别跑 Louvain 与 Leiden 社区发现，按模块度比较两种划分",
         "用 NetworkX / igraph / CDlib / pyvis 把我上传的网络做成可交互的 HTML 页面，节点按社区着色"],
     "manifest": {"modules": ["networkx", "igraph", "cdlib", "pyvis"]}},
    {"slug": "rdrobust", "name": "rdrobust / PyBLP / marginaleffects",
     "version": "v2.1 / v1.2 / v0.6", "discipline": "社会科学与经济",
     "summary": "断点回归、BLP 需求估计与边际效应。"
                "rdrobust 按数据选带宽，给出偏差校正的稳健置信区间，是应用断点回归的常用做法。"
                "PyBLP 按 Berry、Levinsohn 与 Pakes 的框架估计随机系数 logit 需求，自带经典的谷物与汽车数据。"
                "marginaleffects 从拟合好的模型计算边际效应、预测值与对比。",
     "manifest": {"modules": ["rdrobust", "pyblp", "marginaleffects"]}},
    {"slug": "semopy", "name": "semopy / factor_analyzer / pingouin",
     "version": "v2.3 / v0.5 / v0.6", "discipline": "社会科学与经济",
     "summary": "结构方程、探索性因子分析与心理学常用统计。"
                "semopy 用类似 lavaan 的语法拟合结构方程并给出拟合指标。"
                "factor_analyzer 做带旋转的探索性因子分析，以及 Bartlett 与 KMO 检验。"
                "pingouin 覆盖 t 检验、方差分析、相关、Cronbach's alpha 与效应量，结果以表格输出。",
     "manifest": {"modules": ["semopy", "factor_analyzer", "pingouin"]}},
    {"slug": "girth", "name": "girth / pyBKT", "version": "v0.8 / v1.4",
     "discipline": "社会科学与经济",
     "summary": "项目反应理论与知识追踪，用于教育测量。"
                "girth 从作答矩阵估计 Rasch、2PL、3PL 与多级计分 IRT 模型。"
                "pyBKT 在学习者的作答日志上拟合贝叶斯知识追踪模型，估计掌握程度。R 里更完整的 IRT 分析见 mirt。",
     "manifest": {"modules": ["girth", "pyBKT"]}},
    {"slug": "mesa", "name": "Mesa / AgentPy / pynetlogo", "version": "v3.5 / v0.1 / v0.5",
     "discipline": "社会科学与经济",
     "summary": "Python 主体建模（ABM）框架，可联动 NetLogo。"
                "Mesa 是 Python 主体建模的常用框架，带网格、网络、数据收集与交互可视化。"
                "AgentPy 适合做参数扫描实验。pynetlogo 从 Python 驱动 NetLogo 模型，批量设参数、收结果。",
     "manifest": {"modules": ["mesa", "agentpy", "pynetlogo"]}},
    {"slug": "biogeme", "name": "Biogeme / xlogit", "version": "v3.3 / v0.2",
     "discipline": "社会科学与经济",
     "summary": "离散选择模型：多项、嵌套与混合 logit。"
                "Biogeme 用极大似然估计离散选择模型，常见于交通与选择行为研究；"
                "也支持潜在类别，以及混合 logit 的模拟似然。xlogit 是混合 logit 的快速估计器，这里在 CPU 上运行。",
     "manifest": {"modules": ["biogeme", "xlogit"]}},
    {"slug": "riskfolio", "name": "Riskfolio-Lib / backtrader / pyfolio",
     "version": "v7.4 / v1.9 / v0.9", "discipline": "社会科学与经济",
     "summary": "投资组合优化、策略回测与绩效分析。"
                "Riskfolio-Lib 按均值方差、CVaR、风险平价以及 HRP 等层次模型构建组合。"
                "backtrader 在价格序列上回测交易策略。pyfolio 生成收益、回撤与风险的绩效报告。"
                "价格数据来自上传的文件，或 akshare 等行情接口。",
     "manifest": {"modules": ["riskfolio", "backtrader", "pyfolio"]}},
    {"slug": "otree", "name": "oTree", "version": "v5.10", "discipline": "社会科学与经济",
     "summary": "在线行为实验与实验经济学平台。"
                "oTree 用来搭建在浏览器里运行的多人实验，如公共品、最后通牒与拍卖博弈。"
                "它装在独立的 Python 3.11 环境里。实验可以在这里用开发服务器设计和测试；"
                "招募真实被试要部署到公网服务器。",
     "manifest": {"modules": ["otree"]}},
    {"slug": "cntext", "name": "cntext / SnowNLP / OpenCC / pypinyin",
     "version": "v1.9 / v0.12 / v1.4 / v0.55", "discipline": "社会科学与经济",
     "summary": "中文文本分析：情感词典、繁简转换与拼音。"
                "cntext 提供中文情感与语义词典及基于词典的指标，常用于管理学对企业文本的研究。"
                "SnowNLP 给出快速的情感分数，模型由商品评论训练，用于其他文体前先核对。"
                "OpenCC 做带地区用词的繁简转换，pypinyin 把汉字转为带声调的拼音。",
     "manifest": {"modules": ["cntext", "snownlp", "opencc", "pypinyin"]}},
    {"slug": "lifelines", "name": "lifelines", "version": "v0.30", "discipline": "医学与临床研究",
     "summary": "生存分析：KM 曲线与 Cox 回归。"
                "另含 Nelson-Aalen 估计、Weibull 等参数模型、加速失效时间模型、时协变量与比例风险假定检验。"
                "自带 Rossi 再犯数据等示例数据集。",
     "examples": [
         "用 lifelines 按治疗分组为我上传的随访数据画 Kaplan-Meier 曲线，并做 log-rank 检验",
         "用 lifelines 对我上传的队列以年龄、性别、分期拟合 Cox 模型，画风险比森林图",
         "用 lifelines 自带的 Rossi 数据集拟合 Cox 模型，逐个协变量检验比例风险假定"],
     "manifest": {"modules": ["lifelines"]}},
    # ------------------------------------------------------------------
    # 动态预测的 Python 侧实现。R 侧见 R_PACKAGES 里的 jmbayes2 / lcmm /
    # dynforest / dynamiclm / dynamic-eval；这里给不会 R 的用户一条等价路径。
    # 口径与 R 侧一致：必须按预测时点 × horizon 分别报告，不能只报一个总体 C-index。
    # ------------------------------------------------------------------
    {"slug": "dynamic-prediction-py", "name": "动态预测评价 sksurv + lifelines",
     "version": "scikit-survival v0.24 / lifelines v0.30", "discipline": "医学与临床研究",
     "summary": "动态预测的 Python 实现与评价。scikit-survival 提供累积风险估计、"
                "时间依赖 AUC 与 Brier Score、IPCW 加权的 C-index，以及随机生存森林 RSF；"
                "lifelines 提供带时依协变量的 Cox 与参数模型。"
                "两者配合可完成「界标法」路线：在每个界标时点重建风险集，"
                "用界标前的最近一次观测预测未来窗口的条件生存概率。"
                "需要深度生存模型时，同环境的 pycox 可在 CPU 上训练 DeepSurv、DeepHit 与 Cox-Time。"
                "评价须按预测时点与 horizon 分别输出，判别好不等于好用，"
                "校准与决策净获益才决定能否用于临床决策。",
     "examples": [
         "用 动态预测评价 sksurv + lifelines 以 1 到 6 个月为界标时点，输出各时点的 12 个月时间依赖 AUC",
         "用 动态预测评价 sksurv + lifelines 拟合随机生存森林，对我上传的纵向特征做动态预测并画 Brier Score 曲线"],
     "manifest": {"modules": ["sksurv", "lifelines"]}},
    {"slug": "totalsegmentator", "name": "TotalSegmentator / HD-BET / lungmask",
     "version": "v2.18 / v2.0 / v0.2", "discipline": "医学与临床研究",
     "summary": "CT 与 MR 全身器官分割、脑 MRI 去颅骨与肺分割。"
                "TotalSegmentator 与 HD-BET 使用内置权重离线运行，lungmask 的权重首次使用时从 GitHub 下载。"
                "3 mm 快速档在 4 GB 内存即可运行，全分辨率建议 Pro 及以上方案。"
                "在 CPU 上，一例腹部 CT 的快速档约需数分钟。",
     "examples": [
         "用 TotalSegmentator / HD-BET / lungmask 的快速档分割我上传的腹部 CT 中的肝、脾与双肾，报告各器官体积",
         "用 TotalSegmentator / HD-BET / lungmask 的快速档分割一例 MSD 脾脏训练集 CT 中的脾脏，计算与人工标注的 Dice 系数",
         "用 TotalSegmentator / HD-BET / lungmask 里的 HD-BET 给我上传的 T1 加权 MRI 去颅骨，在三个正交切面上叠加显示脑掩膜"],
     "manifest": {"modules": ["totalsegmentator", "HD_BET", "lungmask"]}},
    {"slug": "pyradiomics", "name": "PyRadiomics", "version": "v3.1.1a3",
     "discipline": "医学与临床研究",
     "summary": "影像组学特征提取：形状、一阶与纹理特征。"
                "除形状与一阶特征外，计算 GLCM、GLRLM、GLSZM、GLDM 与 NGTDM 纹理特征，"
                "可在原图及小波、LoG 等滤波图上提取，由 YAML 参数文件配置。"
                "输入为图像与掩膜，支持 NIfTI、NRRD 及 SimpleITK 能读的任何格式。常与 scikit-learn 或 R 配合做特征筛选与建模。",
     "examples": [
         "用 PyRadiomics 从我上传的 CT 图像与肿瘤掩膜中提取特征，每位患者一行，存成 CSV",
         "用 PyRadiomics 从我上传的图像与掩膜中提取原图与小波特征，用 LASSO 筛选特征，再按我的结局标签拟合逻辑回归模型",
         "用 PyRadiomics 计算 MSD 海马训练集标注的一阶与 GLCM 特征，比较海马前部与后部"],
     "manifest": {"modules": ["radiomics"]}},
    {"slug": "pydicom", "name": "pydicom / SimpleITK", "version": "v3.0 / v2.5",
     "discipline": "医学与临床研究",
     "summary": "DICOM 读写与医学影像处理。"
                "pydicom 读写 DICOM 头信息与像素数据，压缩传输语法由 pylibjpeg 与 GDCM 解码。"
                "SimpleITK 对三维图像做重采样、滤波、配准与分割，可读 DICOM 序列、NIfTI 与 NRRD。"
                "另装有 deid，用于头信息去标识化。",
     "manifest": {"modules": ["pydicom", "SimpleITK"]}},
    {"slug": "nibabel", "name": "NiBabel / nilearn", "version": "v5.4 / v0.13",
     "discipline": "医学与临床研究",
     "summary": "神经影像读写与统计学习。"
                "NiBabel 读写 NIfTI、GIFT1、CIFTI-2 与 FreeSurfer 的 MGH 和曲面文件。"
                "nilearn 拟合 fMRI 一、二阶 GLM，提取功能连接，结合 scikit-learn 做解码，并绘制脑图。"
                "nilearn 取用的图谱与示例数据在运行时下载；MNI 模板可从 TemplateFlow 离线取用。",
     "manifest": {"modules": ["nibabel", "nilearn"]}},
    {"slug": "mne", "name": "MNE", "version": "v1.13", "discipline": "医学与临床研究",
     "summary": "脑电与脑磁数据分析。"
                "涵盖滤波、ICA 去伪迹、分段、ERP、时频分析与源估计，可读 EDF、BDF、BrainVision、EEGLAB 与 FIF 文件。"
                "另装有连接性分析、ICLabel 成分分类与 fNIRS 扩展。MNE 的示例数据集在运行时下载。",
     "manifest": {"modules": ["mne"]}},
    {"slug": "monai", "name": "MONAI / TorchIO / nnU-Net", "version": "v1.6 / v1.2 / v2.8",
     "discipline": "医学与临床研究",
     "summary": "医学影像深度学习框架，含自配置分割 nnU-Net。"
                "MONAI 提供医学图像变换、UNet、SegResNet、SwinUNETR 等网络以及损失函数与评价指标，"
                "TorchIO 补充三维数据增强与图块采样。nnU-Net 根据数据集自动配置预处理、网络结构与训练。"
                "训练只在 CPU 上进行，适合 MSD 海马这类小数据集，nnU-Net 训练建议 Pro 及以上方案。",
     "manifest": {"modules": ["monai", "torchio", "nnunetv2"]}},
    {"slug": "torchxrayvision", "name": "TorchXRayVision", "version": "v1.5",
     "discipline": "医学与临床研究",
     "summary": "胸片分类与分割预训练模型。"
                "含在 NIH ChestX-ray14、CheXpert、MIMIC-CXR、PadChest 及其合集上训练的 DenseNet 分类模型，"
                "最多给出 18 种表现的评分，另有分割肺、心脏等胸部结构的模型。权重首次使用时从 GitHub 下载。"
                "胸片数据集本身未收录。",
     "manifest": {"modules": ["torchxrayvision"]}},
    {"slug": "highdicom", "name": "highdicom / pynetdicom / dicom2nifti",
     "version": "v0.28 / v3.0 / v2.6", "discipline": "医学与临床研究",
     "summary": "DICOM SEG/SR 对象、DICOM 网络收发与 NIfTI 转换。"
                "highdicom 把分割掩膜写成 DICOM SEG、把测量结果写成结构化报告，让模型输出能回到 PACS。"
                "pynetdicom 实现 C-ECHO、C-STORE、C-FIND 与 C-MOVE，可对本机的 Orthanc 服务器试用。"
                "dicom2nifti 把 CT 与 MR 序列转成 NIfTI。",
     "manifest": {"modules": ["highdicom", "pynetdicom", "dicom2nifti"]}},
    {"slug": "itk", "name": "ITK / itk-elastix", "version": "v5.4 / v0.25",
     "discipline": "医学与临床研究",
     "summary": "Python 中的 ITK 图像处理与 elastix 配准。"
                "ITK 把 C++ 工具包的滤波、分割与配准类带到 Python，可直接处理 NumPy 数组。"
                "itk-elastix 提供基于参数图的 elastix 配准，从刚体、仿射到 B 样条形变，"
                "并用 transformix 把结果应用到图像或点集。elastix 命令行工具也已安装。",
     "manifest": {"modules": ["itk"]}},
    {"slug": "pymedphys", "name": "PyMedPhys / dicompyler-core", "version": "v0.41 / v0.5",
     "discipline": "医学与临床研究",
     "summary": "放疗物理：Gamma 分析、DVH、RT 结构与计划读写。"
                "PyMedPhys 计算实测与计划剂量分布之间的 Gamma 通过率，读取 Elekta 加速器日志文件，"
                "并对 DICOM RT 文件去标识化。dicompyler-core 解析 RT 结构集、RT 计划与 RT 剂量文件，"
                "计算 DVH 及 D95、V20 等统计量。另装有 plastimatch 与 matRad，用于配准与治疗计划。",
     "manifest": {"modules": ["pymedphys", "dicompyler_core"]}},
    {"slug": "mne-bids", "name": "MNE-BIDS / autoreject / YASA / braindecode",
     "version": "v0.19 / v0.5 / v0.7 / v1.8", "discipline": "医学与临床研究",
     "summary": "脑电进阶：BIDS 整理、坏段剔除、睡眠分期与深度学习。"
                "MNE-BIDS 把脑电、脑磁与颅内脑电记录整理成 BIDS，autoreject 自动学习剔除阈值并修复坏段。"
                "YASA 用预训练分类器做睡眠分期，并检测纺锤波与慢波；braindecode 在 CPU 上训练 EEGNet 等脑电网络。"
                "Sleep-EDF 等大型睡眠库未收录。",
     "manifest": {"modules": ["mne_bids", "autoreject", "yasa", "braindecode"]}},
    {"slug": "nimare", "name": "NiMARE / neuromaps / pybids", "version": "v0.21 / v0.0.7 / v0.22",
     "discipline": "医学与临床研究",
     "summary": "神经影像坐标 meta 分析、脑图谱比较与 BIDS 查询。"
                "NiMARE 对 Sleuth 文件或表格中的激活峰坐标做 ALE、MKDA 等坐标 meta 分析，也支持基于图像的 meta 分析。"
                "neuromaps 在体积与皮层表面空间之间转换脑图，并用旋转零模型检验空间相关；"
                "pybids 按被试、任务与运行查询 BIDS 数据集。NeuroSynth 数据与 neuromaps 图谱在运行时下载。",
     "manifest": {"modules": ["nimare", "neuromaps", "pybids"]}},
    {"slug": "neurokit2", "name": "NeuroKit2 / wfdb / BioSPPy", "version": "v0.2 / v4.3 / v2.2",
     "discipline": "医学与临床研究",
     "summary": "心电、PPG、皮电与呼吸信号处理，含心率变异性分析。"
                "NeuroKit2 清洗信号、检测峰值，计算时域、频域与非线性 HRV 指标，还可模拟心电、PPG 与皮电信号用于测试。"
                "wfdb 读写 PhysioNet 格式，包括内置的 MIT-BIH 与 PTB-XL 心电库。"
                "BioSPPy 另提供一套心电、皮电与肌电处理流程，pyhrv 补充更多 HRV 指标。",
     "manifest": {"modules": ["neurokit2", "wfdb", "biosppy"]}},
    {"slug": "neuron", "name": "NEURON / NetPyNE / Elephant", "version": "v9.0 / v1.1 / v1.2",
     "discipline": "医学与临床研究",
     "summary": "神经元与网络建模仿真、脉冲序列分析。"
                "NEURON 模拟带 Hodgkin-Huxley 等离子通道机制的多房室神经元；图形界面已关闭，模型通过 Python 脚本运行。"
                "NetPyNE 依声明式描述构建并仿真网络，绘制放电栅格图与电位曲线。"
                "Elephant 计算发放率、ISI 分布、互相关等脉冲序列统计，经 Neo 读取数据。",
     "manifest": {"modules": ["neuron", "netpyne", "elephant"]}},
    {"slug": "openslide", "name": "OpenSlide / tifffile / wsidicom", "version": "v4.0 / v4.0 / v0.29",
     "discipline": "医学与临床研究",
     "summary": "全切片病理图像（SVS、NDPI 等）多级读取。"
                "OpenSlide 可读 Aperio、Hamamatsu、Leica、MIRAX、Philips、Ventana 及通用分块 TIFF 切片，"
                "以及 DICOM WSI。tifffile 基于 tifffile，可直接替换 OpenSlide；wsidicom 读写 DICOM 全切片图像。"
                "另装有 slideio 与 libvips，用于更多格式与金字塔转换。",
     "manifest": {"modules": ["openslide", "tifffile", "wsidicom"]}},
    {"slug": "tiatoolbox", "name": "TIAToolbox", "version": "v2.1", "discipline": "医学与临床研究",
     "summary": "计算病理：切片分块、染色归一与细胞核分割。"
                "涵盖切片读取、组织区域掩膜、图块提取，以及 Macenko、Vahadane、Reinhard 染色归一。"
                "HoVer-Net 等预训练模型的权重首次使用时下载。深度模型在 CPU 上运行，细胞核分割宜限定在选定区域。",
     "manifest": {"modules": ["tiatoolbox"]}},
    {"slug": "scikit-survival", "name": "scikit-survival / pycox", "version": "v0.28 / v0.3",
     "discipline": "医学与临床研究",
     "summary": "机器学习生存分析：随机生存森林与深度生存模型。"
                "scikit-survival 提供惩罚 Cox 模型、随机生存森林、梯度提升与生存 SVM，"
                "以 Uno C 指数、时间依赖 AUC 与综合 Brier 评分评价。自带 WHAS500、GBSG2 等数据集。"
                "pycox 在 CPU 上用 PyTorch 训练 DeepSurv、DeepHit 与 Cox-Time，METABRIC 等基准数据集首次使用时下载。",
     "manifest": {"modules": ["sksurv", "pycox"]}},
    {"slug": "medspacy", "name": "medspaCy / scispaCy", "version": "v1.3 / v0.6",
     "discipline": "医学与临床研究",
     "summary": "临床文本处理：否定检测、病历分段与生物医学实体识别。"
                "medspaCy 用 ConText 标出否定、既往、假设与家族史提及，并把病历切分为病史、评估等段落。"
                "scispaCy 提供生物医学 NER 模型，其中 BC5CDR 识别化学物与疾病，并可离线把实体链接到 UMLS、MeSH、"
                "RxNorm、GO 与 HPO。两者都面向英文文本。",
     "manifest": {"modules": ["medspacy", "scispacy"]}},
    {"slug": "fhir", "name": "fhir.resources / hl7apy / PyCap", "version": "v8.3 / v1.3 / v2.7",
     "discipline": "医学与临床研究",
     "summary": "医疗数据标准：FHIR、HL7 v2 与 REDCap 接口。"
                "fhir.resources 构建并校验 FHIR R5 资源，也支持 R4B 与 STU3。"
                "hl7apy 解析并构建 ADT、ORU 等 HL7 v2 消息，Synthea 可生成合成 FHIR 病人用于测试。"
                "PyCap 需要 REDCap 服务器地址与 API 令牌。",
     "manifest": {"modules": ["fhir", "hl7apy", "redcap"]}},
    {"slug": "pharmpy", "name": "Pharmpy / myokit / admet-ai", "version": "v2.0 / v1.39 / v2.0",
     "discipline": "医学与临床研究",
     "summary": "群体药动学（NONMEM 模型）、心肌电生理与 ADMET 预测。"
                "Pharmpy 读取、修改与转换 NONMEM 模型，NONMEM 本身是商业软件，未安装。"
                "Myokit 仿真心肌细胞模型，如动作电位与离子电流。"
                "ADMET-AI 用基于 TDC 数据训练的 Chemprop 模型，从 SMILES 预测 ADMET 性质。",
     "manifest": {"modules": ["pharmpy", "myokit", "admet_ai"]}},
    {"slug": "medsam2", "name": "MedSAM2", "version": "GitHub 2025-07",
     "discipline": "医学与临床研究",
     "summary": "医学影像交互式分割，支持 2D、3D 与视频。"
                "在一个层面上画框，掩膜即可传播到整个三维体积或视频。权重含通用模型，以及针对 CT 病灶、"
                "MRI 肝脏病灶与心脏超声的微调版。只能在 CPU 上运行，三维体积比 GPU 上慢得多。",
     "manifest": {"modules": ["sam2"]}},
    {"slug": "gate10", "name": "GATE 10", "version": "v10.1", "discipline": "医学与临床研究",
     "summary": "基于 Geant4 的蒙特卡罗模拟：PET、SPECT 成像与放疗剂量。"
                "GATE 10 用 Python 脚本定义几何、源与探测器。所需的 Geant4 数据集已就位，可离线运行。"
                "模拟只用 CPU，宜先用较少粒子数试跑，再逐步放大。",
     "manifest": {"modules": ["opengate"]}},
    {"slug": "scanpy", "name": "scanpy + anndata", "version": "v1.12 / v0.13",
     "discipline": "生命科学",
     "summary": "Python 单细胞分析，含 leiden、harmony、scrublet。"
                "围绕 AnnData（h5ad）完成标准流程：质控、归一化、聚类、UMAP 与标记基因。"
                "同时装有 bbknn 与 scanorama（数据整合）、scVelo（RNA 速率）、decoupler 与 LIANA（通路与配体受体分析）、muon（多组学）。"
                "配合内置的 CellTypist 模型可离线注释细胞类型。",
     "examples": [
         "用 scanpy + anndata 读取我上传的 pbmc.h5ad，做质控、归一化和 leiden 聚类，画出 UMAP",
         "用 scanpy + anndata 给我三个有批次效应的样本加 harmony 整合后再聚类，对比整合前后的 UMAP",
         "用 scanpy + anndata 找出每个簇的标记基因，画点图，导出每簇前 20 个基因的表格"],
     "manifest": {"modules": ["scanpy", "anndata", "leidenalg", "harmonypy"],
                  "probe": "scanpy"}},
    {"slug": "scvi-tools", "name": "scvi-tools", "version": "v1.5",
     "discipline": "生命科学",
     "summary": "单细胞概率模型：数据整合、去批次与注释。"
                "除用于整合的 scVI 外，还有从已注释参考迁移标签的 scANVI、用于 CITE-seq 的 totalVI 与用于单细胞 ATAC 的 PeakVI。"
                "模型直接读写 AnnData，可接入 scanpy 流程。没有 GPU，模型在 CPU 上训练，大数据集耗时较长。",
     "manifest": {"modules": ["scvi"]}},
    {"slug": "cellpose", "name": "Cellpose", "version": "v4.2",
     "discipline": "生命科学",
     "summary": "细胞与细胞核分割，权重首次使用时下载。"
                "分割荧光与明场显微图像中的细胞和细胞核，支持二维图像与三维图像栈，也可用少量手工标注的图像微调。"
                "得到的掩膜可直接交给 scikit-image 或 CellProfiler 测量细胞。没有 GPU，大图与三维图像栈在 CPU 上运行较慢。",
     "manifest": {"modules": ["cellpose"]}},
    {"slug": "biopython", "name": "Biopython / pysam", "version": "v1.88 / v0.24",
     "discipline": "生命科学",
     "summary": "在 Python 中读写序列与比对文件。"
                "Biopython 覆盖序列格式、两两比对、PDB 结构与进化树，并可经 Entrez 查询 NCBI（需联网）。"
                "pysam 封装 htslib，可随机读取带索引的 BAM、CRAM、VCF 与 tabix 文件。"
                "另装有 pyfaidx、cyvcf2、pybedtools 与 gffutils，分别处理 FASTA、VCF、BED 与 GFF。",
     "manifest": {"modules": ["Bio", "pysam"]}},
    {"slug": "gseapy", "name": "gseapy + goatools", "version": "v1.3 / v1.6",
     "discipline": "生命科学",
     "summary": "富集分析与 GO 注释，内置 go-basic。"
                "gseapy 在 Python 中做 GSEA、预排序 GSEA 与 ssGSEA；Enrichr 查询与基因集库下载需联网。"
                "goatools 基于内置本体做 GO 富集检验，基因到 GO 的注释文件（如 NCBI gene2go）需另行提供。",
     "manifest": {"modules": ["gseapy", "goatools"]}},
]

#: R 包（云主机预装）。探测走 Rscript -e 'requireNamespace(...)'，
#: 因为 R 包不能从 Python 侧 import。
R_PACKAGES = [
    {"slug": "lme4", "name": "lme4 + lmerTest + emmeans", "version": "v1.1",
     "discipline": "统计与机器学习",
     "summary": "线性与广义线性混合模型及边际均值。lme4 是 R 中处理重复测量、嵌套设计与多水平数据"
                "的标准包；lmerTest 用 Satterthwaite 自由度给出 p 值；emmeans 给出边际均值与事后比较。",
     "examples": [
         "用 lme4 + lmerTest + emmeans 在 sleepstudy 数据上以被试为随机截距与随机斜率，拟合反应时随天数的变化",
         "用 lme4 + lmerTest + emmeans 对我上传的重复测量 csv 拟合混合模型，并做各条件间的两两比较"],
     "manifest": {"r_packages": ["lme4", "lmerTest", "emmeans"]}},
    {"slug": "metafor", "name": "metafor", "version": "v4.8",
     "discipline": "统计与机器学习",
     "summary": "Meta 分析。metafor 是 R 中做 Meta 分析的标准包：固定与随机效应、Meta 回归、"
                "森林图与漏斗图，以及发表偏倚检验。附带 BCG 疫苗试验等经典示例数据。",
     "examples": [
         "用 metafor 对 BCG 疫苗试验做随机效应 Meta 分析并画森林图",
         "用 metafor 合并我上传表格里的效应量，用漏斗图与 Egger 检验检查发表偏倚"],
     "manifest": {"r_packages": ["metafor"]}},
    {"slug": "bnlearn", "name": "bnlearn / gRain / pcalg", "version": "v5.2 / v1.4 / v2.7",
     "discipline": "统计与机器学习",
     "summary": "贝叶斯网络：结构学习、精确推断与因果发现。常用于从观测数据学出 DAG，再对它做查询。"
                "bnlearn 含约束型与评分型结构学习，附 asia、alarm、insurance 等基准数据；"
                "gRain 精确计算条件概率；pcalg 另有应对隐藏混杂的 FCI，以及估计可能因果效应的 IDA。",
     "examples": [
         "用 bnlearn / gRain / pcalg 以爬山法从 asia 数据学习贝叶斯网络，再用 gRain 计算吸烟者患肺癌的概率",
         "用 bnlearn / gRain / pcalg 对我上传的连续变量 csv 跑 PC 算法，画出学到的图",
         "用 bnlearn / gRain / pcalg 对 insurance 数据做 100 次自助抽样并逐次用爬山法学习，保留至少 85% 的结果中出现的边"],
     "manifest": {"r_packages": ["bnlearn", "gRain", "pcalg"]}},
    {"slug": "causalimpact", "name": "CausalImpact / bsts", "version": "v1.4 / v0.9",
     "discipline": "统计与机器学习",
     "summary": "用贝叶斯结构时间序列估计干预效应。由 Google 开发，用来衡量一次投放或政策调整"
                "对某条序列的影响。它用未受干预的对照序列构造反事实，给出效应及其可信区间。"
                "bsts 负责底层建模，也支持在大量候选回归变量下做即时预测（nowcasting）。",
     "examples": [
         "用 CausalImpact / bsts 估计我上传的日销量 csv 中 3 月 1 日开始的活动的效应，以其他地区作对照序列",
         "用 CausalImpact / bsts 估计我上传的门诊周数据里第 30 周的政策调整对就诊量的影响，画出累计效应"],
     "manifest": {"r_packages": ["CausalImpact", "bsts"]}},
    {"slug": "modeltime-fpp3", "name": "modeltime / fpp3 / prophet", "version": "v1.3 / v1.0 / v1.1",
     "discipline": "统计与机器学习",
     "summary": "R 时间序列预测：整洁工作流、fable 模型与 Prophet。"
                "fpp3 是教材 Forecasting: Principles and Practice（第 3 版）的配套包，"
                "一并加载 tsibble、fable、feasts 与书中数据集，如澳大利亚零售与旅游序列。"
                "modeltime 在 tidymodels 流程里拟合 ARIMA、Prophet 与机器学习模型，并在同一留出集上比较。"
                "prophet 适合带节假日与多重季节性的日度业务数据。",
     "examples": [
         "用 modeltime / fpp3 / prophet 对 aus_retail 中维多利亚州食品零售营业额拟合 ETS 与 ARIMA，留出最后两年，比较 RMSE",
         "用 modeltime / fpp3 / prophet 的 Prophet 预测我上传的日访问量 csv 未来 90 天，计入中国法定节假日",
         "用 modeltime / fpp3 / prophet 对 vic_elec 的半小时电力需求做 STL 分解，画出日与周两个季节分量"],
     "manifest": {"r_packages": ["modeltime", "fable", "tsibble", "feasts", "prophet"]}},
    {"slug": "efatools", "name": "EFAtools / psychTools / irrCAC / lavaanPlot",
     "version": "v1.1 / v2.6 / v1.4 / v0.8", "discipline": "统计与机器学习",
     "summary": "因子分析工具、评分者一致性与结构方程路径图。"
                "EFAtools 用平行分析、Hull 法等准则决定保留几个因子，并能复现 SPSS 或 psych 的结果。"
                "psychTools 收有 psych 的示例数据集，如 bfi。irrCAC 计算 Gwet AC1、Fleiss kappa 与 "
                "Krippendorff alpha，lavaanPlot 为 lavaan 模型画路径图；psych 与 lavaan 也已装好。",
     "examples": [
         "用 EFAtools / psychTools / irrCAC / lavaanPlot 对我上传的问卷条目做平行分析，再做斜交旋转的探索性因子分析，给出载荷表",
         "用 EFAtools / psychTools / irrCAC / lavaanPlot 计算我上传的编码表中三位评分者的 Gwet AC1 与 Fleiss kappa",
         "用 EFAtools / psychTools / irrCAC / lavaanPlot 在 bfi 数据上拟合五因子的 lavaan 验证性因子分析，画出带标准化载荷的路径图"],
     "manifest": {"r_packages": ["EFAtools", "psychTools", "irrCAC", "lavaanPlot"]}},
    {"slug": "missranger", "name": "missRanger / miceadds", "version": "v2.6 / v3.20",
     "discipline": "统计与机器学习",
     "summary": "缺失值插补：随机森林插补与 mice 扩展。"
                "missRanger 用链式随机森林插补数值与分类混合的数据，可选预测均值匹配，是 missForest 的快速替代。"
                "miceadds 为 mice 补充多层插补、更多合并函数与嵌套插补工具；mice 本身已装。",
     "examples": [
         "用 missRanger / miceadds 以随机森林插补我上传的临床数据表中的缺失值，对比插补值与观测值的分布",
         "用 missRanger / miceadds 对我上传的调查数据做 20 次多重插补，并在各插补数据集上合并 Logistic 回归结果"],
     "manifest": {"r_packages": ["missRanger", "miceadds"]}},
    {"slug": "doe-base", "name": "DoE.base / FrF2 / rsm / qcc",
     "version": "v1.2 / v2.3 / v2.10 / v2.7", "discipline": "统计与机器学习",
     "summary": "试验设计、响应面与质量控制图。"
                "FrF2 生成两水平部分因子设计与 Plackett-Burman 设计并分析效应，"
                "DoE.base 覆盖全因子设计与正交表，AlgDesign 寻找 D 最优设计。"
                "rsm 处理中心复合与 Box-Behnken 设计、二阶模型拟合与最速上升。"
                "qcc 绘制 Shewhart、CUSUM 与 EWMA 控制图，并计算过程能力。",
     "examples": [
         "用 DoE.base / FrF2 / rsm / qcc 为 6 个两水平因子设计一个 16 次试验的部分因子设计，列出别名结构",
         "用 DoE.base / FrF2 / rsm / qcc 对我上传的中心复合设计结果拟合二阶响应面，找出最优点",
         "用 DoE.base / FrF2 / rsm / qcc 为我上传的测量数据画 X-bar 与 R 控制图，按规格限 9.8 到 10.2 计算 Cpk"],
     "manifest": {"r_packages": ["DoE.base", "FrF2", "rsm", "qcc"]}},
    {"slug": "brms", "name": "brms + rstan", "version": "v2.23", "discipline": "统计与机器学习",
     "summary": "Stan 后端的贝叶斯回归。brms 把 lme4 风格的公式转成 Stan 模型，"
                "覆盖混合、非线性、有序与分布回归。每个模型采样前要先编译成 C++，需要稍等。"
                "可以用已装好的 CmdStan 作后端。",
     "examples": [
         "用 brms + rstan 对我上传的重复测量数据拟合带随机截距的贝叶斯混合模型，报告固定效应的后验区间",
         "用 brms + rstan 拟合有序 logistic 回归预测我上传量表数据的等级，画出各阈值的后验分布"],
     "manifest": {"r_packages": ["brms", "rstan"]}},
    {"slug": "rstanarm", "name": "rstanarm / tidybayes / projpred / shinystan",
     "version": "v2.32 / v3.0 / v2.11 / v2.7", "discipline": "统计与机器学习",
     "summary": "预编译贝叶斯回归、整洁后验抽样与后验诊断。"
                "rstanarm 用已预编译的 Stan 代码拟合常见回归模型，无需等待编译。"
                "tidybayes 把后验抽样整理成便于绘图的整洁数据框，projpred 用投影法做变量选择，"
                "shinystan 打开交互式诊断。ggmcmc 与 MCMCvis 补充更多诊断图。",
     "examples": [
         "用 rstanarm / tidybayes / projpred / shinystan 拟合贝叶斯线性模型，用 tidybayes 画出各系数的后验密度",
         "用 rstanarm / tidybayes / projpred / shinystan 的 projpred 对我上传数据的 30 个预测变量做投影变量选择"],
     "manifest": {"r_packages": ["rstanarm", "tidybayes", "projpred", "shinystan"]}},
    {"slug": "bart", "name": "BART / bartMachine / BAS", "version": "v2.9 / v1.4 / v2.0",
     "discipline": "统计与机器学习",
     "summary": "贝叶斯加性回归树与贝叶斯模型平均。"
                "BART 用许多小树之和建模并给出不确定性区间，常用于非线性效应与因果效应估计。"
                "bartMachine 基于 Java，加载前要先设定内存。BAS 为线性模型与广义线性模型做贝叶斯变量选择与模型平均。",
     "examples": [
         "用 BART / bartMachine / BAS 对我上传的观测数据估计某处理的因果效应，画出个体效应的后验区间",
         "用 BART / bartMachine / BAS 的 BAS 从 50 个候选变量做贝叶斯模型平均，报告后验纳入概率最高的十个变量"],
     "manifest": {"r_packages": ["BART", "bartMachine", "BAS"]}},
    {"slug": "nimble", "name": "NIMBLE / R2jags / runjags / MCMCglmm",
     "version": "v1.4 / v0.8 / v2.2 / v2.36", "discipline": "统计与机器学习",
     "summary": "BUGS 语言分层模型（NIMBLE 与 JAGS），另有 MCMCglmm。"
                "NIMBLE 把 BUGS 风格的模型编译成 C++，可选自我编写采样器，常见于生态学与标记重捕研究。"
                "R2jags 与 runjags 调用已安装的 JAGS 运行模型。MCMCglmm 拟合多响应与系谱混合模型，常用于数量遗传学。",
     "examples": [
         "用 NIMBLE / R2jags / runjags / MCMCglmm 用 NIMBLE 写一个捕获-重捕获模型，估计各站点的检出概率",
         "用 NIMBLE / R2jags / runjags / MCMCglmm 的 MCMCglmm 对我上传的系谱数据估计性状的遗传力"],
     "manifest": {"r_packages": ["nimble", "R2jags", "runjags", "MCMCglmm"]}},
    {"slug": "gamlss", "name": "gamlss / gamm4 / gratia / mboost",
     "version": "v5.5 / v0.3 / v0.11 / v2.9", "discipline": "统计与机器学习",
     "summary": "分布回归、广义可加混合模型、GAM 绘图与基于模型的提升。"
                "gamlss 同时为响应变量的均值、离散度与形状建模，常用于生长曲线与参考值曲线。"
                "gamm4 拟合带随机效应的 GAM，gratia 用 ggplot2 绘制 mgcv 结果，"
                "mboost 用逐分量提升拟合模型。mgcv 本身随 R 自带。",
     "manifest": {"r_packages": ["gamlss", "gamm4", "gratia", "mboost"]}},
    {"slug": "dharma", "name": "DHARMa / easystats", "version": "v0.5 / v0.7",
     "discipline": "统计与机器学习",
     "summary": "混合模型残差诊断，另有模型性能、效应量与报告。"
                "DHARMa 为广义线性模型与混合模型模拟标准化残差，再检验过度离散、零膨胀与拟合不足。"
                "easystats 包含 performance、parameters、effectsize 与 report：模型检查、整洁的系数表、"
                "效应量与结果的文字摘要。",
     "manifest": {"r_packages": ["DHARMa", "easystats"]}},
    {"slug": "sensemakr", "name": "sensemakr / rbounds", "version": "v0.1 / v2.2",
     "discipline": "统计与机器学习",
     "summary": "未观测混杂的敏感性分析。"
                "sensemakr 回答一个问题：未观测混杂要多强，才能推翻一个回归估计。"
                "它给出稳健值，以已观测协变量作参照，并画等高线图。rbounds 为匹配设计计算 Rosenbaum 界。",
     "manifest": {"r_packages": ["sensemakr", "rbounds"]}},
    {"slug": "rmgarch", "name": "rmgarch / changepoint", "version": "v1.4 / v2.3",
     "discipline": "统计与机器学习",
     "summary": "多元 GARCH 与变点检测。"
                "rmgarch 拟合 DCC、GO-GARCH 与 copula-GARCH，估计资产收益之间随时间变化的相关性，"
                "单变量部分基于 rugarch。changepoint 用 PELT、二分分割与分段邻域法检测均值与方差的突变。",
     "manifest": {"r_packages": ["rmgarch", "changepoint"]}},
    {"slug": "tidymodels-ext", "name": "stacks / finetune / tidyclust / themis",
     "version": "v1.1 / v1.3 / v0.3 / v1.1", "discipline": "统计与机器学习",
     "summary": "tidymodels 扩展：模型集成、调参、聚类与类别不平衡。"
                "补齐同样已装的 tidymodels。stacks 把调参候选组合成一个集成模型，finetune 以竞速与模拟退火"
                "缩短调参时间，tidyclust 让 k-means 与层次聚类用同一套语法，themis 为 recipes 加上 SMOTE 等重采样步骤。"
                "另装有 bonsai（LightGBM 与 CatBoost 引擎）、censored（生存模型）、agua（H2O）与 textrecipes（文本特征）。",
     "manifest": {"r_packages": ["stacks", "finetune", "tidyclust", "themis"]}},
    {"slug": "kknn", "name": "kknn / naivebayes / klaR / kohonen", "version": "v1.4 / v1.0 / v1.7 / v3.0",
     "discipline": "统计与机器学习",
     "summary": "经典分类器与映射：加权 kNN、朴素贝叶斯、RDA 与 SOM。"
                "kknn 是 tidymodels 里近邻模型的默认引擎。klaR 另有正则化判别分析与分区图，"
                "kohonen 训练自组织映射，含监督与多层变体。另装有分位数回归森林 quantregForest 与常用评估指标 MLmetrics。",
     "manifest": {"r_packages": ["kknn", "naivebayes", "klaR", "kohonen"]}},
    {"slug": "dalex", "name": "DALEXtra / modelStudio / pdp / fairmodels",
     "version": "v2.3 / v3.1 / v0.8 / v1.2", "discipline": "统计与机器学习",
     "summary": "模型解释、部分依赖、交互面板与公平性检查。"
                "把同样已装的 DALEX 扩展到 tidymodels、mlr3、H2O 与 Python scikit-learn 的模型。"
                "pdp 计算部分依赖与 ICE 曲线；modelStudio 把特征重要性、分解图与部分依赖放进一份交互式 HTML 报告；"
                "fairmodels 检查分类器在各群体间的公平性，并比较缓解方法。",
     "manifest": {"r_packages": ["DALEXtra", "modelStudio", "pdp", "fairmodels"]}},
    {"slug": "torch-r", "name": "torch (R) / luz / tabnet", "version": "v0.17.0 / v0.5 / v0.9",
     "discipline": "统计与机器学习",
     "summary": "基于 libtorch 的 R 深度学习，含训练循环与 TabNet。"
                "torch 在 R 里直接提供 PyTorch 式的张量、自动求导与神经网络模块，不经过 Python。"
                "luz 补上类似 Keras 的训练循环，带指标与回调；tabnet 用基于注意力的模型拟合表格数据，"
                "也可经 tidymodels 调用。已带 CPU 版 libtorch；R torch 与 Python torch 不能在同一个 R 会话里加载。",
     "manifest": {"r_packages": ["torch", "luz", "tabnet"]}},
    {"slug": "synthpop", "name": "synthpop", "version": "v1.9", "discipline": "统计与机器学习",
     "summary": "为保密微观数据生成合成版本。"
                "synthpop 逐个变量合成，默认用分类与回归树，合成文件保留变量之间的关系。"
                "它出自英国纵向研究的合成数据项目，常用于共享保密的调查与普查微观数据。"
                "效用指标比较合成数据与原始数据，也可在两者上拟合同一模型并对照结果。",
     "manifest": {"r_packages": ["synthpop"]}},
    {"slug": "recommenderlab", "name": "recommenderlab", "version": "v1.1",
     "discipline": "统计与机器学习",
     "summary": "R 推荐系统：协同过滤与评估。"
                "recommenderlab 把基于用户与基于物品的协同过滤、SVD、热门度与关联规则推荐器放在同一套接口下。"
                "评估框架负责切分数据，以精确率与召回率评价 Top-N 列表，以 RMSE 评价评分预测。"
                "包内自带 MovieLense、Jester5k 与 MSWeb 数据集。",
     "manifest": {"r_packages": ["recommenderlab"]}},
    {"slug": "extremes", "name": "extRemes / evd / copula / VineCopula",
     "version": "v2.2 / v2.3 / v1.1 / v2.6", "discipline": "统计与机器学习",
     "summary": "R 极值分析与 Copula 模型。"
                "extRemes 拟合 GEV、广义 Pareto 与点过程模型，可加入协变量刻画非平稳气候，"
                "并给出带置信区间的重现水平。evd 补充二元极值，同样已装的 ismev 配合 Coles 的极值教材。"
                "copula 提供椭圆族与阿基米德族 Copula 及拟合优度检验，VineCopula 做藤 Copula 的结构选择与拟合。",
     "manifest": {"r_packages": ["extRemes", "evd", "copula", "VineCopula"]}},
    {"slug": "refund", "name": "refund", "version": "v0.1", "discipline": "统计与机器学习",
     "summary": "R 函数型数据回归。"
                "refund 拟合以函数为预测变量或响应变量的惩罚回归：标量对函数、函数对标量与函数对函数模型，"
                "基于 mgcv。也能对稀疏或稠密曲线做函数型主成分分析。常用于生物统计，"
                "例如加速度计或影像廓线数据，包内带 DTI 纤维束廓线等示例数据。",
     "manifest": {"r_packages": ["refund"]}},
    {"slug": "targets-renv", "name": "targets / renv", "version": "v1.12 / v1.3",
     "discipline": "统计与机器学习",
     "summary": "可复现的 R 流水线与项目级包环境。"
                "targets 记录分析的每一步及其依赖，重跑时只重建代码或数据有变化的步骤，并能把流水线画成依赖图。"
                "renv 把项目所用包的确切版本写进锁文件，合作者可据此重建同样的包库。按锁文件还原时要联网安装包。",
     "manifest": {"r_packages": ["targets", "renv"]}},
    {"slug": "learnr", "name": "learnr / swirl", "version": "v0.11 / v2.4",
     "discipline": "统计与机器学习",
     "summary": "交互式 R 教程与课程。"
                "learnr 把 R Markdown 文件做成交互式教程，含可运行的代码练习、提示、参考答案与测验，"
                "常用于统计课程。swirl 在控制台里一步步教 R。learnr 教程以 Shiny 应用运行，"
                "在云桌面的浏览器里打开。",
     "manifest": {"r_packages": ["learnr", "swirl"]}},
    {"slug": "openair", "name": "openair / SPEI / climdex.pcic",
     "version": "v3.1 / v1.8 / v1.2", "discipline": "地球与环境",
     "summary": "空气质量分析、干旱指数与极端气候指数。"
                "openair 是空气质量数据分析的常用工具：风玫瑰图、极坐标图、时间变化图与 Theil-Sen 趋势。"
                "SPEI 计算任意时间尺度的 SPI 与 SPEI 干旱指数，climdex.pcic 计算 ETCCDI 的 27 个核心极端气候指数。"
                "SPI 可直接用内置的 CRU TS 降水计算，SPEI 可由其气温推算蒸散。",
     "examples": [
         "用 openair / SPEI / climdex.pcic 根据我上传的逐时监测数据，画 PM2.5 随风速风向变化的极坐标图",
         "用 openair / SPEI / climdex.pcic 从内置 CRU TS 数据计算华北平原 1980–2024 年的 SPEI-3 与 SPEI-12，并画时间序列",
         "用 openair / SPEI / climdex.pcic 从我上传的逐日站点数据计算 TX90p、Rx5day 等 ETCCDI 极端气候指数"],
     "manifest": {"r_packages": ["openair", "SPEI", "climdex.pcic"]}},
    {"slug": "fixest", "name": "fixest / did / HonestDiD / rdrobust",
     "version": "v0.14 / v2.5 / v0.2 / v4.0", "discipline": "社会科学与经济",
     "summary": "高维固定效应、多期双重差分、平行趋势敏感性与断点回归。"
                "fixest 快速估计高维固定效应回归，带聚类标准误与事件研究图。did 实现交错实施情形下的 "
                "Callaway-Sant'Anna 估计，HonestDiD 检验结果对平行趋势被违背的稳健性，rdrobust 做断点回归。"
                "另有 did2s、didimputation 与 bacondecomp，结果可用 modelsummary 直接出论文表格。",
     "examples": [
         "用 fixest / did / HonestDiD / rdrobust 对我上传的省份面板跑双向固定效应模型，标准误聚类到省份，用 modelsummary 出三线表",
         "用 fixest / did / HonestDiD / rdrobust 里的 did 包对我上传的交错实施政策面板做 Callaway-Sant'Anna 估计，并画事件研究图",
         "用 fixest / did / HonestDiD / rdrobust 里的 HonestDiD 对事件研究结果做平行趋势敏感性分析"],
     "manifest": {"r_packages": ["fixest", "did", "HonestDiD", "rdrobust"]}},
    {"slug": "lavaan", "name": "lavaan / blavaan / psych", "version": "v0.7 / v0.6 / v2.6",
     "discipline": "社会科学与经济",
     "summary": "结构方程、贝叶斯 SEM 与心理测量。"
                "lavaan 是 R 里做验证性因子分析、结构方程、增长模型与多组不变性的常用免费工具，语法接近 Mplus。"
                "semTools 补充测量不变性检验与信度指标。blavaan 用贝叶斯方法拟合同样的模型，"
                "psych 负责 alpha、omega 与探索性因子分析。",
     "examples": [
         "用 lavaan / blavaan / psych 对 HolzingerSwineford1939 数据拟合三因子验证性因子分析，报告 CFI、TLI、RMSEA 与 SRMR",
         "用 lavaan / blavaan / psych 检验我上传的问卷在性别间的形态、弱与强测量不变性",
         "用 lavaan / blavaan / psych 算出我上传的李克特问卷各分量表的 Cronbach's alpha 与 McDonald's omega"],
     "manifest": {"r_packages": ["lavaan", "blavaan", "psych"]}},
    {"slug": "mirt", "name": "mirt / TAM / GDINA / equate", "version": "v1.47 / v4.3 / v2.13 / v2.0",
     "discipline": "社会科学与经济",
     "summary": "项目反应理论、认知诊断模型与测验等值。"
                "mirt 拟合单维与多维 IRT 模型并检验项目功能差异（DIF）。TAM 常用于大规模测评中的 Rasch 模型，"
                "另有 eRm。GDINA 与 CDM 拟合认知诊断模型，equate 做不同测验版本间的分数等值。",
     "examples": [
         "用 mirt / TAM / GDINA / equate 对 LSAT7 数据拟合 2PL 模型，报告各题区分度与难度，并画项目信息曲线",
         "用 mirt / TAM / GDINA / equate 对我上传的 0/1 作答矩阵逐题检验性别 DIF"],
     "manifest": {"r_packages": ["mirt", "TAM", "GDINA", "equate"]}},
    {"slug": "pwt10", "name": "pwt10 / maddison / vdemdata / wpp2024",
     "version": "v10.1 / v0.2 / v16.0 / v1.1", "discipline": "社会科学与经济",
     "summary": "数据包：宾大世界表、Maddison 历史 GDP、V-Dem 与 WPP 2024。"
                "增长与政治经济学研究常用的离线数据。宾大世界表 10.01 按国家与年份给出实际 GDP、资本、就业、"
                "人力资本与 TFP。Maddison 2018 把人均 GDP 上溯数百年，V-Dem 给出细分的民主指标。",
     "examples": [
         "用 pwt10 / maddison / vdemdata / wpp2024 的宾大世界表数据对中国做增长核算，把增长拆成资本、劳动、人力资本与 TFP 的贡献",
         "用 pwt10 / maddison / vdemdata / wpp2024 画出中国、印度、巴西 1900 年以来的 V-Dem 自由民主指数",
         "用 pwt10 / maddison / vdemdata / wpp2024 里的 Maddison 数据比较英国、中国、印度 1500 年以来的人均 GDP"],
     "manifest": {"r_packages": ["pwt10", "maddison", "vdemdata", "wpp2024"]}},
    {"slug": "quanteda", "name": "quanteda / stm / seededlda / keyATM",
     "version": "v4.5 / v1.3 / v1.4 / v0.5", "discipline": "社会科学与经济",
     "summary": "文本即数据：语料管理、词典法与结构主题模型。"
                "quanteda 是政治学与传播学文本即数据研究常用的 R 工具组，覆盖分词、文档特征矩阵、词典、"
                "关键词与文本标度。stm 拟合带文档协变量的结构主题模型。seededlda 与 keyATM 用种子词引导主题。",
     "examples": [
         "用 quanteda / stm / seededlda / keyATM 自带的总统就职演说语料，以关键词检验比较奥巴马与特朗普就职演说的关键词",
         "用 quanteda / stm / seededlda / keyATM 对我上传的新闻 csv 拟合结构主题模型，以发表年份作协变量，展示各主题占比随时间的变化"],
     "manifest": {"r_packages": ["quanteda", "stm", "seededlda", "keyATM"]}},
    {"slug": "modelsummary", "name": "modelsummary / stargazer / texreg",
     "version": "v2.6 / v5.2 / v1.40", "discipline": "社会科学与经济",
     "summary": "回归结果出表，导出 Word、LaTeX 与 HTML。"
                "modelsummary 从包括 fixest 在内的大多数模型生成回归表与描述统计表，"
                "输出 Word、LaTeX、HTML 与 Markdown。stargazer 与 texreg 是更早的替代，常见于已有的复现代码。",
     "manifest": {"r_packages": ["modelsummary", "stargazer", "texreg"]}},
    {"slug": "aer", "name": "AER / plm / vars / rugarch", "version": "v1.2 / v2.6 / v1.6 / v1.5",
     "discipline": "社会科学与经济",
     "summary": "应用计量、面板数据、VAR 与 GARCH 模型。"
                "AER 带《Applied Econometrics with R》一书的数据集，并含工具变量回归 ivreg。"
                "plm 估计固定效应与随机效应面板模型及常用设定检验。vars 拟合 VAR 与 SVAR 并给出脉冲响应，"
                "rugarch 拟合单变量 GARCH 模型。",
     "manifest": {"r_packages": ["AER", "plm", "vars", "rugarch"]}},
    {"slug": "apollo", "name": "apollo / mlogit / sampleSelection", "version": "v0.3 / v2.0 / v1.2",
     "discipline": "社会科学与经济",
     "summary": "离散选择与样本选择模型。"
                "apollo 出自利兹大学选择建模团队，估计多项、嵌套、混合与潜在类别 logit 以及混合选择模型。"
                "mlogit 适合常规 logit，更轻便。sampleSelection 拟合 Heckman 式样本选择模型。",
     "manifest": {"r_packages": ["apollo", "mlogit", "sampleSelection"]}},
    {"slug": "dea", "name": "deaR / Benchmarking / sfaR", "version": "v1.5 / v0.33 / v1.0",
     "discipline": "社会科学与经济",
     "summary": "数据包络分析与随机前沿效率分析。"
                "deaR 覆盖常用 DEA 模型，包括 CCR、BCC、松弛测度与 Malmquist 生产率指数，"
                "Benchmarking 是另一种选择。sfaR 估计随机前沿模型，另有 frontier 包。"
                "常用于企业、医院、银行与地区的效率研究。",
     "manifest": {"r_packages": ["deaR", "Benchmarking", "sfaR"]}},
    {"slug": "qca", "name": "QCA / SetMethods", "version": "v3.25 / v4.1",
     "discipline": "社会科学与经济",
     "summary": "定性比较分析：清晰集与模糊集 QCA。"
                "QCA 对清晰集、多值集与模糊集数据构建真值表并做布尔最小化，也负责原始变量的校准。"
                "SetMethods 补充集合论结果的稳健性检验、聚类诊断与作图。",
     "manifest": {"r_packages": ["QCA", "SetMethods"]}},
    {"slug": "seminr", "name": "seminr / cSEM", "version": "v2.5 / v0.7",
     "discipline": "社会科学与经济",
     "summary": "偏最小二乘结构方程（PLS-SEM）。"
                "seminr 估计 PLS-SEM，给出 bootstrap 路径系数以及信度与效度报告，"
                "可替代常用的 SmartPLS 而无需付费。cSEM 另含一致性 PLS 等基于合成变量的估计方法。",
     "manifest": {"r_packages": ["seminr", "cSEM"]}},
    {"slug": "psychonetrics", "name": "psychonetrics / bootnet / bruceR / jmv",
     "version": "v0.17 / v1.9 / v2026.1 / v2.8", "discipline": "社会科学与经济",
     "summary": "心理网络分析与 jamovi 分析引擎。"
                "bootnet 估计症状网络等心理网络，并用 bootstrap 检验其准确性与稳定性。"
                "psychonetrics 用 SEM 式检验拟合与比较网络模型。bruceR 把心理学常用统计封装成整洁的输出，"
                "jmv 在 R 里调用 jamovi 的分析。",
     "manifest": {"r_packages": ["psychonetrics", "bootnet", "bruceR", "jmv"]}},
    {"slug": "statnet", "name": "statnet / RSiena / btergm", "version": "v2019.6 / v1.6 / v1.11",
     "discipline": "社会科学与经济",
     "summary": "指数随机图、随机行动者模型与时序网络。"
                "statnet 汇集 ergm、network 与 sna，用于指数随机图模型与描述性网络分析。"
                "RSiena 对网络面板数据拟合随机行动者模型。btergm 估计时序 ERGM，并给出 bootstrap 区间。",
     "manifest": {"r_packages": ["statnet", "RSiena", "btergm"]}},
    {"slug": "survey", "name": "survey / sampling", "version": "v4.5 / v2.11",
     "discipline": "社会科学与经济",
     "summary": "复杂抽样调查的加权估计与抽样设计。"
                "survey 是 R 里按抽样设计估计的常用包，处理分层、整群与权重（含重复权重），"
                "并能拟合加权回归模型。sampling 按多种设计抽样并校准权重。",
     "manifest": {"r_packages": ["survey", "sampling"]}},
    {"slug": "demography", "name": "demography / MortalityLaws / bayesPop",
     "version": "v2.0 / v2.2 / v12.0", "discipline": "社会科学与经济",
     "summary": "人口学：生命表、死亡率模型与人口预测。"
                "demography 构建生命表，拟合 Lee-Carter 与函数型死亡率模型。"
                "MortalityLaws 拟合 Gompertz、Heligman-Pollard 等参数死亡率模型。"
                "bayesPop 用联合国人口预测所用的方法做概率人口预测。",
     "manifest": {"r_packages": ["demography", "MortalityLaws", "bayesPop"]}},
    {"slug": "wdi", "name": "WDI / eurostat / rsdmx / OECD", "version": "v2.8 / v4.0 / v0.6 / v0.2",
     "discipline": "社会科学与经济",
     "summary": "R 的公开数据接口：世界银行、欧盟局、SDMX 与 OECD。"
                "WDI 与 wbstats 按指标代码、国家与年份查询世界银行数据。"
                "eurostat 读取欧盟局数据表，rsdmx 与 OECD 读取 OECD、IMF 等 SDMX 数据源。都在运行时联网取数。",
     "manifest": {"r_packages": ["WDI", "eurostat", "rsdmx", "OECD"]}},
    {"slug": "jiebar", "name": "jiebaR / udpipe / text2vec", "version": "v0.11 / v0.8 / v0.6",
     "discipline": "社会科学与经济",
     "summary": "中文分词、依存句法与词向量。"
                "jiebaR 做中文分词，支持用户词典、关键词提取与词性标注。"
                "udpipe 用简体中文、古汉语、英语与日语的 UD 模型离线分词、标注并做依存句法分析。"
                "text2vec 训练 GloVe 词向量并构建文档词项矩阵。",
     "manifest": {"r_packages": ["jiebaR", "udpipe", "text2vec"]}},
    {"slug": "survival", "name": "survival + survminer", "version": "v3.8 / v0.5",
     "discipline": "医学与临床研究",
     "summary": "生存分析与 KM 曲线绘制。"
                "survival 提供 Kaplan-Meier 估计、log-rank 检验与 Cox 模型，R 里多数生存分析包都基于它。"
                "survminer 画出版风格的生存曲线，可附风险表与 P 值，还能画风险比森林图与比例风险诊断图。",
     "examples": [
         "用 survival + survminer 对 survival 自带的 lung 数据按性别画 Kaplan-Meier 曲线，附风险表与 log-rank P 值",
         "用 survival + survminer 对我上传的随访数据拟合 Cox 模型，检验比例风险假设，并画风险比森林图",
         "用 survival + survminer 比较 survival 自带 colon 数据三个治疗组的总生存，报告各组中位生存时间"],
     "manifest": {"r_packages": ["survival", "survminer"]}},
    {"slug": "gtsummary", "name": "gtsummary + tableone", "version": "v2.3",
     "discipline": "医学与临床研究",
     "summary": "临床基线表与回归结果表。"
                "gtsummary 把数据与模型结果排成带 P 值的规范表格，可经 flextable 导出为 Word。"
                "tableone 生成经典的 Table 1，可附标准化均数差，常用于匹配后的平衡检查。",
     "examples": [
         "用 gtsummary + tableone 以 gtsummary 自带的 trial 数据按治疗组生成基线表，带 P 值，并导出为 Word",
         "用 gtsummary + tableone 把我上传数据的单因素与多因素 logistic 回归结果并排放进一张表"],
     "manifest": {"r_packages": ["gtsummary", "tableone"]}},
    {"slug": "meta", "name": "meta / netmeta / dmetar", "version": "v8.5 / v3.7 / v0.1",
     "discipline": "医学与临床研究",
     "summary": "Meta 分析与网状 Meta 分析，含森林图与漏斗图。"
                "meta 合并二分类、连续与风险比结局，支持亚组分析与 Meta 回归。"
                "netmeta 做频率学派网状 Meta 分析，输出联赛表与治疗排序。"
                "dmetar 是《Doing Meta-Analysis in R》一书的配套包。",
     "examples": [
         "用 meta / netmeta / dmetar 对我上传表格里的二分类计数做随机效应 Meta 分析，画森林图",
         "用 meta / netmeta / dmetar 为我上传的 Meta 分析数据画漏斗图，并做 Egger 检验",
         "用 meta / netmeta / dmetar 对 netmeta 自带的 Senn2013 糖尿病数据做网状 Meta 分析，按 P-score 给各治疗排序"],
     "manifest": {"r_packages": ["meta", "netmeta", "dmetar"]}},
    {"slug": "matchit", "name": "MatchIt / WeightIt / cobalt", "version": "v4.8 / v2.0 / v5.0",
     "discipline": "医学与临床研究",
     "summary": "倾向评分匹配与加权，含平衡性诊断。"
                "MatchIt 支持最近邻、最优、完全与精确匹配等方法。WeightIt 为 IPTW 等加权方法估计权重，"
                "cobalt 对两者统一报告平衡性并画 love plot。三者常配合用于观察性研究的因果比较。",
     "examples": [
         "用 MatchIt / WeightIt / cobalt 对 lalonde 数据做 1:1 最近邻倾向评分匹配，用 love plot 检查平衡性",
         "用 MatchIt / WeightIt / cobalt 对我上传的队列做逆概率加权（IPTW），报告加权前后的标准化均数差"],
     "manifest": {"r_packages": ["MatchIt", "WeightIt", "cobalt"]}},
    {"slug": "twosamplemr", "name": "TwoSampleMR / MendelianRandomization / coloc",
     "version": "v0.7 / v0.10 / v5.2", "discipline": "医学与临床研究",
     "summary": "两样本孟德尔随机化与共定位分析。"
                "另装有 MR-PRESSO、RadialMR、MVMR 与 mr.raps，用于敏感性分析与多变量 MR；"
                "susieR 与 hyprcoloc 用于精细定位与多性状共定位。clumping 可借内置的 1000 Genomes LD 参考离线完成。"
                "从 OpenGWAS 获取汇总数据需自备令牌。",
     "examples": [
         "用 TwoSampleMR / MendelianRandomization / coloc 对 MendelianRandomization 自带的 LDL-C 与冠心病示例数据做 IVW、MR-Egger 与加权中位数分析",
         "用 TwoSampleMR / MendelianRandomization / coloc 对我上传的暴露与结局 GWAS 汇总数据做两样本 MR，以 1000 Genomes 东亚人群参考在本地做 clumping",
         "用 TwoSampleMR / MendelianRandomization / coloc 对我上传的 GWAS 与 eQTL 汇总数据在一个位点上做共定位分析"],
     "manifest": {"r_packages": ["TwoSampleMR", "MendelianRandomization", "coloc"]}},
    {"slug": "riskregression", "name": "riskRegression / timeROC / dcurves",
     "version": "v2026.03 / v0.4 / v0.5", "discipline": "医学与临床研究",
     "summary": "临床预测模型评价：时间依赖 ROC、校准与决策曲线。"
                "riskRegression 用时间依赖 AUC、Brier 评分与校准评价 Cox 与竞争风险模型。"
                "timeROC 画时间依赖 ROC 曲线，dcurves 画决策曲线。列线图（rms）与 NRI、IDI 相关的包也已装好。",
     "examples": [
         "用 riskRegression / timeROC / dcurves 评价我上传队列上的 Cox 模型，给出 3 年与 5 年的时间依赖 AUC 与校准图",
         "用 riskRegression / timeROC / dcurves 对 dcurves 自带的 df_binary 数据画决策曲线，把标志物模型与全部治疗、全不治疗两种策略对比"],
     "manifest": {"r_packages": ["riskRegression", "timeROC", "dcurves"]}},
    {"slug": "cmprsk", "name": "cmprsk / flexsurv / JMbayes2", "version": "v2.2 / v2.3 / v0.6",
     "discipline": "医学与临床研究",
     "summary": "竞争风险、参数生存模型与联合模型。"
                "cmprsk 拟合 Fine-Gray 模型并画累积发生率曲线。flexsurv 拟合 Weibull、广义伽马与样条模型，"
                "常用于卫生技术评估中的生存外推。JMbayes2 用贝叶斯联合模型把纵向指标与事件风险关联起来，"
                "在 CPU 上耗时较长。",
     "manifest": {"r_packages": ["cmprsk", "flexsurv", "JMbayes2"]}},
    {"slug": "comparegroups", "name": "compareGroups / table1 / finalfit", "version": "v4.10 / v1.5 / v1.1",
     "discipline": "医学与临床研究",
     "summary": "临床论文基线表与描述统计表。"
                "compareGroups 按组生成描述统计表，可导出为 Word、Excel 或 LaTeX。"
                "table1 输出经典 Table 1 样式的 HTML 表格。finalfit 把描述统计与回归结果合成一张表。",
     "manifest": {"r_packages": ["compareGroups", "table1", "finalfit"]}},
    {"slug": "gsdesign", "name": "gsDesign / rpact / pwr", "version": "v3.11 / v4.4 / v1.3",
     "discipline": "医学与临床研究",
     "summary": "临床试验样本量、把握度与成组序贯设计。"
                "gsDesign 与 rpact 用于成组序贯与适应性试验设计，支持 O'Brien-Fleming 等 alpha 消耗边界。"
                "pwr 计算常用检验的把握度。另装有用于生物等效性的 PowerTOST 与生成随机化列表的 blockrand。",
     "manifest": {"r_packages": ["gsDesign", "rpact", "pwr"]}},
    {"slug": "nlmixr2", "name": "nlmixr2 / rxode2 / mrgsolve / PKNCA",
     "version": "v7.0 / v5.1 / v2.0 / v0.12", "discipline": "医学与临床研究",
     "summary": "群体药动学/药效学建模、ODE 仿真与非房室分析。"
                "nlmixr2 以 FOCEI 与 SAEM 拟合群体 PK/PD 模型，是 NONMEM 的开源替代。"
                "xpose 与 vpc 绘制拟合优度图与可视化预测检验，PopED 优化采样设计。"
                "mrgsolve 自带一组现成的 PK 模型。",
     "manifest": {"r_packages": ["nlmixr2", "rxode2", "mrgsolve", "PKNCA"]}},
    {"slug": "epir", "name": "epiR / EpiEstim / EpiModel / surveillance",
     "version": "v2.0 / v2.2 / v2.6 / v1.26", "discipline": "医学与临床研究",
     "summary": "流行病学指标、Rt 估计与传染病动力学模型。"
                "epiR 从四格表计算 RR、OR 与归因分数，也能算样本量与诊断准确度。"
                "EpiEstim 与 EpiNow2 估计时变再生数，EpiModel 仿真仓室与网络传播模型，"
                "surveillance 运行 Farrington 等暴发探测算法。EpiNow2 用 Stan 拟合，在 CPU 上耗时较长。",
     "manifest": {"r_packages": ["epiR", "EpiEstim", "EpiModel", "surveillance"]}},
    {"slug": "inla", "name": "INLA / CARBayes", "version": "v26.08 / v6.1",
     "discipline": "医学与临床研究",
     "summary": "空间与时空贝叶斯模型，用于疾病地图。"
                "INLA 不经 MCMC 即可快速拟合 BYM2 等空间与时空模型，CARBayes 用 MCMC 拟合条件自回归模型。"
                "SpatialEpi 与 DCluster 补充期望数、标化发病比与聚集性探测，tmap 用于绘制地图。",
     "manifest": {"r_packages": ["INLA", "CARBayes"]}},
    {"slug": "heemod", "name": "heemod / hesim / BCEA", "version": "v1.1 / v0.5 / v2.4",
     "discipline": "医学与临床研究",
     "summary": "卫生经济学：马尔可夫模型与成本效果分析。"
                "heemod 构建马尔可夫队列模型，支持确定性与概率敏感性分析；hesim 补充分区生存与多状态模型。"
                "BCEA 绘制成本效果平面与可接受曲线，并计算完全信息期望值（EVPI）。"
                "dampack 用于汇总 ICER 与敏感性分析结果。",
     "manifest": {"r_packages": ["heemod", "hesim", "BCEA"]}},
    {"slug": "admiral", "name": "admiral / rtables / tern", "version": "v1.5 / v0.6 / v0.9",
     "discipline": "医学与临床研究",
     "summary": "CDISC ADaM 数据集与临床试验表格清单。"
                "admiral 从 SDTM 派生 ADSL、ADAE 等 ADaM 数据集，rtables 与 tern 排出临床研究报告所需的表格与清单。"
                "xportr 导出申报用的 SAS 传输文件（XPT）。附带 pharmaverse 的 SDTM 与 ADaM 示例数据，"
                "不用真实试验数据也能走通整套流程。",
     "manifest": {"r_packages": ["admiral", "rtables", "tern", "xportr"]}},
    {"slug": "openebgm", "name": "openEBGM / pvLRT", "version": "v0.10 / v0.5",
     "discipline": "医学与临床研究",
     "summary": "药物警戒不良反应信号挖掘（FAERS 等报告库）。"
                "openEBGM 用多项伽马泊松收缩（MGPS）计算 EBGM 分值，FDA 也用这一方法筛查自发报告。"
                "pvLRT 对药物与不良事件列联表做似然比检验，可处理零膨胀。FAERS 数据本身未内置，需自行下载整理。",
     "manifest": {"r_packages": ["openEBGM", "pvLRT"]}},
    {"slug": "ggpubr-patchwork", "name": "ggpubr / patchwork / ggsci",
     "version": "v0.6", "discipline": "通用",
     "summary": "发表级图表与多图拼版。ggpubr 为 ggplot2 加上显著性标注与常用统计图；"
                "ggsci 提供 Nature、Lancet、JAMA 等期刊风格的配色；"
                "patchwork 与 cowplot 把多张图拼成组图。",
     "manifest": {"r_packages": ["ggpubr", "patchwork", "ggsci"]}},
    {"slug": "tidyverse-datatable", "name": "tidyverse / data.table",
     "version": "v2.0 / v1.17", "discipline": "通用",
     "summary": "R 的数据整理与绘图。tidyverse 含 dplyr、tidyr、readr 与 ggplot2，"
                "覆盖日常清洗与绘图；data.table 处理数百万行的表更快，也更省内存。",
     "manifest": {"r_packages": ["dplyr", "tidyr", "readr", "ggplot2", "data.table"]}},
    {"slug": "seurat-signac", "name": "Seurat + Signac", "version": "v5.3 / v1.14",
     "discipline": "生命科学",
     "summary": "R 单细胞分析，含用于 ATAC 的 Signac。"
                "同时装有 harmony、SoupX 与 DoubletFinder，分别用于数据整合、去除环境 RNA 与双细胞检测；"
                "BPcells 可把大型计数矩阵留在磁盘上以节省内存。Signac 所需的人与小鼠 EnsDb 注释和 BSgenome 序列均已安装，"
                "峰注释可离线完成；motif 分析所需的 motifmatchr、chromVAR 与 JASPAR2024 也已安装。",
     "examples": [
         "用 Seurat + Signac 读取我上传的 10x filtered_feature_bc_matrix 文件夹，按基因数与线粒体比例过滤细胞，聚类后画 UMAP",
         "用 Seurat + Signac 加 Harmony 整合我的对照与处理样本，再在每个簇内找两组间的差异基因",
         "用 Seurat + Signac 按我给的干扰素应答基因列表给我上传的 Seurat 对象中每个细胞打分，用小提琴图比较各簇得分"],
     "manifest": {"r_packages": ["Seurat", "Signac"]}},
    {"slug": "deseq2", "name": "DESeq2", "version": "v1.50",
     "discipline": "生命科学",
     "summary": "RNA-seq 计数的差异表达分析。"
                "基于负二项模型、从原始 RNA-seq 计数做差异表达的常用方法。"
                "另装有用于收缩 log 倍数变化的 apeglm，以及处理批次效应的 sva 与 RUVSeq。Python 里可通过 PyDESeq2 使用同一方法。",
     "examples": [
         "用 DESeq2 分析我上传的计数矩阵与样本表，比较处理组与对照组，画火山图和 PCA 图",
         "用 tximport 和 hg38 的转录本到基因对照表导入我的 salmon quant.sf 文件，再用 DESeq2 做差异表达检验",
         "用 DESeq2 分析我上传的肿瘤与癌旁配对计数，设计里加入患者，导出 padj 小于 0.05 的基因"],
     "manifest": {"r_packages": ["DESeq2"]}},
    {"slug": "clusterprofiler", "name": "clusterProfiler + enrichplot", "version": "v4.18",
     "discipline": "生命科学",
     "summary": "GO、KEGG、Reactome 富集分析与可视化。"
                "GO 分析借助已安装的 11 个物种注释包离线完成，Reactome 分析经 ReactomePA 完成。KEGG 通路在运行时从 KEGG 网站获取。"
                "enrichplot 可画点图、富集网络图与 GSEA 累积得分图。",
     "examples": [
         "用 clusterProfiler + enrichplot 对我上传的人类上调基因列表做 GO 生物过程富集，画前 20 个条目的点图",
         "用 clusterProfiler + enrichplot 把我的 DESeq2 结果按 log2 倍数变化排序，做 GO 与 Reactome 的 GSEA，画出前五条通路",
         "用 clusterProfiler + enrichplot 比较我六个簇标记基因的 GO 富集，画在同一张点图里"],
     "manifest": {"r_packages": ["clusterProfiler", "enrichplot"]}},
    {"slug": "scran-sce", "name": "scran / scater / SingleCellExperiment", "version": "Bioc 3.23",
     "discipline": "生命科学",
     "summary": "Bioconductor 单细胞对象与标准流程。"
                "以 SingleCellExperiment 对象为核心：scran 负责归一化与标记基因检测，scater 负责质控与作图。"
                "另装有 scDblFinder、batchelor、slingshot 与 tradeSeq，用于双细胞检测、批次校正与轨迹分析。"
                "SingleR 可注释细胞类型，其 celldex 参考集在首次使用时下载。",
     "manifest": {"r_packages": ["scran", "scater", "SingleCellExperiment"]}},
    {"slug": "monocle3", "name": "monocle3 / CellChat", "version": "GitHub 2026-09",
     "discipline": "生命科学",
     "summary": "拟时序与细胞通讯分析。"
                "monocle3 在 UMAP 上学习轨迹图并按拟时序排列细胞；Seurat 对象可经 SeuratWrappers 转换。"
                "CellChat 推断细胞群之间的配体受体通讯，所用的人与小鼠人工整理数据库随包自带。",
     "manifest": {"r_packages": ["monocle3", "CellChat"]}},
    {"slug": "edger-limma", "name": "edgeR + limma", "version": "v4.8 / v3.66",
     "discipline": "生命科学",
     "summary": "差异表达与芯片数据线性模型。"
                "edgeR 用拟似然模型检验计数数据，可处理复杂实验设计与少量重复。"
                "limma 对芯片数据拟合线性模型，经 voom 也可用于 RNA-seq 计数。另装有获取 GEO 数据集的 GEOquery（需联网）。",
     "manifest": {"r_packages": ["edgeR", "limma"]}},
    {"slug": "tximport", "name": "tximport", "version": "v1.38",
     "discipline": "生命科学",
     "summary": "导入 salmon 与 kallisto 定量结果，衔接 DESeq2。"
                "把转录本丰度汇总到基因层面，并把转录本长度信息带入 DESeq2、edgeR 与 limma。"
                "内置的 hg38 与 mm10 参考已备好 GENCODE 转录本到基因对照表。也能读取 RSEM、StringTie 与 alevin 的输出。",
     "manifest": {"r_packages": ["tximport"]}},
    {"slug": "fgsea", "name": "fgsea / GSVA", "version": "v1.36",
     "discipline": "生命科学",
     "summary": "快速 GSEA 与通路活性打分。"
                "fgsea 可快速完成预排序 GSEA，并能准确估计很小的 p 值。"
                "GSVA 用 GSVA、ssGSEA、z-score 与 PLAGE 方法把表达矩阵转成每个样本的通路得分，便于组间比较或生存分析。"
                "基因集可读自 GMT 文件，或由已安装的 GO 与 Reactome 注释包构建。",
     "manifest": {"r_packages": ["fgsea"]}},
    {"slug": "complexheatmap", "name": "ComplexHeatmap / EnhancedVolcano",
     "version": "v2.26", "discipline": "生命科学",
     "summary": "热图与火山图。"
                "ComplexHeatmap 可把多张热图与行列注释、分块和聚类组合在一起，是表达谱与多组学图学的常见版式。"
                "EnhancedVolcano 画带基因标签与阈值线的火山图。另装有 circlize 与 pheatmap，用于环形图与快速热图。",
     "manifest": {"r_packages": ["ComplexHeatmap", "EnhancedVolcano"]}},
    {"slug": "ggtree", "name": "ggtree + treeio", "version": "v3.18",
     "discipline": "生命科学",
     "summary": "进化树与注释可视化。"
                "treeio 读取 Newick、Nexus 以及 BEAST、MrBayes、IQ-TREE、RAxML 的输出，连同支持率等节点数据。"
                "ggtree 按 ggplot2 语法画树，可在旁边标注分支、性状与热图；ggtreeExtra 为环形布局加外圈。"
                "可直接使用已安装的 IQ-TREE、RAxML-NG 与 MrBayes 的建树结果。",
     "manifest": {"r_packages": ["ggtree", "treeio"]}},
    {"slug": "genomicranges", "name": "GenomicRanges / rtracklayer / Rsamtools",
     "version": "v1.62", "discipline": "生命科学",
     "summary": "Bioconductor 的基因组区间、注释轨道与比对文件。"
                "GRanges 对象是多数 Bioconductor 基因组包的基础，用于区间重叠与最近特征查询。"
                "rtracklayer 导入导出 BED、GFF/GTF 与 bigWig 文件；Rsamtools 与 GenomicAlignments 读取带索引的 BAM 文件。"
                "另装有 ChIPseeker，可用已安装的 TxDb 包注释峰。",
     "manifest": {"r_packages": ["GenomicRanges", "rtracklayer", "Rsamtools"]}},
    {"slug": "org-eg-db", "name": "org.*.eg.db / TxDb / BSgenome", "version": "Bioc 3.23",
     "discipline": "生命科学",
     "summary": "11 个物种的基因注释、转录本与基因组序列包，可离线查询。"
                "基因注释包覆盖人、小鼠、大鼠、果蝇、酵母、拟南芥、线虫、斑马鱼、牛、鸡与猪。"
                "转录本模型覆盖人 hg38 与 hg19、小鼠 mm10 与 mm39、大鼠与果蝇；基因组序列覆盖人、小鼠、酵母、果蝇与大肠杆菌。"
                "另有 GO.db、reactome.db、JASPAR2024，以及 Illumina 450K 与 EPIC 甲基化芯片注释。",
     "manifest": {"r_packages": ["org.Hs.eg.db", "TxDb.Hsapiens.UCSC.hg38.knownGene"]}},
    {"slug": "dada2", "name": "DADA2 + phyloseq", "version": "v1.38 / v1.54",
     "discipline": "生命科学",
     "summary": "扩增子去噪与微生物组对象模型。"
                "DADA2 从 Illumina 扩增子读段解析精确序列变体；phyloseq 把 ASV 表、物种注释、进化树与样本信息放在一起，用于多样性分析。"
                "另装有 ANCOMBC、ALDEx2、microbiome、MicrobiotaProcess 与 vegan，用于差异丰度、排序与 PERMANOVA。"
                "不含 DADA2 的 SILVA 训练文件，需从 Zenodo 下载，北京区常常很慢。",
     "manifest": {"r_packages": ["dada2", "phyloseq"]}},
    {"slug": "wgcna", "name": "WGCNA", "version": "v1.73",
     "discipline": "生命科学",
     "summary": "加权共表达网络分析。"
                "把基因划分为共表达模块，并把模块特征基因与样本性状关联，以找出枢纽基因。"
                "作者不建议用于少于 15 个样本的数据集。较低方案上可先筛出变异最大的基因，或分块建网，以控制内存占用。",
     "manifest": {"r_packages": ["WGCNA"]}},

    # ------------------------------------------------------------------
    # 动态预测（dynamic prediction）方法组。
    #
    # 来源：晚期胆道癌 iDREM-BTC 公开课（JHEP Reports 2026）与动态预测模型课程大纲。
    # 这批包的共同点是"纵向重复测量 + 生存结局"，与既有 survival / riskregression
    # 条目是互补关系：那两个做静态预测与竞争风险，这里做随时间更新的个体风险。
    #
    # 单独列条目而不是塞进 survival：四类方法的前提假设、评价指标与适用数据形态
    # 差别很大（联合模型假设多但能处理测量误差，界标法假设少但对时点选择敏感），
    # 混在一起用户没法按数据形态选。
    # ------------------------------------------------------------------
    {"slug": "jmbayes2", "name": "JMbayes2 / JM / joineR", "version": "v0.5 / v1.10 / v0.1",
     "discipline": "医学与临床研究",
     "summary": "联合模型：把纵向重复测量过程和生存过程连起来建模。"
                "纵向子模型用线性混合效应刻画标志物轨迹，生存子模型用 Cox 刻画事件风险，"
                "连接项把两者接起来——value-updating 让标志物当前值影响即时风险，"
                "也可取轨迹斜率或累积暴露（AUC）。可处理测量误差与事件截断，"
                "并给出每个时间点的个体化动态生存概率。JMbayes2 用 MCMC 估计，"
                "支持多条纵向结局、多种分布与竞争风险；假设多（PH、随机效应数量、轨迹函数）、"
                "参数估计复杂、计算量大。起源为 1997 年 Wulfsohn & Tsiatis。",
     "examples": [
         "用 JMbayes2 / JM / joineR 把 CA19-9 的重复测量与生存结局联合建模，预测 12 个月生存概率",
         "用 JMbayes2 / JM / joineR 比较 value-updating、slope 与 area 三种连接项的动态 AUC，选出最优参数化"],
     "manifest": {"r_packages": ["JMbayes2", "JM", "joineR"]}},
    {"slug": "lcmm", "name": "lcmm 潜类别混合模型", "version": "v2.1",
     "discipline": "医学与临床研究",
     "summary": "潜类别混合模型：识别纵向指标的异质性发展轨迹，并把人群分成潜类别组。"
                "链接函数可选线性、样条与阈值模型，用 BIC 确定类别数，"
                "给出后验分类概率与轨迹可视化。Jointlcmm 能同时分析纵向过程与生存结局，"
                "适合「轨迹有异质性」这类问题——先分型，再看各型的预后差异。",
     "examples": [
         "用 lcmm 潜类别混合模型 对我上传的重复测量数据拟合 2 到 5 个潜类别，用 BIC 选出类别数并画轨迹图",
         "用 lcmm 潜类别混合模型 的 Jointlcmm 同时建模纵向轨迹与生存结局，比较各潜类别的死亡风险"],
     "manifest": {"r_packages": ["lcmm"]}},
    {"slug": "dynforest", "name": "DynForest 动态随机森林", "version": "v0.2",
     "discipline": "医学与临床研究",
     "summary": "随机森林整合时间固定与时间依赖预测变量，用于纵向与生存数据的动态预测。"
                "先从纵向数据中提取特征（最近值、斜率、累积暴露），再作为分裂候选进入森林。"
                "适合高维、非线性、交互复杂的场景；变量重要性可用 VIMP、最小深度与 OOB 误差评估。"
                "代价是解释性弱于联合模型。",
     "examples": [
         "用 DynForest 动态随机森林 对我上传的纵向与生存数据拟合模型，输出各时点的动态生存概率",
         "用 DynForest 动态随机森林 的 VIMP 与最小深度比较各预测变量的重要性"],
     "manifest": {"r_packages": ["DynForest"]}},
    {"slug": "dynamiclm", "name": "dynamicLM 超级界标模型（已下架）", "version": "CRAN 已移除",
     "discipline": "医学与临床研究",
     "summary": "超级界标模型：在每个界标时间点重建风险集，按临床意义或随访节点设定界标，"
                "用界标前的最近一次观测值预测未来窗口的条件生存概率；支持竞争风险下的动态预测，"
                "二阶段界标可先估计界标时点真实值再建 Cox 以减少测量误差。"
                "**该包已从 CRAN 与国内镜像彻底下架**（GitHub 原仓库也已 404），本平台无法预装。"
                "替代方案：用 `dynamic-prediction` 技能包的界标法脚本（`03_landmark.R`），"
                "它实现同样的朴素界标逻辑；需要竞争风险时配合 `cmprsk` / `riskRegression` 条目。",
     "examples": [
         "用 dynamic-prediction 技能的 03_landmark.R 以 1 到 6 个月为界标，预测 12 个月生存概率并画动态 AUC",
         "用 riskRegression 在竞争风险设定下做界标法动态预测，输出各时点的累积发生率"],
     "manifest": {"r_packages": ["dynamicLM"], "available": False,
                  "detail": "该包已从 CRAN 下架，无法安装",
                  "hint": "改用 dynamic-prediction 技能的 03_landmark.R（等价朴素界标）"}},
    {"slug": "dynamic-eval", "name": "动态预测评价 timeROC / pec / riskRegression",
     "version": "v0.4 / v2025 / v2025",
     "discipline": "医学与临床研究",
     "summary": "动态预测的评价四件套。timeROC 给时间依赖 ROC 与 AUC（0.5 随机、1 完美）；"
                "pec 与 riskRegression 给时间依赖 Brier Score（综合判别与校准，越小越好）"
                "与 IPCW 加权的 C-index。关键口径：动态预测必须**在每个预测时点、每个 horizon "
                "上分别评价**，不能只报一个总体 C-index；判别好不等于好用，"
                "校准与决策净获益才决定能不能用于临床决策。校准曲线与 DCA 另见 dcurves 条目。",
     "examples": [
         "用 动态预测评价 timeROC / pec / riskRegression 计算我上传模型的 12 与 24 个月时间依赖 AUC 和 Brier Score",
         "用 动态预测评价 timeROC / pec / riskRegression 按随访时点分别输出动态 AUC，并画成随时间变化的曲线"],
     "manifest": {"r_packages": ["timeROC", "pec", "riskRegression"]}},
]


def caps_as_tools() -> list[dict]:
    """把现有能力目录（cap_catalog）读成实验室的「软件与工具」卡片。

    只读已注册成功的能力（``error is None``）：签名都导不出来的条目，
    点了也跑不动，挂上去等于给自己埋投诉。
    """
    out: list[dict] = []
    try:
        from . import cap_catalog

        cat = cap_catalog.catalog()
    except Exception:  # noqa: BLE001 —— 目录坏掉不该让整个实验室 500
        return out
    for cap in cat.get("caps") or []:
        if cap.get("error"):
            continue
        entry = cap.get("entry") or ""
        slug = (entry.split(":")[-1] or cap.get("name") or "").strip()
        if not slug:
            continue
        line = cap.get("line") or ""
        out.append({
            "kind": "tool", "slug": f"{line}-{slug}" if line else slug,
            # 能力名统一加空格拼上中文线名：卡片上「table1 stats」比光秃秃的
            # 「table1」更好认，也不会和同名的工具箱算法混淆
            "name": ((cap.get("name") or slug) + " " + line).strip(),
            "version": cap.get("line_cn") or line,
            "discipline": LINE_DISCIPLINE.get(line, "通用"),
            "category": cap.get("group") or cap.get("line_cn") or "能力",
            "summary": cap.get("desc") or cap.get("title") or f"{cap.get('line_cn', '')} · {slug}",
            "source": "shelf", "visibility": "public", "status": "approved",
            "manifest": {"entry": entry, "params": [p.get("name") for p in cap.get("params") or []],
                         "needs": cap.get("needs") or []},
        })
    return out


def toolkit_cards() -> list[dict]:
    """工具箱里**可独立启动**的算法（static/tools/<name>/<name>_core.js）。

    这些是前端工具卡，Agent 不能直接调；放进实验室是为了让用户知道"平台有这个东西"，
    卡片点「使用」时跳转到对应工具页（而不是假装 Agent 会用）。
    """
    out: list[dict] = []
    root = agent_store.REPO_ROOT / "webapp" / "static" / "tools"
    if not root.exists():
        return out
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        core = d / f"{d.name}_core.js"
        if not core.exists():
            continue
        out.append({
            "kind": "tool", "slug": f"tk-{d.name}", "name": d.name, "version": "工具箱",
            "discipline": "通用", "category": "科研作图",
            "summary": f"工具箱算法（前端可直接出图）：{d.name}",
            "source": "shelf", "visibility": "public", "status": "approved",
            "manifest": {"ui_only": True, "entry": f"#/tools/{d.name}"},
        })
    return out


def skills_from_disk() -> list[dict]:
    """仓库 skills/ 下真实存在的技能（只读挂载）。无 SKILL.md 的目录不算技能。"""
    out: list[dict] = []
    root = agent_store.REPO_ROOT / "skills"
    if not root.exists():
        return out
    for d in sorted(p for p in root.iterdir() if p.is_dir()):
        md = d / "SKILL.md"
        if not md.exists():
            continue
        summary = ""
        try:
            text = md.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            text = ""
        # 先找 YAML frontmatter 里的 description：它是作者写的正经一句话简介，
        # 比从正文里截第一行靠谱。早先只跳过 name:/description:/--- 三个前缀，
        # 遇到 license:、allowed-tools:、compatibility: 就把 "license: MIT"
        # 当成摘要显示了——这不是摘要，是元数据。
        fm: list[str] = []
        if text.startswith("---"):
            lines = text.splitlines()
            for ln in lines[1:]:
                if ln.strip() == "---":
                    break
                fm.append(ln)
        for ln in fm:
            key, _, val = ln.partition(":")
            if key.strip().lower() == "description":
                cand = val.strip().strip('"').strip("'")
                if cand:
                    summary = cand[:200]
                break
        if not summary:
            # 没有 frontmatter description 时退回正文首段，但要跳过所有
            # 形如 "键: 值" 的元数据行。
            for line in (text.splitlines() if text else []):
                s = line.strip().lstrip("#").strip()
                if not s or s == "---":
                    continue
                head = s.split(":", 1)[0].strip().lower()
                if ":" in s and " " not in head and len(head) < 24:
                    continue        # 元数据行：license: MIT、allowed-tools: Read Write
                if s.lower().startswith(("name:", "description:")):
                    continue
                summary = s[:120]
                break
        out.append({"kind": "skill", "slug": d.name, "name": d.name, "version": "",
                    "discipline": _skill_discipline(d.name),
                    "category": "科研方法", "summary": summary, "source": "shelf",
                    "status": "approved", "visibility": "public",
                    "disk_path": str(d), "manifest": {"path": str(md)}})
    return out


def _md_path_by_name(name: str) -> str:
    """按目录名在 skills/ 与 OpenScience 目录里找 SKILL.md，返回绝对路径。"""
    name = (name or "").strip()
    if not name:
        return ""
    cands: list[Path] = [agent_store.REPO_ROOT / "skills" / name / "SKILL.md"]
    try:
        from .api.skills import OPENSCIENCE_SKILLS_DIR

        cands.append(OPENSCIENCE_SKILLS_DIR / name / "SKILL.md")
        cands += [c / name / "SKILL.md" for c in OPENSCIENCE_SKILLS_DIR.iterdir()
                  if c.is_dir()]
    except Exception:      # noqa: BLE001
        pass
    for p in cands:
        if p.exists():
            return str(p)
    return ""


#: 技能包里的代码/文档文件，详情页要能"看包里的东西"。
#: 不列二进制与测试数据：卡片的用途是让用户判断"这技能能干什么"，
#: 一览表和源码足够，把 200 个 .csv 样本也列出只会淹没重点。
_PKG_TEXT_EXT = {".py", ".js", ".mjs", ".sh", ".ps1", ".r", ".R", ".jl", ".sql",
                 ".yaml", ".yml", ".json", ".toml", ".ini", ".cfg", ".md",
                 ".txt", ".tex", ".bib", ".html", ".css", ".ipynb"}
_PKG_MAX_FILES = 200
_PKG_MAX_BYTES = 12_000


def package_files(md: Path) -> dict:
    """读一个技能包的文件清单 + 可预览文本。

    前端详情页要展示的不只是 SKILL.md：用户说"之前能看到 skill.md 还有 Python 代码"。
    实验室卡片（软件/模型）本就没有正文，技能卡片必须有——否则「使用」之前
    完全不知道包里是什么，只能盲点。

    返回 ``{"root": 名称, "total": 文件数, "bytes": 总大小, "files": [...]}``，
    每个文件 ``{"path": 相对路径, "size": 字节, "lang": 语言, "text": 文本片段}``。
    文本截断在 12KB，二进制文件只给大小不读内容（读进来是乱码且拖慢接口）。
    """
    if not md or not md.exists():
        return {"root": "", "total": 0, "bytes": 0, "files": []}
    root = md.parent
    files: list[dict] = []
    total = 0
    size_sum = 0
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        if any(part.startswith(".") for part in p.relative_to(root).parts):
            continue        # .git / .venv / 隐藏文件一律不列
        total += 1
        try:
            size = p.stat().st_size
        except OSError:
            continue
        size_sum += size
        if len(files) >= _PKG_MAX_FILES:
            continue
        rel = str(p.relative_to(root)).replace("\\", "/")
        ext = p.suffix.lower()
        item = {"path": rel, "size": size, "lang": ext.lstrip(".")}
        if ext in {e.lower() for e in _PKG_TEXT_EXT} and size <= 512 * 1024:
            try:
                item["text"] = p.read_text(encoding="utf-8", errors="ignore")[:_PKG_MAX_BYTES]
            except OSError:
                item["text"] = ""
        files.append(item)
    # SKILL.md 排最前，其余按"代码在前、文档在后"
    rank = {"SKILL.md": 0}

    def _key(f: dict) -> tuple:
        p = f["path"]
        if p in rank:
            return (0, p)
        if "/" not in p and f["lang"] in ("py", "js", "mjs", "sh", "r"):
            return (1, p)
        return (2, p)

    files.sort(key=_key)
    return {"root": root.name, "total": total, "bytes": size_sum, "files": files}


#: 技能名里出现这些词，归到对应学科；都不命中就是「通用」。
#: 为什么要有这张表：早先只判 "clinical" 一个词，结果因果推断、DAG、
#: 计量经济这类面向社会科学的技能全被归到「通用」，学科筛选里看不到它们。
#: 命中顺序从上到下，先专后general，避免 "clinical-dag" 落到社会科学。
_SKILL_DISCIPLINE_HINTS = [
    ("医学与临床研究", ("clinical", "medical", "trial", "diagnos", "ehr",
                        "radiom", "surg", "pharma", "nursing", "tcm",
                        "docking", "drug", "admet", "pk-", "pkpd")),
    ("生命科学", ("bio", "genom", "omics", "microb", "protein", "cell",
                  "ecolog", "neuro", "seq", "align")),
    # 科研设计与方法学放在 thesis 之前：hypothesis-generation 里含 "thesis"
    # 三个字母的组合（hypo-thesis），若按子串匹配会落到人文学科，
    # 但它讲的是假设生成、预注册、证据台账，属于方法学。
    ("统计与机器学习", ("hypothesis", "prereg", "evidence-ledger",
                        "stat", "ml-", "machine-learn", "bayes", "predict",
                        "experimental-design", "doe", "randomiz", "sample-size",
                        "power", "meta-analysis")),
    ("社会科学与经济", ("causal", "dag", "econom", "social", "policy",
                        "survey", "panel", "sociolog", "political")),
    ("人文学科", ("thesis", "chinese-thesis", "defense", "history",
                  "literature-review", "linguist", "philosoph", "humanizer",
                  "academic-writ", "paper-polish", "writing")),
]


def _skill_discipline(slug: str) -> str:
    s = slug.lower()
    for name, words in _SKILL_DISCIPLINE_HINTS:
        if any(w in s for w in words):
            return name
    return "通用"


def _probe_runtimes() -> dict:
    """探测运行时是否真的可用（TeX / R / docker）。

    为什么要在目录里探测而不是写死"已预装"
    --------------------------------------
    实验室卡片上写"LaTeX 3.x"，用户点「使用」编译却失败，比不写更糟。
    这里启动时探一次，把结果放在 manifest 的 ``available`` 里，前端据此显示
    绿色"已就绪"或灰色"未安装 · 查看安装方式"。
    """
    import os
    import shutil
    import subprocess

    from pathlib import Path

    def _which(*names: str) -> str:
        for n in names:
            p = shutil.which(n)
            if p:
                return p
        return ""

    out: dict[str, dict] = {}
    # TeX 单独走 find_tex_bin：它可能装在注册表 PATH 里而当前进程看不到
    from .sandbox import find_tex_bin

    texbin = find_tex_bin()
    if texbin:
        exe = Path(texbin) / ("xelatex.exe" if os.name == "nt" else "xelatex")
        ver = ""
        try:
            r = subprocess.run([str(exe), "--version"], capture_output=True, text=True,
                               timeout=25, **_no_window_kwargs())
            ver = (r.stdout or "").splitlines()[0][:70] if r.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            pass
        out["latex"] = {"available": True, "detail": ver or str(exe)}
    else:
        out["latex"] = {"available": False, "detail": "未安装（编译 PDF 步骤会跳过）",
                        "hint": "装 TeX Live 或 MiKTeX；kunai 用 xelatex 出中文 PDF"}

    r = _which("Rscript")
    out["r"] = {"available": bool(r), "detail": r or "未安装"}
    d = _which("docker")
    out["docker"] = {"available": bool(d), "detail": d or "未安装（沙箱只能用 local）"}

    # 其余运行时统一按"可执行文件名"探测。
    # 为什么不做成一堆 if：这 9 个运行时的差别只在命令名和版本参数，
    # 统一走这张表，以后加一个运行时只要在 PROBE_COMMANDS 里补一行。
    for key, names in PROBE_COMMANDS.items():
        if key in out:
            continue        # latex / r / docker 上面已单独处理（各有特殊情况）
        found = _which(*names)
        out[key] = {"available": bool(found), "detail": found or "未安装"}

    # ------------------------------------------------------------------
    # 同名可执行文件的干扰排除。
    #
    # 踩过的实例：本机 PuTTY 自带的 plink.exe（SSH 隧道客户端，Release 0.83）
    # 与群体遗传学的 PLINK（PLINK v1.90b / plink2）同名。只按 which 判定时，
    # 本机明明没装 PLINK，卡片上却显示"已就绪"，用户点「使用」立刻失败。
    #
    # 处理分两层，先便宜后贵：
    #   1) 路径排除——命中路径里出现 PuTTY 等已知同名软件目录，直接判否；
    #   2) 版本指纹——跑一次 --version，输出必须是该工具的签名才算数。
    #      只对下面这张 `_VERSION_SIGNATURE` 表里登记过的工具做，
    #      因为不是所有工具都支持 --version，乱跑会拖慢启动。
    # ------------------------------------------------------------------
    _EXCLUDE_PATH_HINTS = {
        "plink": ("putty",),
    }
    _VERSION_SIGNATURE = {
        "plink": ("plink v1.", "plink v2.", "plink2", "plink 1.9", "plink 2."),
    }

    for key, hints in _EXCLUDE_PATH_HINTS.items():
        got = out.get(key) or {}
        path = str(got.get("detail") or "")
        if not got.get("available") or not path:
            continue
        low = path.lower().replace("\\", "/")
        if any(h in low for h in hints):
            out[key] = {"available": False,
                        "detail": f"同名程序并非{key}：{path}"}
            continue
        sigs = _VERSION_SIGNATURE.get(key)
        if not sigs:
            continue
        try:
            r = subprocess.run([path, "--version"], capture_output=True, text=True,
                               timeout=8, **_no_window_kwargs())
            blob = ((r.stdout or "") + (r.stderr or "")).lower()
            if not any(s in blob for s in sigs):
                first = ((r.stdout or r.stderr or "").strip().splitlines() or [""])[0]
                out[key] = {"available": False,
                            "detail": f"同名程序并非{key}：{first[:60]}"}
        except (OSError, subprocess.SubprocessError):
            out[key] = {"available": False, "detail": "版本探测失败，无法确认"}
    return out


def _probe_manifest(manifest: dict, probes: dict) -> dict:
    m = dict(manifest or {})
    probe = probes.get(str(m.get("probe") or ""))
    if probe:
        m.update(probe)

    # 成组条目（FFmpeg/ImageMagick、GIMP/Inkscape 这种）要两个都在才算可用。
    # probe2 存在时，把两者的可用性取与，并把缺哪个写进 detail——
    # 只装一个就报"可用"，用户跑到另一半照样失败。
    probe2_key = str(m.get("probe2") or "")
    if probe2_key:
        p2 = probes.get(probe2_key) or {}
        a_ok = bool(m.get("available"))
        b_ok = bool(p2.get("available"))
        m["available"] = a_ok and b_ok
        if not m["available"]:
            missing = []
            if not a_ok:
                missing.append(str(m.get("probe") or probe2_key))
            if not b_ok:
                missing.append(probe2_key)
            m["detail"] = "缺 " + ", ".join(missing)

    # 包级条目（Python / R）：可用性看"能不能 import / requireNamespace"，
    # 而不是可执行文件在不在。
    # 要求**全部**模块可用才算 ready：NumPy/SciPy 这种成组条目，
    # 只装了一个的话用户跑起来还是会 ImportError。
    mods = m.get("modules")
    if mods:
        import importlib.util

        def _has(name: str) -> bool:
            # find_spec("google.genai") 在父包 google 不存在时会抛 ModuleNotFoundError，
            # 而不是返回 None；不兜住的话一个缺包就让整个 seed() 失败。
            try:
                return importlib.util.find_spec(name) is not None
            except (ImportError, ValueError):
                return False

        found = [x for x in mods if _has(x)]
        m["available"] = len(found) == len(mods)
        m["detail"] = ("全部可用" if m["available"]
                       else "缺 " + ", ".join(x for x in mods if x not in found))

    rp = m.get("r_packages")
    if rp:
        r_probe = probes.get("r") or {}
        if not r_probe.get("available"):
            m["available"] = False
            m["detail"] = "本机无 R"
        else:
            import subprocess

            expr = "all(sapply(c(%s), requireNamespace, quietly=TRUE))" % \
                ",".join('"%s"' % x for x in rp)
            try:
                # 用探测到的**绝对路径**，不要只写 "Rscript"。
                # Windows 上裸命令名会经 App Paths 解析，若 R 安装不完整或注册表缺失，
                # 系统会弹出「选择 Rscript.exe 的打开方式」对话框——每个 R 包探测弹一次，
                # 用户看到的是一串 R 图标窗口。绝对路径绕开这层解析。
                r = subprocess.run([r_probe.get("detail") or "Rscript", "-e", expr],
                                   capture_output=True, text=True, timeout=60,
                                   **_no_window_kwargs())
                m["available"] = (r.stdout or "").strip().endswith("TRUE")
                m["detail"] = "R 包齐全" if m["available"] else "部分 R 包缺失"
            except (OSError, subprocess.SubprocessError):
                m["available"] = False
                m["detail"] = "Rscript 调用失败"

    # 参考数据库（云主机 /opt/refdata 下的那些）。
    # 判定就是"目录在、且非空"。留空 manifest 的话前端不显示任何状态，
    # 用户点「使用」才发现本机没这个库——和 plink 假阳性同一类问题。
    rd = m.get("refdata")
    if rd:
        import os

        from pathlib import Path

        # 只在类 Unix 上按 /opt/refdata 找；Windows 上没有这个路径，
        # 强行拼出来会显示成 "\opt\refdata\chgis" 这种看不出所以然的东西。
        # 环境变量 KUNAI_REFDATA 可覆盖，便于本机把库放在别处时自测。
        override = os.environ.get("KUNAI_REFDATA", "")
        if os.name == "nt" and not override:
            m["available"] = False
            m["detail"] = "本机无 /opt/refdata（该库预装在云主机）"
            m["hint"] = "该库预装在云主机的 /opt/refdata 下，本机没有"
            return m
        root = Path(override or "/opt/refdata") / str(rd)
        try:
            exists = root.is_dir() and any(root.iterdir())
        except OSError:
            exists = False
        m["available"] = bool(exists)
        m["detail"] = str(root) if exists else f"未安装（期望路径 {root}）"
        if not exists:
            m["hint"] = (f"权重还没下载：把模型文件放到 {root} 即可离线使用。"
                         "国内可用 HF_ENDPOINT=https://hf-mirror.com 或 ModelScope 镜像拉取。")

    # 写法为 "import xxx" 的 check：按模块能否导入判定。
    # 早先这段逻辑只写在 seed() 里，_probe_manifest 本身不认 check，
    # 导致任何直接调 _probe_manifest 的地方（测试、其他调用方）拿到的
    # available 是 None。判定逻辑只应有一处。
    chk = str(m.get("check") or "")
    if chk.startswith("import ") and "available" not in m:
        import importlib.util

        mod = chk[len("import "):].strip()
        ok = importlib.util.find_spec(mod) is not None
        m["available"] = ok
        m["detail"] = "模块可用" if ok else f"缺 {mod}"

    # loader 存在时按「模块能否导入」判定：sklearn 装了就能用那批内置数据集。
    ldr = m.get("loader")
    if ldr and "available" not in m:
        import importlib.util

        mod = str(ldr).split(".")[0]
        ok = importlib.util.find_spec(mod) is not None
        m["available"] = ok
        m["detail"] = f"经 {ldr} 加载" if ok else f"缺 {mod}"

    # dir 存在时按目录是否存在判定。
    # 注意：这类判定只说明"目录在"，不说明里面对应数据齐不齐——
    # 例如 kunai-external 只要有 data/ 目录就算可用，具体文件要等用的时候查。
    if m.get("dir") and "available" not in m:
        from pathlib import Path

        p = Path(agent_store.REPO_ROOT) / str(m["dir"])
        try:
            ok = p.is_dir()
        except OSError:
            ok = False
        m["available"] = bool(ok)
        m["detail"] = str(p) if ok else f"目录不存在：{p}"

    return m


def seed(include_caps: bool = True) -> int:
    """幂等写入。返回写入条数。在 main.create_app 启动时调用一次。"""
    agent_store.init_db()
    probes = _probe_runtimes()
    n = 0
    items: list[dict] = []
    for r in RUNTIMES:
        item = {"kind": "tool", **r}
        item["manifest"] = _probe_manifest(item.get("manifest") or {}, probes)
        items.append(item)
    # 包级条目：与运行时并列，但类别是「Python 包」/「R 包」，
    # 前端据 category 分栏显示。探测方式不同（import 而非 which）。
    for pkg in PY_PACKAGES:
        item = {"kind": "tool", "category": "Python 包", **pkg}
        item["manifest"] = _probe_manifest(item.get("manifest") or {}, probes)
        items.append(item)
    for pkg in R_PACKAGES:
        item = {"kind": "tool", "category": "R 包", **pkg}
        item["manifest"] = _probe_manifest(item.get("manifest") or {}, probes)
        items.append(item)
    if include_caps:
        items += caps_as_tools()
        items += toolkit_cards()
    items += [{"kind": "database", **d} for d in DATABASES]
    # 数据库也要探测：/opt/refdata 下那些库在本机通常没有，
    # 不探测就显示成没有状态的卡片，点「使用」才失败。
    for it in items:
        if it.get("kind") == "database":
            it["manifest"] = _probe_manifest(it.get("manifest") or {}, probes)
    # 服务商类模型（DeepSeek / 通义千问 / Ollama…）不进「预训练模型」：它们不是权重文件，
    # 而是要填 Key 的连接项，统一在「连接大模型」（模型设置）里配置。
    items += [{"kind": "model", **m} for m in MODELS
              if not (m.get("manifest") or {}).get("provider")]
    # 模型也要探测：/opt/refdata 下那些权重在本机通常没有，
    # 不探测就显示成没有状态的卡片，点「使用」才失败。
    for it in items:
        if it.get("kind") == "model":
            # check（"import xxx"）也由 _probe_manifest 处理，这里不重复判。
            # 判定逻辑只放一处，否则直接调 _probe_manifest 的地方会拿到 None。
            it["manifest"] = _probe_manifest(it.get("manifest") or {}, probes)
    items += skills_from_disk()
    # 桌面应用（GUI）在无图形界面的服务器上装了也用不了：与其让卡片干巴巴写
    # 「缺少依赖」，不如把原因说清楚——用户才知道该在自己电脑上跑，而不是等我们装。
    for it in items:
        if it.get("category") != "桌面应用":
            continue
        man = it.get("manifest") or {}
        if man.get("available") is False:
            man["detail"] = "需要桌面环境（服务器无图形界面）"
            man["hint"] = ("该软件是桌面应用，需在本地电脑运行；服务器没有 X 服务，"
                           "装上也无法交互使用。")
    for it in items:
        it.setdefault("source", "shelf")
        it.setdefault("status", "approved")
        it.setdefault("visibility", "public")
        agent_store.upsert_catalog(it)
        n += 1
    return n


def disciplines_for(items: list[dict]) -> list[dict]:
    counts: dict[str, int] = {}
    for it in items:
        d = it.get("discipline") or "通用"
        counts[d] = counts.get(d, 0) + 1
    order = [d for d in DISCIPLINES if d in counts]
    order += [d for d in counts if d not in order]
    return [{"name": d, "count": counts[d]} for d in order]


def skill_install_dir(user_id: int) -> Path:
    p = agent_store.AGENT_DIR / "user_skills" / str(user_id)
    p.mkdir(parents=True, exist_ok=True)
    return p
