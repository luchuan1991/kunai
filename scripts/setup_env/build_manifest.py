"""从 agent_catalog 生成安装脚本，避免手抄漏项。

为什么不手写清单：Python 63 组、R 25 组、工具 18 个，手抄必然漏。
这里直接读目录数据，目录改了脚本跟着变，两边不会漂移。

产出四段：
  1. system  —— 系统层工具（apt / dnf / brew）
  2. python  —— Python 包（按 pip 名安装，按 import 名校验）
  3. r       —— R 包（CRAN + Bioconductor）
  4. julia   —— Julia 包
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, 'webapp')
from app import agent_catalog as ac  # noqa: E402

OUT = Path('scripts/setup_env')

#: import 名 → PyPI 包名。两者不同的必须在这里写清楚，
#: 否则 pip 会去装一个不存在的包。
PIP_NAME = {
    "sklearn": "scikit-learn",
    "sklearn_fda": "scikit-fda",
    "cv2": "opencv-python",
    "yaml": "PyYAML",
    "fitz": "PyMuPDF",
    "pymupdf": "PyMuPDF",
    "PIL": "Pillow",
    "torch": "torch",
    "torchvision": "torchvision",
    "GPy": "GPy",
    "openTSNE": "openTSNE",
    "dice_ml": "dice-ml",
    "bayes_opt": "bayesian-optimization",
    "causallib": "causallib",
    "category_encoders": "category_encoders",
    "feature_engine": "feature-engine",
    "pytorch_tabnet": "pytorch-tabnet",
    "pytorch_forecasting": "pytorch-forecasting",
    "faster_whisper": "faster-whisper",
    "tensorflow": "tensorflow-cpu",
    "tensorflow_probability": "tensorflow-probability",
    "tensorflow_datasets": "tensorflow-datasets",
    "camelot": "camelot-py",
    "ocrmypdf": "ocrmypdf",
    "web_scraping": None,
    "mupdf_version": None,
    "newspaper": "newspaper4k",
    "ale_py": "ale-py",
    "sb3_contrib": "sb3-contrib",
    "causal_learn": "causal-learn",
    "pgmpy": "pgmpy",
    "tigramite": "tigramite",
    "sentence_transformers": "sentence-transformers",
    "stable_baselines3": "stable-baselines3",
    "pymc_marketing": "pymc-marketing",
    "pymc_extras": "pymc-extras",
    "ydata_profiling": "ydata-profiling",
    "tsfresh": "tsfresh",
    "tslearn": "tslearn",
    "sktime": "sktime",
    "gymnasium": "gymnasium",
    "minigrid": "minigrid",
    "pettingzoo": "pettingzoo",
    "implicit": "implicit",
    "surprise": "scikit-surprise",
    "diffprivlib": "diffprivlib",
    "opacus": "opacus",
    "pykeen": "pykeen",
    "kmodes": "kmodes",
    "minisom": "minisom",
    "phate": "phate",
    "trimap": "trimap",
    "pacmap": "pacmap",
    "crepes": "crepes",
    "puncc": "puncc",
    "lime": "lime",
    "gpytorch": "gpytorch",
    "hnswlib": "hnswlib",
    "faiss": "faiss-cpu",
    "onnx": "onnx",
    "onnxmltools": "onnxmltools",
    "openvino": "openvino",
    "skl2onnx": "skl2onnx",
    "skops": "skops",
    "dtreeviz": "dtreeviz",
    "yellowbrick": "yellowbrick",
    "mlxtend": "mlxtend",
    "imodels": "imodels",
    "flaml": "FLAML",
    "tpot": "TPOT",
    "h2o": "h2o",
    "ax": "ax-platform",
    "botorch": "botorch",
    "smac": "smac",
    "nevergrad": "nevergrad",
    "hyperopt": "hyperopt",
    "skglm": "skglm",
    "glum": "glum",
    "abess": "abess",
    "sbi": "sbi",
    "bambi": "bambi",
    "arviz": "arviz",
    "pymc": "pymc",
    "preliz": "preliz",
    "nutpie": "nutpie",
    "jax": "jax",
    "pomegranate": "pomegranate",
    "pyod": "pyod",
    "river": "river",
    "mapie": "MAPIE",
    "lifelines": "lifelines",
    "transformers": "transformers",
    "datasets": "datasets",
    "accelerate": "accelerate",
    "peft": "peft",
    "trl": "trl",
    "evaluate": "evaluate",
    "chromadb": "chromadb",
    "sweetviz": "sweetviz",
    "skimpy": "skimpy",
    "aeon": "aeon",
    "darts": "darts",
    "tabpfn": "tabpfn",
    "autogluon": "autogluon",
    "gluonts": "gluonts",
    "fairlearn": "fairlearn",
    "aif360": "aif360",
    "keras": "keras",
    "ultralytics": "ultralytics",
    "sdv": "sdv",
    "pyextremes": "pyextremes",
    "copulas": "copulas",
    "pyvinecopulib": "pyvinecopulib",
    "neuralforecast": "neuralforecast",
    "mlforecast": "mlforecast",
    "chronos": "chronos-forecasting",
    "timesfm": "timesfm",
    "pmdarima": "pmdarima",
    "pykalman": "pykalman",
    "ruptures": "ruptures",
    "pygam": "pygam",
    "dowhy": "dowhy",
    "lingam": "lingam",
    "causalpy": "CausalPy",
    "glum_": "glum",
    'ibis': 'ibis-framework',
    'janitor': 'pyjanitor',
    'pyspark': 'pyspark',
    'mlflow': 'mlflow',
    'dvc': 'dvc',
    'wandb': 'wandb',
    'streamlit': 'streamlit',
    'gradio': 'gradio',
    'shiny': 'shiny',
    'fastapi': 'fastapi',
    'voila': 'voila',
    'openml': 'openml',
    'ucimlrepo': 'ucimlrepo',
    'kaggle': 'kaggle',
    'ISLP': 'ISLP',
    'openai': 'openai',
    'anthropic': 'anthropic',
    'google.genai': 'google-genai',
    'litellm': 'litellm',
    'langchain': 'langchain',
    'llama_cpp': 'llama-cpp-python',
    'Orange': 'Orange3',
    'rdkit': 'rdkit',
    'dolfinx': 'fenics-dolfinx',
    'openturns': 'openturns',
    'chaospy': 'chaospy',
    'bertopic': 'bertopic',
    'sentence_transformers': 'sentence-transformers',
    'gensim': 'gensim',
    'jieba': 'jieba',
    'hanlp': 'hanlp',
    'ltp': 'ltp',
    'stanza': 'stanza',
    'pyfixest': 'pyfixest',
    'linearmodels': 'linearmodels',
    'doubleml': 'DoubleML',
    'econml': 'econml',
    'networkx': 'networkx',
    'igraph': 'igraph',
    'cdlib': 'cdlib',
    'pyvis': 'pyvis',
    'rdrobust': 'rdrobust',
    'pyblp': 'pyblp',
    'marginaleffects': 'marginaleffects',
    'semopy': 'semopy',
    'factor_analyzer': 'factor_analyzer',
    'pingouin': 'pingouin',
    'girth': 'girth',
    'pyBKT': 'pyBKT',
    'mesa': 'mesa',
    'agentpy': 'agentpy',
    'pynetlogo': 'pynetlogo',
    'biogeme': 'biogeme',
    'xlogit': 'xlogit',
    'riskfolio': 'Riskfolio-Lib',
    'backtrader': 'backtrader',
    'pyfolio': 'pyfolio-reloaded',
    'otree': 'otree',
    'cntext': 'cntext',
    'snownlp': 'snownlp',
    'opencc': 'opencc-python-reimplemented',
    'pypinyin': 'pypinyin',
    'totalsegmentator': 'TotalSegmentator',
    'HD_BET': 'HD-BET',
    'lungmask': 'lungmask',
    'radiomics': 'pyradiomics',
    'pydicom': 'pydicom',
    'SimpleITK': 'SimpleITK',
    'nibabel': 'nibabel',
    'nilearn': 'nilearn',
    'lifelines': 'lifelines',
    'mne': 'mne',
    'monai': 'monai',
    'torchio': 'torchio',
    'nnunetv2': 'nnunetv2',
    'torchxrayvision': 'torchxrayvision',
    'highdicom': 'highdicom',
    'pynetdicom': 'pynetdicom',
    'dicom2nifti': 'dicom2nifti',
    'itk': 'itk',
    'pymedphys': 'pymedphys',
    'dicompyler_core': 'dicompyler-core',
    'mne_bids': 'mne-bids',
    'autoreject': 'autoreject',
    'yasa': 'yasa',
    'braindecode': 'braindecode',
    'nimare': 'nimare',
    'neuromaps': 'neuromaps',
    'pybids': 'pybids',
    'neurokit2': 'neurokit2',
    'wfdb': 'wfdb',
    'biosppy': 'biosppy',
    'neuron': 'neuron',
    'netpyne': 'netpyne',
    'elephant': 'elephant',
    'openslide': 'openslide-python',
    'tifffile': 'tifffile',
    'wsidicom': 'wsidicom',
    'tiatoolbox': 'tiatoolbox',
    'sksurv': 'scikit-survival',
    'pycox': 'pycox',
    'medspacy': 'medspacy',
    'scispacy': 'scispacy',
    'fhir': 'fhir.resources',
    'hl7apy': 'hl7apy',
    'redcap': 'PyCap',
    'pharmpy': 'pharmpy',
    'myokit': 'myokit',
    'admet_ai': 'admet-ai',
    'sam2': 'sam2',
    'opengate': 'opengate',
}

#: 系统层工具：包名按 apt 写，dnf / brew 用各自的别名。
#: 一条目可能打包多个程序（ffmpeg + imagemagick），所以是列表。
SYS_PKG = {
    "pandoc": {"apt": ["pandoc"], "dnf": ["pandoc"], "brew": ["pandoc"]},
    "quarto": {"apt": [], "dnf": [], "brew": ["quarto"]},
    "typst": {"apt": [], "dnf": [], "brew": ["typst"]},
    "ffmpeg-imagemagick": {"apt": ["ffmpeg", "imagemagick"],
                           "dnf": ["ffmpeg", "ImageMagick"], "brew": ["ffmpeg", "imagemagick"]},
    "tesseract": {"apt": ["tesseract-ocr", "tesseract-ocr-chi-sim", "tesseract-ocr-chi-tra"],
                  "dnf": ["tesseract", "tesseract-langpack-chi_sim"],
                  "brew": ["tesseract", "tesseract-lang"]},
    "libreoffice": {"apt": ["libreoffice"], "dnf": ["libreoffice"], "brew": ["--cask", "libreoffice"]},
    "gimp-inkscape": {"apt": ["gimp", "inkscape"], "dnf": ["gimp", "inkscape"],
                      "brew": ["--cask", "gimp", "--cask", "inkscape"]},
    "chrome": {"apt": [], "dnf": [], "brew": ["--cask", "google-chrome"]},
    "vosviewer": {"apt": [], "dnf": [], "brew": []},
    "pspp": {"apt": ["pspp"], "dnf": ["pspp"], "brew": ["pspp"]},
    "latex": {"apt": ["texlive-full", "latexmk", "biber"],
              "dnf": ["texlive-scheme-full"], "brew": ["--cask", "mactex"]},
    "cmdstan": {"apt": [], "dnf": [], "brew": []},
    "intel-fortran": {"apt": [], "dnf": [], "brew": []},
    "openfoam": {"apt": [], "dnf": [], "brew": []},
    "freecad": {"apt": ["freecad"], "dnf": ["freecad"], "brew": ["--cask", "freecad"]},
    "paraview": {"apt": ["paraview"], "dnf": ["paraview"], "brew": ["--cask", "paraview"]},
    "avogadro": {"apt": ["avogadro"], "dnf": ["avogadro"], "brew": ["--cask", "avogadro"]},
    "orange": {"apt": [], "dnf": [], "brew": []},
    "praat": {"apt": ["praat"], "dnf": ["praat"], "brew": ["--cask", "praat"]},
    "netlogo": {"apt": [], "dnf": [], "brew": ["--cask", "netlogo"]},
    "gephi": {"apt": [], "dnf": [], "brew": ["--cask", "gephi"]},
    "fsl": {"apt": [], "dnf": [], "brew": ["--cask", "fsl"]},
    "dcm2niix": {"apt": ["dcm2niix"], "dnf": ["dcm2niix"], "brew": ["dcm2niix"]},
    "afni": {"apt": [], "dnf": [], "brew": []},
    "ants": {"apt": ["ants"], "dnf": [], "brew": []},
    "spm-cat": {"apt": [], "dnf": [], "brew": []},
    "fastsurfer": {"apt": [], "dnf": [], "brew": []},
    "orthanc": {"apt": ["orthanc"], "dnf": [], "brew": ["orthanc"]},
    "plastimatch": {"apt": ["plastimatch"], "dnf": [], "brew": []},
    "eeglab": {"apt": [], "dnf": [], "brew": []},
    "smr": {"apt": [], "dnf": [], "brew": []},
    "synthea": {"apt": [], "dnf": [], "brew": []},
    "qupath": {"apt": [], "dnf": [], "brew": ["--cask", "qupath"]},
    "mricrogl": {"apt": [], "dnf": [], "brew": []},
    "weasis": {"apt": [], "dnf": [], "brew": ["--cask", "weasis"]},
}


def pip_name(mod: str) -> str | None:
    """import 名 → pip 包名。字典里明确为 None 的表示"不需要单独装"。"""
    if mod in PIP_NAME:
        return PIP_NAME[mod]
    return mod


def collect() -> dict:
    py: dict[str, list[str]] = {}
    for p in ac.PY_PACKAGES:
        mods = p["manifest"].get("modules") or []
        names = []
        for m in mods:
            n = pip_name(m)
            if n:
                names.append(n)
        if names:
            py[p["slug"]] = {"name": p["name"], "pip": names, "import": mods}

    r: dict[str, list[str]] = {}
    for p in ac.R_PACKAGES:
        rp = p["manifest"].get("r_packages") or []
        if rp:
            r[p["slug"]] = {"name": p["name"], "r": rp}

    julia = []
    for x in ac.RUNTIMES:
        if x["slug"] in ("turing", "julia-stats", "flux-jl"):
            julia.append({"slug": x["slug"], "name": x["name"]})

    sysd = []
    for x in ac.RUNTIMES:
        if x["slug"] in SYS_PKG:
            sysd.append({"slug": x["slug"], "name": x["name"],
                         "version": x["version"], "category": x["category"]})

    return {"python": py, "r": r, "julia": julia, "system": sysd}


def main() -> None:
    data = collect()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "manifest.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    n_py = sum(len(v["pip"]) for v in data["python"].values())
    n_r = sum(len(v["r"]) for v in data["r"].values())
    print(f"manifest.json 已写：Python {len(data['python'])} 组 / {n_py} 个包，"
          f"R {len(data['r'])} 组 / {n_r} 个包，Julia {len(data['julia'])} 组，"
          f"系统层 {len(data['system'])} 项")


if __name__ == "__main__":
    main()
