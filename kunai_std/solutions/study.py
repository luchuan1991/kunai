"""我的方案：从本地配套数据复算研究基线，保存独立、可追溯的示例产物。"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import zipfile
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from . import workspace

# 编号遵循磁盘工程。研究目标、已实现的输入和缺失证据分别展示。
DESIGNS = {
    1: ("单中心影像组学", "rad", "补充独立队列和外部校准"),
    2: ("多中心影像组学与调参", "rad", "核实真实中心划分，进行按中心留出验证"),
    3: ("瘤内与瘤周组学", "inside ring", "验证不同瘤周宽度的敏感性"),
    4: ("多模态早期融合", "rad us", "核验模态配对和缺失机制"),
    5: ("二维影像迁移学习", "slice", "补充预训练权重、裁剪对照和交叉验证"),
    6: ("深度与组学特征融合", "volume rad", "独立验证深度特征增益并检查校准"),
    7: ("跨模态增益比较", "us rad", "核实中心来源及模态一致性"),
    8: ("多通道图像融合", "slice us", "三切片 CNN 与超声特征在患者层融合，待验证跨模态空间配准"),
    9: ("肿瘤生境分区", "habitat", "验证分区重现性与阈值敏感性"),
    10: ("多模态配准与对照", "volume us", "补充空间配准和配准误差评估"),
    11: ("二维影像与组学融合", "slice rad", "补充预训练迁移对照和独立测试"),
    12: ("三维影像与组学融合", "volume rad", "补充三维迁移学习对照和原分辨率验证"),
    13: ("治疗前后 Delta 组学", "rad", "当前仅有单时点数据，需成对随访影像才能计算变化量"),
    14: ("影像组学生存分析", "rad", "检查比例风险假设和时间点校准"),
    15: ("融合模型解释与计算器", "rad slice", "补充解释稳定性和计算器验证"),
    16: ("病理与瘤内瘤周融合", "slide inside ring", "缩略图仅反映粗粒度色彩，需验证高分辨率病理切块与跨中心泛化"),
    17: ("生境与瘤周联合分析", "habitat ring", "补充空间异质性与瘤周宽度敏感性"),
    18: ("瘤内瘤周区域对照", "inside ring rad", "核实分区标注的一致性"),
    19: ("病理多分类与多序列融合", "slide us", "补充监督病理标注与多序列网络"),
    20: ("组学多分类", "rad", "补充各类别的校准和临床效用"),
    21: ("生境分区对照", "inside habitat", "补充区域重测与分区一致性"),
    22: ("自动勾画评估", "mask", "低分辨率网格会扩大小病灶，需原始空间验证、边界误差与多阅片者标注"),
    23: ("病理无监督分型", "slide", "补充病理区域标注和独立分型验证"),
    24: ("轨迹与环境暴露", "exposure", "补充真实轨迹、暴露监测与混杂因素核查"),
    25: ("多通道与二维影像对照", "slice volume us", "补充原分辨率对照与独立中心评估"),
    26: ("二维影像组学生存分析", "slice rad", "补充预设随访时点的外部验证与风险校准"),
    27: ("多切片生存模型对照", "slice stack rad", "补充独立生存队列与时间依赖校准"),
    28: ("专有网络融合评估", "rad volume", "补充专有网络权重和同队列比较"),
    29: ("二维影像二分类", "slice", "补充迁移网络与外部评估"),
    30: ("病理监督策略对照", "slide", "缺少切块标签，需进一步进行全监督对照和高分辨率训练"),
    31: ("病理 Transformer 融合", "slide rad", "验证高分辨率切块、位置编码和独立中心表现"),
    32: ("结构化时序预测", "clinical", "当前为静态临床表，需纵向随访序列和时序网络"),
    33: ("临床文本联合建模", "text", "核验文本时间窗和标签泄漏风险"),
    34: ("多输入融合建模", "rad us slide", "补充专有网络权重与消融实验"),
    35: ("影像组学融合多分类", "slice rad", "补充逐类别外部验证和校准"),
    36: ("勾画后影像组学融合", "volume rad", "当前采用配套标注，需验证自动勾画误差传递"),
    37: ("多切片与组学融合", "stack rad", "核查层厚影响与独立中心泛化"),
    38: ("三维融合与在线推理", "volume rad", "核查在线推理一致性和外部校准"),
    39: ("三维影像生存分析", "volume rad", "补充独立生存队列和预设时点的外部验证"),
    40: ("结构化数据与生存分析", "clinical", "补充比例风险检验和二分类终点验证"),
    41: ("弱监督病理 MIL 生存分析", "slide", "缩略图色彩仅用于流程验证，需高分辨率切块、独立生存队列和风险校准"),
    42: ("深度组学生存分析", "rad stack volume", "验证多尺度特征的增益与外部生存校准"),
}
LABELS = {"clinical": "临床", "rad": "组学", "us": "超声", "inside": "瘤内",
          "ring": "瘤周", "habitat": "双区生境", "slice": "单切片", "stack": "三切片",
          "volume": "全容积", "slide": "病理缩略图", "text": "主诉文本"}
NETWORKS = {
    5: ("cnn2",), 6: ("cnn3",), 8: ("cnn25",), 11: ("cnn2",), 12: ("cnn3",),
    15: ("cnn2",), 16: ("mil",), 19: ("mil",), 25: ("cnn2", "cnn25"),
    26: ("cnn2",), 27: ("cnn2", "cnn25"), 28: ("cnn3",), 29: ("cnn2",),
    30: ("mil",), 31: ("transformer",), 34: ("mil",), 35: ("cnn2",),
    36: ("cnn3",), 37: ("cnn25",), 38: ("cnn3",), 39: ("cnn3",),
    41: ("mil",), 42: ("cnn25", "cnn3"),
}
LABELS.update(cnn2="2D CNN", cnn25="2.5D CNN", cnn3="3D CNN", mil="注意力 MIL",
              transformer="Transformer MIL", unet="2D U-Net")
SURVIVAL = {14, 26, 27, 39, 40, 41, 42}
MULTI = {19, 20, 35}


@lru_cache
def _directory_ids():
    items = json.loads((workspace.ROOT / "solutions/_mapping.json").read_text(encoding="utf-8"))["items"]
    return {row["dir"]: row["no"] for row in items}


def number(pid):
    return _directory_ids().get(pid)


def design(pid):
    n = number(pid)
    if n not in DESIGNS:
        return None
    title, inputs, gap = DESIGNS[n]
    task = {22: "分割评估", 23: "无监督聚类", 24: "暴露关联"}.get(n, "二分类")
    if n in SURVIVAL:
        task = "生存分析"
    if n in MULTI:
        task = "四分类"
    question = {22: "在未参与训练的患者中，U-Net 分割与人工勾画的一致性如何？",
                23: "病理缩略图的颜色分布能否形成可区分的亚群？",
                24: "模拟轨迹中，动态暴露与结局的校正关联有多强？"}.get(n)
    terms = "、".join(LABELS[k] for k in [*inputs.split(), *NETWORKS.get(n, ())] if k in LABELS)
    if not question:
        question = f"{terms}特征对{task}结局的区分能力如何？"
        if inputs != "clinical":
            question += "与临床基线相比，联合模型有多少增益？"
    clinical, validation = validation_plan(n)
    return dict(no=n, title=title, task=task, question=question, gap=gap,
                clinical=clinical, validation=validation,
                inputs=terms or ("CT 掩膜" if n == 22 else "模拟轨迹"),
                source="工程自带模拟队列" if n == 24 else "Kunai 医工研究示例库")


def validation_plan(n):
    if n in SURVIVAL:
        return ("明确随访起点、目标事件、删失规则和预测时点。",
                "以临床 Cox 模型为基线，报告 C 指数、时间依赖校准和留出中心表现。")
    if n == 22:
        return ("按患者确定目标病灶和参考勾画，记录阅片者分歧。",
                "对照人工勾画与自动分割，报告 Dice、边界误差和小病灶失败例。")
    if n == 23:
        return ("预先指定病理亚型与临床表型，独立复核分群。",
                "按患者汇总切片，评估重抽样聚类稳定性和染色批次效应。")
    if n == 24:
        return ("明确暴露窗口、目标结局与潜在混杂因素。",
                "比较静态与动态暴露定义，评估轨迹缺失对效应估计的影响。")
    if n in MULTI:
        return ("核实各组的参考诊断与临床处置差异，记录各类样本数。",
                "按患者隔离训练和验证，报告混淆矩阵、逐类召回率和宏平均指标。")
    return ("定义入组时间、参考诊断与拟改变的临床决策，限定可用检查时点。",
            "在同一留出队列比较临床基线和候选模型，报告区分度、校准和净获益。")


def display_name(value):
    return re.sub(r"onekey(?:net(?:ultra)?|style|web|ds)?", "Kunai", value, flags=re.I)


def data_root():
    local = workspace.ROOT / "_data" / "datasets" / "kunai-cohort"
    override = os.environ.get("KUNAI_COHORT_DIR") or os.environ.get("KUNAI_ONEKEY_DS")
    if override:
        root = Path(override)
    elif (local / "kunai-manifest.json").is_file():
        root = local
    else:
        from ..tools.feature_scan import COMP_ROOT
        root = COMP_ROOT.parent / "OnekeyDS"
    try:
        available = root.is_dir()
    except OSError:                 # Linux 上 Windows 风格路径可能报 EACCES 而非 ENOENT
        available = False
    if not available:
        raise ValueError("未找到研究示例数据（Kunai 医工研究示例库）。"
                         "请在服务器部署示例数据并设置 KUNAI_COHORT_DIR")
    return root


def required_data(pid):
    """该编号方案的本机示例需要的数据（相对数据根目录），用来判断服务器是否已部署。"""
    n = number(pid)
    if n not in DESIGNS or n == 24:
        return []
    if n == 23:
        return ["CT/label_multicenter.csv", "multi_modal_omics/pathology"]
    taskfile = ("CT/label.csv" if n == 1 else "CT/survival.csv" if n in SURVIVAL
                else "CT/label_multiclass_multicenter.csv" if n in MULTI
                else "CT/label_multicenter.csv")
    needed = [taskfile, "CT/clinical.csv"]
    for key in [*DESIGNS[n][1].split(), *NETWORKS.get(n, ())]:
        if key == "rad":
            needed.append("CT/rad_features.csv")
        elif key == "text":
            needed.append("complaint.csv")
        elif key in ("slide", "mil", "transformer"):
            needed.append("multi_modal_omics/pathology")
        elif key == "us":
            needed.append("multi_modal_omics/US")
        elif key in ("slice", "stack", "volume", "inside", "ring", "habitat", "mask",
                     "cnn2", "cnn25", "cnn3", "unet"):
            needed += ["CT/images", "CT/masks"]
    return list(dict.fromkeys(needed))


def example_status(pid):
    """本机是否具备运行该方案示例的数据；缺失时给出中文原因，供界面禁用入口。"""
    if number(pid) == 24:
        return {"example_ready": True, "example_reason": ""}
    try:
        root = data_root()
    except ValueError as exc:
        return {"example_ready": False, "example_reason": str(exc)}
    missing = [rel for rel in required_data(pid) if not (root / rel).exists()]
    if missing:
        return {"example_ready": False,
                "example_reason": "本机缺少该方案的示例数据：" + "、".join(missing)}
    return {"example_ready": True, "example_reason": ""}


def _thumbnail(path):
    from io import BytesIO
    from tifffile import TiffFile
    from PIL import Image
    # SVS 主图可为 JPEG2000，配套文件的第 2 页是分条存储的 JPEG 缩略图。
    strips = []
    with TiffFile(path) as slide:
        thumb = slide.pages[1]
        for offset, size in zip(thumb.dataoffsets, thumb.databytecounts):
            slide.filehandle.seek(offset)
            raw = slide.filehandle.read(size)
            if thumb.jpegtables:
                raw = thumb.jpegtables[:-2] + raw[2:]
            with Image.open(BytesIO(raw)) as strip:
                strips.append(np.asarray(strip.convert("RGB")))
        return Image.fromarray(np.vstack(strips)[:thumb.imagelength])


def _features(kind, files):
    if kind == "slide":
        image = _thumbnail(files[0])
        image.thumbnail((128, 128))
        rgb = np.asarray(image, dtype=float).reshape(-1, 3)
        return [*rgb.mean(0), *rgb.std(0), *np.percentile(rgb, 25, axis=0)]
    import nibabel as nib
    x, mask = (np.asarray(nib.load(f).dataobj) for f in files)
    mask = mask > 0
    if x.shape != mask.shape or not mask.any():
        raise ValueError("图像与勾画尺寸不匹配或掩膜为空")
    if kind == "us":
        return _stats(x[mask])
    from scipy.ndimage import binary_dilation
    # 最大标注层及邻层；瘤周仅按体素计算，报告中明确单位。
    z = int(mask.sum(axis=(0, 1)).argmax())
    inside = x[mask].astype(float)
    threshold = np.median(inside)
    stack = x[:, :, max(0, z-1):z+2]
    return {**_stats_dict("slice", x[:, :, z]), **_stats_dict("stack", stack),
            **_stats_dict("volume", x), **_stats_dict("inside", inside),
            **_stats_dict("ring", x[binary_dilation(mask, iterations=2) & ~mask]),
            **_stats_dict("habitat", inside[inside <= threshold]),
            **_stats_dict("habitat_high", inside[inside > threshold])}


def _stats(x):
    if not x.size:
        return [0.0] * 5
    return [float(x.mean()), float(x.std()), *np.percentile(x, [10, 50, 90])]


def _stats_dict(key, x):
    return {f"{key}_{i}": v for i, v in enumerate(_stats(x))}


def image_table(root, kind, ids):
    base = root / {"slide": "multi_modal_omics/pathology", "us": "multi_modal_omics/US",
                   "ct": "CT"}[kind]
    sources = {}
    digest = hashlib.sha256(str(base).encode())
    for key in ids:
        files = [base / (key.removesuffix(".nii.gz") + ".svs")] if kind == "slide" else [
            base / folder / key for folder in ("images", "masks")]
        if all(f.is_file() for f in files):
            sources[key] = files
            for f in files:
                stat = f.stat()
                digest.update(f"{f.name}:{stat.st_size}:{stat.st_mtime_ns}".encode())
    cache = workspace.STATE / "_features" / f"v1-{kind}-{digest.hexdigest()}.json"
    if not cache.exists():
        cache.parent.mkdir(parents=True, exist_ok=True)
        features = {key: _features(kind, paths) for key, paths in sources.items()}
        workspace._write_json(cache, features)
    return pd.DataFrame.from_dict(json.loads(cache.read_text(encoding="utf-8")), orient="index")



def _load(root, filename):
    return pd.read_csv(root / filename, dtype={"ID": str}).set_index("ID", verify_integrity=True)


def _prediction(n, root):
    from sklearn.preprocessing import StandardScaler
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import train_test_split

    survival = n in SURVIVAL
    multi = n in MULTI
    taskfile = "CT/label.csv" if n == 1 else "CT/label_multicenter.csv"
    if survival:
        taskfile = "CT/survival.csv"
    elif multi:
        taskfile = "CT/label_multiclass_multicenter.csv"
    cohort = _load(root, taskfile)
    if n == 1:
        train, _ = train_test_split(cohort.index, test_size=0.2, random_state=42, stratify=cohort.label)
        cohort["group"] = np.where(cohort.index.isin(train), "train", "val")
    tables = {"clinical": _load(root, "CT/clinical.csv")}
    sources = [taskfile, "CT/clinical.csv"]
    methods = []
    for key in DESIGNS[n][1].split():
        if key == "clinical":
            continue
        if key == "rad":
            tables[key] = _load(root, "CT/rad_features.csv")
            sources.append("CT/rad_features.csv")
        elif key == "text":
            tables[key] = _load(root, "complaint.csv")[["input"]]
            sources.append("complaint.csv")
        elif key in ("slide", "us"):
            tables[key] = image_table(root, key, cohort.index)
            sources.append("multi_modal_omics/" + ("pathology" if key == "slide" else "US"))
            methods.append("SVS 缩略图 RGB 均值、标准差和下四分位数" if key == "slide" else "超声标注区灰度统计")
        else:
            if "CT/images + masks" not in sources:
                ct = image_table(root, "ct", cohort.index)
                sources.append("CT/images + masks")
                methods.append("CT 灰度均值、标准差和第 10、50、90 百分位数")
            tables[key] = ct.filter(regex="^" + key + "_")
            methods.append({"habitat": "按区内灰度中位数二分", "ring": "向外扩张两体素的环带",
                            "inside": "标注内区域", "volume": "完整体积", "slice": "标注面积最大层",
                            "stack": "最大层及相邻层"}[key])
    ids = cohort.index
    for table in tables.values():
        ids = ids.intersection(table.dropna().index, sort=False)
    data = cohort.loc[ids]
    if not data.group.isin(["train", "val", "test"]).all() or data.group.nunique() != 2:
        raise ValueError("请确认 group 仅含 train 及一个明确的留出组（val 或 test）")
    train = data.group.eq("train").to_numpy()
    valid = ~train
    if not train.any() or not valid.any():
        raise ValueError("可配对数据缺少训练集或验证集")
    features = {}
    for key, table in tables.items():
        frame = table.loc[ids]
        if key == "text":
            from sklearn.feature_extraction.text import TfidfVectorizer
            vectorizer = TfidfVectorizer(analyzer="char", ngram_range=(1, 2), max_features=128)
            vectorizer.fit(frame.input[train])
            features[key] = vectorizer.transform(frame.input).toarray()
            methods.append("训练集字符 TF-IDF，最多 128 维")
        elif n == 2:
            features[key] = frame.to_numpy()
        else:
            features[key] = StandardScaler().fit(frame[train]).transform(frame)
    training = []
    for key in NETWORKS.get(n, ()):
        from .study_networks import learn
        embedding, log = learn(key, root, data, train)
        features[key] = StandardScaler().fit(embedding[train]).transform(embedding)
        log["name"] = LABELS[key]
        training.append(log)
    if training:
        if "slide" in tables:
            methods.append("SVS 缩略图缩放至 256×256，每例 64 个色彩统计向量，按患者弱监督聚合")
        else:
            methods.append("以人工标注最大层为中心裁剪 48×48 区域，降至 24×24，2D、2.5D、3D 分别取 1、3、8 层")
        models = "、".join(log["name"] for log in training)
        methods.append(f"{models} 在训练集从头训练 12 轮（{training[0]['loss']}，Adam，学习率 0.008），提取 12 维特征")
    if len(features) > 1:
        features["joint"] = np.column_stack(list(features.values()))
    rows = []
    idx = np.arange(valid.sum())
    rng = np.random.default_rng(42)
    resamples = rng.choice(idx, (200, len(idx)))
    estimates = {}
    diagnostics = {}
    binary = not survival and not multi
    if survival:
        from ..stats.calibration import brier_survival
        from ..stats.survpred import time_auc
        horizon = float(data.duration[train].median())
    selected = []
    for key, x in features.items():
        name = "联合" if key == "joint" else LABELS[key]
        if survival:
            from lifelines import CoxPHFitter
            from lifelines.utils import concordance_index
            keep = x[train].std(axis=0) > 1e-8
            matrix = pd.DataFrame(x[:, keep], index=ids).add_prefix("x")
            fit = CoxPHFitter(penalizer=0.2).fit(matrix[train].join(data[["duration","event"]]),
                                                duration_col="duration", event_col="event")
            risk = fit.predict_partial_hazard(matrix[valid]).to_numpy()
            duration = data.duration.to_numpy()[valid]
            event = data.event.to_numpy()[valid]

            def score(i):
                return concordance_index(duration[i], -risk[i], event[i])
        else:
            y = data.label.to_numpy()
            if n == 2:
                from sklearn.model_selection import GridSearchCV, StratifiedKFold
                from sklearn.pipeline import make_pipeline
                folds = StratifiedKFold(5, shuffle=True, random_state=42)
                search = GridSearchCV(make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)),
                                      {"logisticregression__C": [0.01, 0.1, 1.0, 10.0]}, cv=folds, scoring="roc_auc")
                model = search.fit(x[train], y[train]).best_estimator_
                selected.append(f"{name} C={model[-1].C}")
            else:
                model = LogisticRegression(max_iter=1000, C=0.1).fit(x[train], y[train])
            proba = model.predict_proba(x[valid])
            truth = y[valid]

            def score(i):
                if multi:
                    return roc_auc_score(truth[i], proba[i], multi_class="ovr", average="macro")
                return roc_auc_score(truth[i], proba[i, 1])
        samples = np.full(len(resamples), np.nan)
        for j, sample in enumerate(resamples):
            try:
                samples[j] = score(sample)
            except (ValueError, ZeroDivisionError):
                continue
        estimates[key] = samples
        lower, upper = np.nanpercentile(samples, [2.5, 97.5])
        rows.append([name, score(idx), lower, upper, matrix.shape[1] if survival else x.shape[1]])
        if binary:
            from ..stats.prediction import _calibration, _dca
            rows[-1].append(np.mean((truth - proba[:, 1]) ** 2))
            if key in ("clinical", "joint"):
                diagnostics[key] = {
                    "calibration": _calibration(truth, proba[:, 1], n_bins=5).to_dict("records"),
                    "dca": _dca(truth, proba[:, 1], np.linspace(0.05, 0.5, 46)).to_dict("records"),
                }
        elif multi:
            from sklearn.metrics import recall_score
            rows[-1].extend(recall_score(truth, model.predict(x[valid]), labels=model.classes_,
                                          average=None, zero_division=0))
        else:
            survival_prob = fit.predict_survival_function(matrix[valid], times=[horizon]).to_numpy().T
            auc = time_auc(duration, event, risk, [horizon])
            brier = brier_survival(duration, event, survival_prob, [horizon])
            rows[-1].extend([auc.auc.iloc[0], brier.brier.iloc[0]])
    metric = "C-index" if survival else ("宏平均 AUC" if multi else "AUC")
    fit_desc = "惩罚 Cox 模型（0.2）" if survival else "L2 Logistic 回归（C=0.1）"
    extra_columns = []
    if selected:
        fit_desc = "L2 Logistic 回归，在训练集内分层五折按 AUC 选参（" + "，".join(selected) + "）"
    if binary:
        extra_columns = ["Brier"]
        methods.append("留出集计算 Brier 分数、五组校准与探索性决策曲线（阈值 5% 至 50%）")
    elif multi:
        extra_columns = [f"召回率 {label}" for label in model.classes_]
        methods.append("按最大预测概率分配类别，报告逐类召回率")
    else:
        extra_columns = [f"AUC(t={horizon:g})", f"Brier(t={horizon:g})"]
        methods.append(f"探索性评估时点取训练集随访时长中位数 {horizon:g}（原表单位），"
                       "留出集用删失逆概率加权计算时间依赖 AUC 和 Brier 分数")
    split = "分层随机留出 20%" if n == 1 else "采用原表 group 划分"
    method = "。".join([split, *methods, f"训练集拟合标准化与{fit_desc}",
                        "留出集按个体重采样 200 次估计 95% 区间，随机种子 42"])
    summary = f"原始 {len(cohort)} 例，配对纳入 {len(ids)} 例，训练 {train.sum()} 例，留出 {valid.sum()} 例"
    outcome = data.event if survival else data.label
    counts = [f"{k} 组 {sum(outcome[train] == k)}/{sum(outcome[valid] == k)}"
              for k in sorted(outcome.unique())]
    summary += "。按" + ("事件状态" if survival else "结局标签") + "统计（训练/留出）" + "，".join(counts)
    if len(rows) > 1:
        differences = estimates["joint"] - estimates["clinical"]
        lower, upper = np.nanpercentile(differences, [2.5, 97.5])
        summary += (f"。联合模型相对临床基线的 {metric} 变化 {rows[-1][1]-rows[0][1]:+.3f}"
                    f"（配对 95% 区间 {lower:+.3f} 至 {upper:+.3f}，有效重采样 {np.isfinite(differences).sum()} 次）")
    return dict(columns=["模型", metric, "95% 下限", "95% 上限", "维数", *extra_columns],
                 rows=rows, training=training, diagnostics=diagnostics,
                 source="Kunai 医工研究示例库 · " + "、".join(sources), summary=summary, method=method)


def _special(n, root):
    if n == 24:
        # 旧工程使用同目录的绝对导入，在独立进程运行以免覆盖应用模块。
        program = ("import train, json\nr = train.run_pipeline()\n"
                   "print(json.dumps([r[k] for k in ['n_subj','or_adj','or_adj_lo','or_adj_hi']]))")
        path = workspace.ROOT / "solutions" / next(k for k, v in _directory_ids().items() if v == n)
        proc = subprocess.run([sys.executable, "-c", program], cwd=path, capture_output=True,
                              check=True, timeout=180)
        size, odds, low, high = json.loads(proc.stdout.splitlines()[-1])
        return dict(source="sol24 自带模拟轨迹", method="原工程 run_pipeline，动态暴露与校正 Logistic 回归",
                    summary=f"模拟 {size} 人。区间由原工程回归模型估计",
                    columns=["模型", "OR", "95% 下限", "95% 上限"], rows=[["校正模型", odds, low, high]])
    cohort = _load(root, "CT/label_multicenter.csv")
    if n == 23:
        from sklearn.cluster import KMeans
        from sklearn.preprocessing import StandardScaler
        from sklearn.metrics import silhouette_score
        x = StandardScaler().fit_transform(image_table(root, "slide", cohort.index))
        rows = []
        for k in (2, 3, 4):
            labels = KMeans(n_clusters=k, n_init=10, random_state=42).fit_predict(x)
            rows.append([f"{k} 簇", silhouette_score(x, labels), int(np.bincount(labels).min())])
        return dict(source="Kunai 医工研究示例库 · 病理切片", method="SVS 缩略图颜色统计，标准化后 K-means，随机种子 42",
                    summary=f"{len(x)} 张切片，探索性内部聚类评估",
                    columns=["聚类数", "轮廓系数", "最小簇样本数"], rows=rows)
    from .study_networks import segment
    return segment(root, cohort)


def compute(pid):
    from threadpoolctl import threadpool_limits
    profile = design(pid)
    if not profile:
        raise ValueError("该方案没有配套的编号工程")
    n = profile["no"]
    if n in NETWORKS or n == 22:
        # 先加载 PyTorch，确保首次运行也受线程限制。
        from . import study_networks  # noqa: F401
    root = None if n == 24 else data_root()
    try:
        with threadpool_limits(limits=1):
            result = _special(n, root) if n in (22, 23, 24) else _prediction(n, root)
    except FileNotFoundError as exc:
        missing = str(exc.filename or "")
        if root is not None:
            try:
                missing = Path(missing).resolve().relative_to(root.resolve()).as_posix()
            except (ValueError, OSError):
                pass
        raise ValueError(f"研究示例数据缺少文件：{missing}（该方案所需的示例数据尚未部署到服务器）") from exc
    result["rows"] = [[round(float(v), 5) if isinstance(v, (float, np.floating)) else v
                       for v in row] for row in result["rows"]]
    return {**profile, **result, "time": time.strftime("%Y-%m-%d %H:%M:%S")}



def latest(pid):
    path = workspace.STATE / pid / "study" / "latest.json"
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
        if number(pid) and report.get("source"):
            report["source"] = display_name(report["source"])
        return report
    except (OSError, ValueError):
        return None


def _figure(result, target):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    from ..core import fonts

    # 用统一字体栈（含 Linux 上 matplotlib 实际登记的 Noto Sans CJK JP 等回退），
    # 不能只按 Noto Sans CJK SC 等单个族名查，否则服务器上会退回 DejaVu 变成方框。
    fonts.set_font("zh")
    frame = Figure(figsize=(7.5, 1.55 + len(result["rows"]) * 0.46), layout="constrained")
    FigureCanvasAgg(frame)
    ax = frame.subplots()
    rows = result["rows"]
    for i, row in enumerate(rows):
        if result["columns"][2:4] == ["95% 下限", "95% 上限"]:
            ax.plot(row[2:4], [i, i], color="#529d99", linewidth=2)
        ax.scatter(row[1], i, color="#433584", s=42, zorder=2)
        ax.annotate(f"{row[1]:.3f}", (row[1], i), xytext=(0, 7),
                    textcoords="offset points", ha="center", size=9)
    ax.set_yticks(range(len(rows)), [str(row[0]) for row in rows])
    ax.set_ylim(len(rows)-0.45, -0.85)
    ax.margins(x=0.15)
    ax.set_xlabel(result["columns"][1] + "   /   Local example")
    ax.spines[["right", "top", "left"]].set_visible(False)
    ax.grid(axis="x", alpha=0.18)
    frame.savefig(target, dpi=300)


def _validation_figure(diagnostics, target):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    from ..core import fonts

    fonts.set_font("zh")
    fig = Figure(figsize=(9, 3.5), layout="constrained")
    FigureCanvasAgg(fig)
    cal, dca = fig.subplots(1, 2)
    cal.plot([0, 1], [0, 1], "--", color="#8794a7", label="Ideal")
    reference = pd.DataFrame(diagnostics["clinical"]["dca"])
    dca.plot(reference.threshold, reference.net_benefit_all, "--", color="#8794a7", label="Treat all")
    dca.axhline(0, color="#333333", lw=0.9, label="Treat none")
    for key, points in diagnostics.items():
        color = "#137d79" if key == "clinical" else "#55369a"
        bins = pd.DataFrame(points["calibration"])
        curve = pd.DataFrame(points["dca"])
        cal.plot(bins.predicted, bins.observed, "o-", color=color, label=key.title())
        dca.plot(curve.threshold, curve.net_benefit_model, color=color, label=key.title())
    cal.set(xlabel="Predicted probability", ylabel="Observed proportion", title="Calibration")
    dca.set(xlabel="Threshold probability", ylabel="Net benefit", title="Decision curve")
    for axis in (cal, dca):
        axis.grid(alpha=0.15)
        axis.legend(frameon=False, fontsize=8)
    fig.savefig(target, dpi=300)


def publish(pid, result):
    root = workspace.STATE / pid / "study"
    root.mkdir(parents=True, exist_ok=True)
    result = dict(result, run=str(time.time_ns()), pid=pid)
    frame = pd.DataFrame(result["rows"], columns=result["columns"])
    figures = ["![图 1 · 本地示例结果](figure.png)"]
    if result.get("diagnostics"):
        figures.append("![图 2 · 留出集校准与决策曲线](validation.png)")
    manuscript = "\n\n".join([
        "# " + result["title"] + " · 研究初稿", "> 本地示例，供复算和方案讨论。 " + result["time"],
        "## 研究目的", result["question"], "## 数据与方法", result["source"], result["method"],
        "## 临床终点与工程验证计划", result.get("clinical", "明确研究对象、主要终点与测量时间窗。"),
        result.get("validation", "记录输入版本、对照方法、误差来源与独立验证结果。"),
        "## 结果", result["summary"], frame.to_markdown(index=False, floatfmt=".4f"),
        *figures, "## 讨论与局限", result["gap"],
        "## 投稿前核对", "- [ ] 核实队列来源、入排标准、伦理审批与授权\n"
        "- [ ] 预先指定主要终点、缺失值处理和验证方案\n"
        "- [ ] 检查样本独立性、偏倚、敏感性及不确定性\n"
        "- [ ] 核实引用、数据可用性、作者贡献与利益冲突",
        "复算记录见 result.json，图表对应同一次运行。"])
    with tempfile.TemporaryDirectory(dir=root) as folder:
        stage = Path(folder) / "report"
        stage.mkdir()
        (stage / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2,
                                                     allow_nan=False), encoding="utf-8")
        (stage / "draft.md").write_text(manuscript, encoding="utf-8")
        frame.to_csv(stage / "metrics.csv", index=False, encoding="utf-8-sig")
        _figure(result, stage / "figure.png")
        files = ["draft.md", "figure.png", "metrics.csv", "result.json"]
        if result.get("diagnostics"):
            _validation_figure(result["diagnostics"], stage / "validation.png")
            files.append("validation.png")
        with zipfile.ZipFile(stage / "study.zip", "w", zipfile.ZIP_DEFLATED) as bundle:
            for filename in files:
                bundle.write(stage / filename, filename)
        stage.rename(root / result["run"])
        workspace._write_json(root / "latest.json", result)
    return result



def coverage(skills):
    """读取原库清单和当前已上架技能；映射表示相关能力，保留未对齐的条目。"""
    inventory = json.loads((workspace.ROOT / "kunai_std/docs/feature_inventory.json").read_text(encoding="utf-8"))
    ids = {n: pid for pid, n in _directory_ids().items() if (workspace.SOLUTIONS / pid).is_dir()}
    items = []
    for item in inventory["solutions"]:
        n = int(re.match(r"sol(\d+)", item["sol"], re.I)[1])
        target = {6: 30, 40: 34, 42: None}.get(n, n)
        pid = ids.get(target)
        gap = DESIGNS[target][2] if pid else "本地未找到对应编号工程"
        steps = [display_name(s["file"]) for s in item["steps"]]
        if n == 42:
            gap = "仅有相关模板，缺少机制分析原工程"
            steps.extend(["bioexpression.py", "plot_distribution.py"])
        if n == 40:
            gap = "多输入多输出网络仍需训练与验证"
        items.append(dict(group="comp9", name=display_name(item["sol"]), pid=pid,
                          target=DESIGNS[target][0] if pid else "", gap=gap,
                          template="rad_mech_dx" if n == 42 else "", steps=steps))
    items.sort(key=lambda row: int(re.match(r"sol(\d+)", row["name"], re.I)[1]))
    links = {0: ("bioimage-analysis", 22), 1: ("scikit-learn", 1),
             2: ("clinical-research-stats-workbench", 32), 3: ("scikit-learn", 4),
             4: ("pytorch-lightning", 5), 5: ("bioimage-analysis", 22),
             6: ("shap", 15), 7: ("scikit-survival", 14),
             8: ("clinical-research-stats-workbench", None), 10: ("", None)}
    for group, bundle in inventory["components"].items():
        n = int(re.match(r"comp(\d+)", group)[1])
        for book in bundle["notebooks"]:
            name = Path(book["file"]).stem
            skill, target = links[n]
            if "GNN" in name:
                skill = "torch-geometric"
            elif "Stable Diffusion" in name:
                skill = "stable-diffusion-image-generation"
            elif "生存" in name or "Cox" in name:
                skill, target = "scikit-survival", 14
            elif "多分类" in name:
                skill, target = "scikit-learn", 20
            elif "文本" in name:
                skill, target = "scikit-learn", 33
            elif "降维" in name:
                skill, target = "umap-learn", 23
            elif "Grad-CAM" in name:
                skill = "pytorch-lightning"
            elif n == 6 and "SHAP" not in name:
                skill = "statsmodels"
            elif "多实例" in name or "多Instance" in name:
                skill, target = "pytorch-lightning", 41
            elif "Transformer融合" in name:
                skill, target = "pytorch-lightning", 31
            elif "OnekeyNet" in name or "视频教程" in name or name in {
                    "key2", "OnekeyStyle预览", "HumanBoost", "计算无监督ITH Score", "生成伪多中心数据"}:
                skill, target = "", None
            if skill not in skills:
                skill = ""
            items.append(dict(group=f"comp{n}", name=display_name(name), skill=skill, pid=ids.get(target),
                              target=DESIGNS[target][0] if target in ids else "",
                              gap="同类工具，原流程待核验" if skill else "未匹配专用技能"))
    for filename in ("denseatten.py", "OKNB.py", "SDNNA.py"):
        items.append(dict(group="comp10", name=filename, kind="module", skill="", pid=None,
                          target="", gap="未匹配独立 Python 模块"))
    return dict(items=items, skills=len(skills))


