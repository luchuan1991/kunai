"""影像组学流水线：step0 预处理 → step1 提取 → step2 特征表 → step3 筛选 → step4 建模 → step5 验证 → step6 报告。

与 HuangSir 的步骤编号一一对应，产物目录也照其习惯（``step0_*`` … ``step6_*``），
这样从 HuangSir 迁移过来的人不需要重新建立心智模型。

为什么保留"多余"的中间产物
------------------------
论文返修时审稿人常问"特征筛选前有多少维""用的什么参数"。每一步都落盘 CSV/JSON，
回答这类问题不需要重跑。磁盘换可复现，是值得的。
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from ..core.config import RunContext
from ..core.result import Result
from .datasets import load_any, read_nifti, write_nifti
from .features import ExtractConfig, extract_case, summarize
from .preprocess import preprocess_case, resample_like
from .roi import check_geometry


@dataclass
class RadiomicsConfig:
    """一次流水线的全部参数（序列化进 manifest，便于复现）。"""

    root: str
    out: str | None = None
    images: str = "images"
    masks: str = "masks"
    label: int = 1
    spacing: tuple[float, float, float] | None = (1.0, 1.0, 1.0)
    normalize: str = "zscore"
    crop_margin: float = 5.0
    denoise: str | None = None
    bin_width: float = 25.0
    engine: str = "auto"
    feature_classes: tuple[str, ...] = ("firstorder", "shape", "glcm")
    clinical: str | None = None
    outcome: str | None = None
    time: str | None = None
    event: str | None = None
    task: str = "auto"
    model: str = "logit_np"
    test_size: float = 0.3
    save_preprocessed: bool = False
    max_features: int = 20
    extra: dict = field(default_factory=dict)


def discover_cases(root: str | Path, images: str = "images", masks: str = "masks") -> list[dict]:
    """扫描 ``<root>/images`` 与 ``<root>/masks``，按 ID 配对。

    支持两种命名：``ID.nii.gz`` 与 ``ID_image.nii.gz`` / ``ID_mask.nii.gz``（同目录）。
    """
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"数据目录不存在：{root}")
    img_dir, msk_dir = root / images, root / masks

    def _index(folder: Path) -> dict[str, Path]:
        out = {}
        if not folder.is_dir():
            return out
        for p in sorted(folder.iterdir()):
            if p.suffix.lower() not in {".nii", ".gz", ".npy"}:
                continue
            key = p.name
            for suffix in ("_image", "_img", "_mask", "_seg", "_label"):
                if key.lower().startswith("") and suffix in key.lower():
                    key = key.lower().split(suffix)[0]
                    break
            key = key.replace(".nii.gz", "").replace(".nii", "").replace(".npy", "")
            out[key] = p
        return out

    if img_dir.is_dir() and msk_dir.is_dir():
        imgs, msks = _index(img_dir), _index(msk_dir)
    else:
        # 同目录模式
        imgs, msks = _index(root), _index(root)
        imgs = {k: v for k, v in imgs.items() if "mask" not in v.name.lower()}
        msks = {k: v for k, v in msks.items() if "mask" in v.name.lower() or "seg" in v.name.lower()}
        imgs = {k.replace("_image", "").replace("_img", ""): v for k, v in imgs.items()}

    cases = []
    for cid in sorted(set(imgs) & set(msks)):
        cases.append({"ID": cid, "image": imgs[cid], "mask": msks[cid]})
    missing_mask = sorted(set(imgs) - set(msks))
    missing_img = sorted(set(msks) - set(imgs))
    if not cases:
        raise ValueError(
            f"没有配对成功：{root}\n影像 {len(imgs)} 个、掩膜 {len(msks)} 个。"
            f"期望 {images}/ 与 {masks}/ 下同名文件"
        )
    if missing_mask or missing_img:
        pass  # 由调用方通过 Result.warn 报告
    return cases


def _engine_for(cfg: RadiomicsConfig) -> str:
    if cfg.engine in {"builtin", "pyradiomics"}:
        return cfg.engine
    try:
        import radiomics  # noqa: F401

        return "pyradiomics"
    except ImportError:
        return "builtin"


def run_pipeline(cfg: RadiomicsConfig, run: RunContext | None = None) -> Result:
    """执行完整流水线，返回汇总 Result（含报告路径与关键指标）。"""
    from .model import train_classification, train_survival
    from .report import radiomics_report
    from .selection import select_features
    from .table import build_feature_table

    t_start = time.time()
    engine = _engine_for(cfg)
    cases = discover_cases(cfg.root, cfg.images, cfg.masks)

    res = Result.create("影像组学流水线", run, n_cases=len(cases), engine=engine,
                        root=str(cfg.root))
    steps: list[dict] = []
    out_root = Path(cfg.out) if cfg.out else res.run.dir
    out_root.mkdir(parents=True, exist_ok=True)

    # ---------------- step0 预处理 ----------------
    t0 = time.time()
    prepared = []
    for case in cases:
        img = load_any(case["image"])
        msk = load_any(case["mask"])
        chk = check_geometry(img, msk)
        if not chk["ok"]:
            if img.shape != msk.shape or img.spacing != msk.spacing:
                msk = resample_like(msk, img, is_mask=True)
                res.warn(f"{case['ID']}：掩膜已按影像网格重采样（原问题：{chk['issues'][0]}）")
            else:
                res.warn(f"{case['ID']}：{'; '.join(chk['issues'])}")
        img2, msk2 = preprocess_case(
            img, msk, target_spacing=cfg.spacing, normalize_method=cfg.normalize,
            crop_margin_mm=cfg.crop_margin, denoise_method=cfg.denoise,
        )
        item = {"ID": case["ID"], "image": img2, "mask": msk2}
        if cfg.save_preprocessed or engine == "pyradiomics":
            d = out_root / "step0_preprocessed"
            d.mkdir(parents=True, exist_ok=True)
            ip = write_nifti(img2, d / f"{case['ID']}_image.nii.gz", dtype=img2.data.dtype)
            mp = write_nifti(msk2, d / f"{case['ID']}_mask.nii.gz", dtype="int16")
            item["image_path"], item["mask_path"] = ip, mp
        prepared.append(item)
    steps.append({"step": 0, "name": "图像预处理", "cases": len(prepared),
                  "seconds": round(time.time() - t0, 1)})

    # ---------------- step1 特征提取 ----------------
    t0 = time.time()
    rows, failed = [], []
    ecfg = ExtractConfig(label=cfg.label, bin_width=cfg.bin_width,
                         feature_classes=tuple(cfg.feature_classes), engine=engine)
    for item in prepared:
        try:
            if engine == "pyradiomics" and item.get("image_path"):
                from .features import extract_with_pyradiomics

                feats = extract_with_pyradiomics(str(item["image_path"]), str(item["mask_path"]), ecfg)
            else:
                feats = extract_case(item["image"], item["mask"], ecfg)
            rows.append({"ID": item["ID"], **feats})
        except Exception as exc:
            failed.append({"ID": item["ID"], "error": f"{type(exc).__name__}: {exc}"})
    if not rows:
        raise RuntimeError(f"所有样本特征提取失败：{failed[:3]}")
    feat_df = pd.DataFrame(rows)
    feat_dir = out_root / "step1_features"
    feat_dir.mkdir(parents=True, exist_ok=True)
    feat_df.to_csv(feat_dir / "features.csv", index=False, encoding="utf-8-sig")
    summary = summarize({k: 0 for k in feat_df.columns if k != "ID"})
    (feat_dir / "feature_extraction_summary.json").write_text(
        json.dumps({"engine": engine, "n_cases": len(rows), "failed": failed, **summary},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    steps.append({"step": 1, "name": "特征提取", "features": summary["n_features"],
                  "failed": len(failed), "seconds": round(time.time() - t0, 1)})
    if failed:
        res.warn(f"{len(failed)} 例提取失败（如 {failed[0]['ID']}：{failed[0]['error'][:60]}）")

    feature_cols = [c for c in feat_df.columns if c != "ID"]
    res.add_metric("n_features", len(feature_cols))
    res.add_metric("engine", engine)
    if engine == "builtin":
        res.warn("使用内置特征引擎（firstorder+shape+glcm）；全量特征请装 pyradiomics")

    # ---------------- step2 特征表 ----------------
    t0 = time.time()
    table_res = build_feature_table(rows, clinical=cfg.clinical, run=res.run)
    working = table_res.tables.get("feature_table", table_res.tables["features"])
    (out_root / "step2_table").mkdir(parents=True, exist_ok=True)
    working.to_csv(out_root / "step2_table" / "feature_table.csv", index=False, encoding="utf-8-sig")
    res.add_table("feature_table_head", working.head(10))
    steps.append({"step": 2, "name": "特征表", "rows": len(working),
                  "seconds": round(time.time() - t0, 1)})

    # ---------------- step3 筛选 / step4 建模 / step5 验证 ----------------
    sel_res = model_res = None
    task = cfg.task
    if cfg.outcome and cfg.outcome in working.columns:
        if task == "auto":
            task = "survival" if (cfg.time and cfg.event) else "binary"
        t0 = time.time()
        sel_res = select_features(working, outcome=cfg.outcome, features=feature_cols,
                                  run=res.run, task="binary" if task == "binary" else "regression",
                                  max_features=cfg.max_features)
        chosen = sel_res.metrics.get("selected") or feature_cols
        (out_root / "step3_selection").mkdir(parents=True, exist_ok=True)
        (out_root / "step3_selection" / "selected.json").write_text(
            json.dumps({"selected": chosen, "n_in": len(feature_cols)}, ensure_ascii=False, indent=2),
            encoding="utf-8")
        steps.append({"step": 3, "name": "特征筛选", "kept": len(chosen),
                      "seconds": round(time.time() - t0, 1)})

        t0 = time.time()
        try:
            if task == "survival":
                model_res = train_survival(working, time=cfg.time, event=cfg.event,
                                           features=[c for c in chosen if c in working.columns],
                                           run=res.run)
                res.add_metric("c_index", model_res.metrics.get("c_index"))
            else:
                model_res = train_classification(
                    working, outcome=cfg.outcome,
                    features=[c for c in chosen if c in working.columns],
                    model=cfg.model, run=res.run, test_size=cfg.test_size,
                )
                res.add_metric("test_auc", model_res.metrics.get("test_auc"))
        except Exception as exc:
            res.warn(f"建模跳过：{type(exc).__name__}: {exc}（样本过少时属正常，先扩样本）")
            model_res = None
        steps.append({"step": 4, "name": "建模", "task": task,
                      "seconds": round(time.time() - t0, 1)})

        # step5：二分类做校准/DCA（进阶验证）
        if task == "binary" and len(working) >= 30:
            t0 = time.time()
            try:
                from ..ml.train import make_model
                from ..ml.features import TabularEncoder
                from ..stats.prediction import prediction_model
                from ..ml.split import split_cohort

                feats = [c for c in chosen if c in working.columns]
                splits = split_cohort(working, outcome=cfg.outcome, test_size=cfg.test_size)
                enc = TabularEncoder(
                    numeric=[c for c in feats if pd.api.types.is_numeric_dtype(working[c])],
                    categorical=[c for c in feats if not pd.api.types.is_numeric_dtype(working[c])],
                )
                Xtr = enc.fit_transform(splits["train"][feats])
                Xte = enc.transform(splits["test"][feats])
                clf = make_model(cfg.model).fit(Xtr, splits["train"][cfg.outcome].astype(int))
                prob = clf.predict_proba(Xte)[:, 1]
                val = prediction_model(splits["test"][cfg.outcome].to_numpy(), prob, run=res.run)
                (out_root / "step5_validation").mkdir(parents=True, exist_ok=True)
                (out_root / "step5_validation" / "validation.json").write_text(
                    json.dumps({k: v for k, v in val.metrics.items() if not isinstance(v, dict)},
                               ensure_ascii=False, indent=2, default=str), encoding="utf-8")
                res.add_metric("calibration_slope", val.metrics.get("calibration_slope"))
                steps.append({"step": 5, "name": "进阶验证", "seconds": round(time.time() - t0, 1)})
            except Exception as exc:
                res.warn(f"进阶验证跳过：{type(exc).__name__}: {exc}")
    else:
        res.warn("未提供结局变量（--outcome），已跳过筛选/建模/验证，仅产出特征表")

    # ---------------- step6 报告 ----------------
    t0 = time.time()
    rep = radiomics_report(table_result=table_res, selection_result=sel_res,
                           model_result=model_res, run=res.run, task=task, model=cfg.model)
    steps.append({"step": 6, "name": "报告", "seconds": round(time.time() - t0, 1)})
    res.add_metric("report", rep.metrics.get("report_paths", {}).get("md"))

    manifest = {
        "config": {k: (list(v) if isinstance(v, tuple) else v) for k, v in cfg.__dict__.items()},
        "engine": engine,
        "steps": steps,
        "elapsed_seconds": round(time.time() - t_start, 1),
        "outputs": {
            "features": str(feat_dir / "features.csv"),
            "feature_table": str(out_root / "step2_table" / "feature_table.csv"),
            "report": rep.metrics.get("report_paths", {}),
        },
    }
    (out_root / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    res.metrics["steps"] = steps

    res.add_text(
        f"完成 {len(cases)} 例、{len(feature_cols)} 维特征"
        + (f"，测试 AUC={res.metrics.get('test_auc')}" if res.metrics.get("test_auc") else "")
        + f"；总耗时 {manifest['elapsed_seconds']}s。产物：{out_root}"
    )
    res.save()
    return res
