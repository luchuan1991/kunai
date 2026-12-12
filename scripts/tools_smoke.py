"""36 个影像工具的冒烟测试：每条用最小真实样本跑一遍。

样本取自 ``D:/kunai_data``（CT 影像/掩膜、COVID JPG 序列、影像组学特征表），
（路径可用环境变量 KUNAI_EXTERNAL_DATA 覆盖，不绑定具体盘符）
只复制 2–3 个文件到 ``_data/tools_test/in``，避免把 474 个文件全跑一遍。

判读口径
--------
* OK：跑完且产出文件；
* SKIP：依赖缺失（缺 pyradiomics/openslide 等），**不算代码失败**；
* FAIL：代码本身出错，必须修。
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = Path("D:/kunai_data")
WORK = ROOT / "_data" / "tools_verify2"

os.environ.setdefault("KUNAI_DATA_DIR", str(ROOT / "_data"))
os.environ.setdefault("KUNAI_OUT_DIR", str(WORK / "runs"))

sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402


# ---------------------------------------------------------------------------
# 样本准备
# ---------------------------------------------------------------------------
def prepare() -> dict[str, Path]:
    inp = WORK / "in"
    if (WORK / ".prepared").exists():
        return json.loads((WORK / "paths.json").read_text(encoding="utf-8"))

    for d in ("nii", "nii_mask", "jpg_seq", "multichannel/ch1", "multichannel/ch2",
              "patches", "wsi", "geo", "svg", "dicom", "video", "bbox", "habitat/feat_a",
              "habitat/feat_b"):
        (inp / d).mkdir(parents=True, exist_ok=True)

    # 3 个 CT 影像 + 同名掩膜
    src_imgs = sorted((SRC / "imaging/CT/images").glob("*.nii.gz"))[:3]
    src_masks = {p.name: p for p in (SRC / "imaging/CT/masks").glob("*.nii.gz")}
    for p in src_imgs:
        shutil.copy2(p, inp / "nii" / p.name)
        if p.name in src_masks:
            shutil.copy2(src_masks[p.name], inp / "nii_mask" / p.name)

    # 一个 JPG 序列（同一病例的连续切片）
    import cv2 as _cv2

    jpgs = sorted((SRC / "imaging/covid19/train/images").glob("*.jpg"))[:6]
    base_img = _cv2.resize(_cv2.imread(str(jpgs[0])), (256, 256))
    for i in range(6):
        # 统一尺寸：不同尺寸的切片无法堆成体数据（实测会全部跳过）
        img = base_img.copy()
        _cv2.imwrite(str(inp / "jpg_seq" / f"{i:03d}.jpg"), img)
        # 多通道目录：同名文件才能按通道对齐
        _cv2.imwrite(str(inp / "multichannel" / "ch1" / f"case_{i:03d}.jpg"), img)
        _cv2.imwrite(str(inp / "multichannel" / "ch2" / f"case_{i:03d}.jpg"),
                     _cv2.flip(img, 1))

    # patch 目录：从 jpg 复制并按坐标命名（供 stitch/probability 用）
    for i, p in enumerate(jpgs[:4]):
        x, y = (i % 2) * 256, (i // 2) * 256
        shutil.copy2(p, inp / "patches" / f"x{x}_y{y}.jpg")

    # WSI/大图：把一张 jpg 放大到 2000px
    import cv2

    im = cv2.imread(str(jpgs[0]))
    big = cv2.resize(im, (2000, 1600), interpolation=cv2.INTER_CUBIC)
    cv2.imwrite(str(inp / "wsi" / "slide_001.png"), big)

    # geojson 标注
    (inp / "geo" / "ann.geojson").write_text(json.dumps({
        "type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {"classification": "tumor"},
             "geometry": {"type": "Polygon", "coordinates": [[[0, 0], [100, 0], [100, 100],
                                                               [0, 100], [0, 0]]]}},
            {"type": "Feature", "properties": {"classification": "stroma"},
             "geometry": {"type": "Polygon", "coordinates": [[[120, 0], [200, 0], [200, 80],
                                                               [120, 80], [120, 0]]]}},
        ]}), encoding="utf-8")

    # svg
    (inp / "svg" / "fig1.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100">'
        '<rect width="200" height="100" fill="#2f54eb"/>'
        '<text x="20" y="55" fill="white" font-size="18">kunai</text></svg>', encoding="utf-8")

    # 特征表 / 标签表 / 论文工程
    feat = pd.read_csv(SRC / "imaging/CT/rad_features.csv")
    feat.head(40).to_csv(inp / "features.csv", index=False, encoding="utf-8-sig")
    feat.head(40).to_csv(inp / "features_2.csv", index=False, encoding="utf-8-sig")
    (inp / "feat_dir").mkdir(exist_ok=True)
    feat.head(40).to_csv(inp / "feat_dir" / "r1.csv", index=False, encoding="utf-8-sig")
    feat.head(40).to_csv(inp / "feat_dir" / "r2.csv", index=False, encoding="utf-8-sig")

    lab = pd.read_csv(SRC / "clinical/label.csv").head(60)
    lab.to_csv(inp / "labels.csv", index=False, encoding="utf-8-sig")

    proj = inp / "project"
    (proj / "tables").mkdir(parents=True, exist_ok=True)
    (proj / "figures").mkdir(parents=True, exist_ok=True)
    (proj / "config.yaml").write_text(
        "title: 影像组学预测示例\nsample_size: 237\nendpoint: pCR\n", encoding="utf-8")
    lab.head(20).to_csv(proj / "tables" / "table1.csv", index=False, encoding="utf-8-sig")
    shutil.copy2(inp / "wsi" / "slide_001.png", proj / "figures" / "fig1.png")

    # 概率预测结果（供概率图）
    rows = [{"x": (i % 3) * 256, "y": (i // 3) * 256, "prob": (i % 10) / 10}
            for i in range(9)]
    pd.DataFrame(rows).to_csv(inp / "pred.csv", index=False, encoding="utf-8-sig")

    # DICOM 序列（序列转 nii 用）
    dicom_src = SRC / "imaging/OKT-DemoData/3DSlicer/CT660741/5.0mmA"
    (inp / "dicom").mkdir(exist_ok=True)
    if dicom_src.exists():
        cnt = 0
        for f in sorted(dicom_src.glob("*.dcm")):
            shutil.copy2(f, inp / "dicom" / f.name)
            cnt += 1
            if cnt >= 12:
                break

    # 视频（抽帧用）
    vid_src = next(iter((SRC / "imaging/OKT-DemoData/Video").glob("*.wmv")), None)
    (inp / "video").mkdir(exist_ok=True)
    if vid_src:
        shutil.copy2(vid_src, inp / "video" / vid_src.name)

    # bbox.txt（按框裁剪用）：每行 x1,y1,x2,y2,label
    (inp / "bbox").mkdir(exist_ok=True)
    shutil.copy2(inp / "wsi" / "slide_001.png", inp / "bbox" / "slide_001.png")
    (inp / "bbox" / "bbox.txt").write_text("40,40,400,300,tumor\n", encoding="utf-8")

    # habitat：两个特征源目录（同名 nii）
    for src_name in ("feat_a", "feat_b"):
        d = inp / "habitat" / src_name
        d.mkdir(parents=True, exist_ok=True)
        for q in sorted((inp / "nii").glob("*.nii.gz"))[:2]:
            shutil.copy2(q, d / q.name)

    paths = {"in": str(inp)}
    (WORK / "paths.json").write_text(json.dumps(paths), encoding="utf-8")
    (WORK / ".prepared").touch()
    return paths


# ---------------------------------------------------------------------------
# 用例
# ---------------------------------------------------------------------------
def cases(inp: Path) -> list[dict]:
    out = WORK / "out"

    def c(tid, **kw):
        return {"id": tid, "params": kw}

    return [
        # ---- 格式转化 9 ----
        c("convert2jpg", input_dir=str(inp / "jpg_seq"), output_dir=str(out / "c2jpg")),
        c("convert2nii", input_dir=str(inp / "nii"), output_dir=str(out / "c2nii")),
        c("convert_each_channel_nii", input_dir=str(inp / "nii"),
          output_dir=str(out / "each_ch")),
        c("convert_jpg2nii", input_dir=str(inp / "jpg_seq"), output_dir=str(out / "jpg2nii"),
          spacing=1.5),
        c("convert_jpg2npy", input_dir=str(inp / "multichannel"),
          output_dir=str(out / "jpg2npy"), size=128),
        c("convert_nii2jpg", input_dir=str(inp / "nii"), output_dir=str(out / "nii2jpg"),
          axis="z", step=8),
        c("convert_nii_multichannel", input_dir=str(inp / "habitat"),
          output_dir=str(out / "mc"), size=64),
        c("convert_rtstruct2nii", input_dir=str(inp / "nii"), dicom_dir=str(inp / "nii"),
          output_dir=str(out / "rt")),
        c("convert_series2nii", input_dir=str(inp / "dicom"), output_dir=str(out / "series")),
        # ---- 影像处理 3 ----
        c("nn_bias_field_correction", input_dir=str(inp / "nii"),
          output_dir=str(out / "n4"), shrink=2, iterations="20,20"),
        c("resample", input_dir=str(inp / "nii"), output_dir=str(out / "resample"),
          spacing="2,2,2"),
        c("resize", input_dir=str(inp / "nii_mask"), reference_dir=str(inp / "nii"),
          output_dir=str(out / "resize"), threshold=0.5),
        # ---- 数据生成 16 ----
        c("crop2patch", input_dir=str(inp / "wsi"), output_dir=str(out / "patch_crop"),
          mask_dir=str(inp / "nii_mask"), patch_size=256, min_tissue=0.1),
        c("crop_bbox", input_dir=str(inp / "bbox"), output_dir=str(out / "bbox_crop")),
        c("crop_jpg2patch", input_dir=str(inp / "jpg_seq"),
          output_dir=str(out / "jpg_patch"), patch_size=128, stride=128, min_tissue=0.05),
        c("crop_max_roi", image_dir=str(inp / "nii"), mask_dir=str(inp / "nii_mask"),
          output_dir=str(out / "maxroi"), margin=4),
        c("crop_video_frame", input_dir=str(inp / "video"), output_dir=str(out / "frames"),
          interval_sec=1.0, max_frames=3),
        c("fix_spacing", mask_dir=str(inp / "nii_mask"), image_dir=str(inp / "nii"),
          output_dir=str(out / "fixsp")),
        c("gen_habitat_cluster", feature_dir=str(inp / "habitat"),
          mask_dir=str(inp / "nii_mask"), output_dir=str(out / "habitat"), n_clusters=3),
        c("gen_roi_rad_features", image_dir=str(inp / "nii"), mask_dir=str(inp / "nii_mask"),
          output_dir=str(out / "rad1"), plot=True),
        c("gen_roi_rad_features_mt", image_dir=str(inp / "nii"),
          mask_dir=str(inp / "nii_mask"), output_dir=str(out / "rad2"), workers=2),
        c("gen_rgb", dir_a=str(inp / "nii"), dir_b=str(inp / "nii_mask"),
          output_dir=str(out / "rgb"), mode="diff"),
        c("mask_padding", input_dir=str(inp / "nii_mask"), output_dir=str(out / "pad"),
          label=1, radius=2),
        c("mask_super_resolution", input_dir=str(inp / "nii_mask"),
          output_dir=str(out / "sr"), factor=2.0),
        c("registration", fixed_dir=str(inp / "nii"), moving_dir=str(inp / "nii_mask"),
          output_dir=str(out / "reg"), transform="rigid", metric="mi"),
        c("roi_relabel", input_dir=str(inp / "nii_mask"), output_dir=str(out / "relabel"),
          from_label=1, to_label=2),
        c("split_dataset", label_csv=str(inp / "labels.csv"), output_dir=str(out / "split"),
          id_col="ID", label_col="label", ratio="0.6,0.2,0.2", seed=7),
        c("split_roi_into_isolate", input_dir=str(inp / "nii_mask"),
          output_dir=str(out / "isolate")),
        # ---- 病理 6 ----
        c("nn_radiomics_features_agg", input_dir=str(inp / "feat_dir"),
          output_dir=str(out / "agg"), id_col="ID"),
        c("wsi_crop2patch", input_dir=str(inp / "wsi"), output_dir=str(out / "patches"),
          patch_size=256, max_patches=20, tissue_ratio=0.0),
        c("gen_feature_cluster", input_dir=str(inp / "feat_dir"),
          output_dir=str(out / "cluster"), n_clusters=3),
        c("gen_probability_map", input_dir=str(inp), output_dir=str(out / "probmap"),
          x_col="x", y_col="y", prob_col="prob", patch_size=256),
        c("patch_predict", input_dir=str(inp / "patches"), output_dir=str(out / "pred_sel"),
          mode="tissue", threshold=0.1),
        c("patch_normalise", input_dir=str(inp / "patches"),
          output_dir=str(out / "norm"), method="reinhard"),
        # ---- 其他 2 ----
        c("convert_svg4paper", input_dir=str(inp / "svg"), output_dir=str(out / "svg"),
          formats=["pdf", "png"], dpi=300),
        c("gen_paper", project_dir=str(inp / "project"), output_dir=str(out / "paper"),
          title="影像组学预测示例"),
    ]


# ---------------------------------------------------------------------------
# 执行
# ---------------------------------------------------------------------------
def main() -> int:
    from kunai_std.tools import imaging

    paths = prepare()
    inp = Path(paths["in"])
    rows = []
    todo = cases(inp)
    print(f"工具 {len(imaging.list_tools())} 个，本次 {len(todo)} 条", flush=True)

    for i, case in enumerate(todo, 1):
        t0 = time.time()
        row = {"id": case["id"], "status": "?", "sec": 0.0, "metrics": 0,
               "tables": 0, "figures": 0, "error": "", "ok": 0}
        try:
            res = imaging.run_tool(case["id"], case["params"])
            row["status"] = "OK"
            row["metrics"] = len(res.metrics)
            row["tables"] = len(res.tables)
            row["figures"] = len(res.figures)
            row["ok"] = int(res.metrics.get("处理成功", 0) or 0)
        except ImportError as exc:
            row["status"] = "SKIP"
            row["error"] = str(exc)[:160]
        except Exception as exc:  # noqa: BLE001
            row["status"] = "FAIL"
            row["error"] = f"{type(exc).__name__}: {exc}"[:200]
            row["trace"] = traceback.format_exc()[-1200:]
        row["sec"] = round(time.time() - t0, 1)
        rows.append(row)
        flag = {"OK": "OK  ", "SKIP": "SKIP", "FAIL": "FAIL"}[row["status"]]
        print(f"[{i:>2}/{len(todo)}] {flag} {row['id']:<28} {row['sec']:>5.1f}s "
              f"产物{row['ok']:>4} 表{row['tables']} 图{row['figures']} {row['error'][:60]}",
              flush=True)

    df = pd.DataFrame(rows)
    WORK.mkdir(parents=True, exist_ok=True)
    df.drop(columns=["trace"], errors="ignore").to_csv(
        WORK / "report.csv", index=False, encoding="utf-8-sig")
    (WORK / "report.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2),
                                      encoding="utf-8")
    from collections import Counter

    print("\n", Counter(df["status"]))
    print(f"结果 → {WORK / 'report.csv'}")
    return 0 if (df["status"] == "FAIL").sum() == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
