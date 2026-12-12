# -*- coding: utf-8 -*-
"""40 个影像工具端到端体检：同前端一样提交参数、轮询任务、核对产物。

输入全部来自 data/_derived/imaging（由 data/*.png 派生的合成体模），
因此不依赖真实病例，也不接触 PHI。
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WB = ROOT / "webapp"
sys.path.insert(0, str(WB))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from audit_tools_pipeline import get, post, serve  # noqa: E402

D = ROOT / "data" / "_derived" / "imaging"
OUT_CSV = ROOT / "figures" / "tool_imaging_audit.csv"
OUT_JSON = WB / "var" / "tool_audit" / "imaging_jobs.json"


def ensure_modal() -> None:
    """多模态/多通道工具要求「每个子目录一个模态」，这里按同名样本摆两份。"""
    root = D / "modal"
    for tag, src in (("t1", D / "nii_feat_a"), ("t2", D / "nii_feat_b")):
        dst = root / tag
        if not dst.exists():
            shutil.copytree(src, dst)
    # mask 专用目录：ROI 类工具会把目录里每个文件都当 mask，
    # 混着原图会把 0-255 的灰度值误当标签（之前 split_roi 数出 200 个标签就是这个原因）。
    mdir = D / "nii_mask"
    if mdir.exists():
        shutil.rmtree(mdir)
    mdir.mkdir(parents=True, exist_ok=True)
    for i in range(1, 3):
        shutil.copy2(D / "nii" / f"mask_{i:02d}.nii.gz", mdir / f"img_{i:02d}.nii.gz")


def specs() -> list[dict]:
    p = lambda x: str(D / x)  # noqa: E731
    out = lambda x: str(D / "_out" / x)  # noqa: E731
    return [
        {"id": "anon_crop_images", "params": {
            "input_dir": p("png"), "output_dir": out("anon_crop"), "crop": "0,0,0.8,0.8",
            "redact": "0.02,0.02,0.12,0.12", "style": "blur", "quality": 90, "prefix": "case",
            "keep_names": True, "write_mapping": True}},
        {"id": "anon_dicom_headers", "params": {
            "input_dir": p("dicom"), "output_dir": out("anon_dicom"), "burned_in_crop": "",
            "remap_uid": True, "drop_private": True, "date_shift_days": -30,
            "prefix": "AUDIT"}},
        {"id": "convert2jpg", "params": {
            "input_dir": p("dicom"), "output_dir": out("dcm2jpg"), "quality": 90,
            "max_side": 256, "recursive": True}},
        {"id": "convert2nii", "params": {
            "input_dir": p("dicom"), "output_dir": out("dcm2nii"), "recursive": True}},
        {"id": "convert_each_channel_nii", "params": {
            "input_dir": p("nii"), "output_dir": out("each_channel")}},
        {"id": "convert_jpg2nii", "params": {
            "input_dir": p("jpg"), "output_dir": out("jpg2nii"), "spacing": 1.0,
            "grayscale": True}},
        {"id": "convert_jpg2npy", "params": {
            "input_dir": p("chan"), "output_dir": out("jpg2npy"), "size": 128,
            "max_samples": 4}},
        {"id": "convert_nii2jpg", "params": {
            "input_dir": p("nii"), "output_dir": out("nii2jpg"), "axis": "z", "step": 1,
            "window_center": 40, "window_width": 400}},
        {"id": "convert_nii_multichannel", "params": {
            "input_dir": p("modal"), "output_dir": out("multichannel"), "size": 128,
            "interpolator": "linear"}},
        {"id": "convert_rtstruct2nii", "params": {
            "input_dir": p("dicom"), "dicom_dir": p("dicom"), "output_dir": out("rtstruct"),
            "structures": "GTV"}},
        {"id": "convert_series2nii", "params": {
            "input_dir": p("dicom"), "output_dir": out("series2nii"), "merge_single": True}},
        {"id": "crop2patch", "params": {
            "input_dir": p("png"), "output_dir": out("crop2patch"), "mask_dir": p("patch"),
            "patch_size": 256, "stride": 128, "min_tissue": 0.1}},
        {"id": "crop_bbox", "params": {
            "input_dir": p("bbox"), "output_dir": out("bbox"), "bbox_name": "bbox.txt",
            "padding": 4}},
        {"id": "crop_jpg2patch", "params": {
            "input_dir": p("jpg"), "output_dir": out("jpg2patch"), "patch_size": 256,
            "stride": 128, "min_tissue": 0.1, "drop_edge": False}},
        {"id": "crop_max_roi", "params": {
            "image_dir": p("nii"), "mask_dir": p("nii_mask"), "output_dir": out("max_roi"),
            "margin": 4, "min_voxels": 50}},
        {"id": "crop_video_frame", "params": {
            "input_dir": p("video"), "output_dir": out("frames"), "interval_sec": 0.5,
            "at_sec": 0, "max_frames": 4}},
        {"id": "fix_spacing", "params": {
            "mask_dir": p("nii_mask"), "image_dir": p("nii"), "output_dir": out("fix_spacing"),
            "image_file": ""}},
        {"id": "gen_habitat_cluster", "params": {
            "feature_dir": p("modal"), "mask_dir": p("nii_mask"), "output_dir": out("habitat"),
            "n_clusters": 3, "max_voxels": 3000}},
        {"id": "gen_roi_rad_features", "params": {
            "image_dir": p("nii"), "mask_dir": p("nii_mask"), "output_dir": out("rad_single"),
            "plot": True}},
        {"id": "gen_roi_rad_features_mt", "params": {
            "image_dir": p("nii"), "mask_dir": p("nii_mask"), "output_dir": out("rad_mt"),
            "workers": 2}},
        {"id": "gen_rgb", "params": {
            "dir_a": p("nii"), "dir_b": p("nii_feat_b"), "output_dir": out("rgb"),
            "mode": "sub"}},
        {"id": "mask_padding", "params": {
            "input_dir": p("nii_mask"), "output_dir": out("mask_pad"), "label": 1, "radius": 5}},
        {"id": "mask_super_resolution", "params": {
            "input_dir": p("nii_mask"), "output_dir": out("mask_sr"), "factor": 2.0}},
        {"id": "registration", "params": {
            "fixed_dir": p("nii"), "moving_dir": p("nii_feat_b"), "output_dir": out("reg"),
            "transform": "affine", "metric": "mattes"}},
        {"id": "roi_relabel", "params": {
            "input_dir": p("nii"), "output_dir": out("relabel"), "from_label": 2,
            "to_label": 3, "only_keep": False}},
        {"id": "split_dataset", "params": {
            "label_csv": p("csv/labels.csv"), "output_dir": out("split"), "id_col": "ID",
            "label_col": "label", "center_col": "center", "ratio": "0.7,0.15,0.15",
            "seed": 42}},
        {"id": "split_roi_into_isolate", "params": {
            "input_dir": p("nii_mask"), "output_dir": out("split_roi"), "unify_label": 0,
            "min_voxels": 50}},
        {"id": "convert_svg4paper", "params": {
            "input_dir": p("svg"), "output_dir": out("svg2paper"),
            "formats": ["png", "pdf", "tiff"], "dpi": 300}},
        {"id": "gen_paper", "params": {
            "project_dir": p("project"), "output_dir": out("paper"),
            "title": "合成体模影像组学流水线", "journal": "European Radiology"}},
        {"id": "nn_radiomics_features_agg", "params": {
            "input_dir": p("csv"), "output_dir": out("feat_agg"), "id_col": "ID",
            "include": ""}},
        {"id": "wsi_crop2patch", "params": {
            "input_dir": p("wsi"), "output_dir": out("wsi_patch"), "patch_size": 256,
            "level": 0, "tissue_ratio": 0.05, "max_patches": 8}},
        {"id": "gen_feature_cluster", "params": {
            "input_dir": p("csv"), "output_dir": out("feat_cluster"), "n_clusters": 3,
            "standardize": True, "id_col": "ID"}},
        {"id": "gen_probability_map", "params": {
            "input_dir": p("csv"), "output_dir": out("prob_map"), "x_col": "x",
            "y_col": "y", "prob_col": "prob", "patch_size": 64, "threshold": 0.5}},
        {"id": "patch_predict", "params": {
            "input_dir": p("patches"), "output_dir": out("patch_pred"), "mode": "tissue",
            "threshold": 0.05}},
        {"id": "patch_normalise", "params": {
            "input_dir": p("patches"), "output_dir": out("patch_norm"), "reference": "",
            "method": "reinhard"}},
        {"id": "nn_bias_field_correction", "params": {
            "input_dir": p("nii"), "output_dir": out("n4"), "shrink": 2,
            "iterations": "50,50,50", "mask_mode": "otsu"}},
        {"id": "resample", "params": {
            "input_dir": p("nii"), "output_dir": out("resample"), "spacing": "1,1,1",
            "size": "", "interpolator": "linear", "is_mask": False}},
        {"id": "resize", "params": {
            "input_dir": p("nii"), "reference_dir": p("nii_feat_a"),
            "output_dir": out("resize"), "threshold": 0.5, "sync_spacing": True}},
        {"id": "register_pair", "params": {
            "fixed": p("nii/img_01.nii.gz"), "moving": p("nii_feat_b/img_01.nii.gz"),
            "output_dir": out("reg_pair"), "transform": "affine", "metric": "mattes",
            "sampling": 0.1, "bins": 32, "shrink": 2, "seed": 42}},
        {"id": "register_batch", "params": {
            "fixed": p("nii/img_01.nii.gz"), "moving_dir": p("nii_feat_b"),
            "output_dir": out("reg_batch"), "pattern": "*.nii.gz", "transform": "affine",
            "metric": "mattes", "sampling": 0.1}},
    ]


def poll(job_id: str, timeout: float = 420.0) -> dict:
    t0 = time.time()
    while time.time() - t0 < timeout:
        job = get(f"/api/tools/jobs/{job_id}")["job"]
        if job["status"] != "running":
            return job
        time.sleep(1.5)
    raise TimeoutError(f"任务 {job_id} 超过 {timeout:.0f}s 未结束")


def count_outputs(params: dict) -> int:
    for key in ("output_dir",):
        v = params.get(key)
        if v and Path(v).exists():
            return len([p for p in Path(v).rglob("*") if p.is_file()])
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8131)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    base = f"http://127.0.0.1:{args.port}"
    import audit_tools_pipeline as atp
    atp.BASE = base

    ensure_modal()
    # 每次全量跑前清空产物：同名输出存在时工具会走 skip 分支，
    # 上一轮的产物会让这一轮看起来「成功但 0 产物」。
    out_root = D / "_out"
    if out_root.exists():
        shutil.rmtree(out_root, ignore_errors=True)
    items = specs()
    if args.only:
        keep = {x.strip() for x in args.only.split(",") if x.strip()}
        items = [x for x in items if x["id"] in keep]

    srv = serve(args.port)
    rows = []
    try:
        for k, it in enumerate(items, 1):
            t0 = time.time()
            try:
                r = post("/api/tools/run", {"tool": it["id"], "params": it["params"]})
                job = poll(r["job"]["id"])
                status = {"done": "ok", "skip": "skip", "fail": "failed"}.get(
                    job["status"], job["status"])
                rows.append({"id": it["id"], "status": status,
                             "seconds": round(time.time() - t0, 1),
                             "metrics": job.get("metrics") or {},
                             "outputs": count_outputs(it["params"]),
                             "error": (job.get("error") or "")[:400]})
                print(f"[{k:>2}/{len(items)}] {it['id']:<30} {status:<7} "
                      f"{time.time() - t0:>6.1f}s out={count_outputs(it['params'])} "
                      f"{json.dumps(job.get('metrics') or {}, ensure_ascii=False)[:90]}",
                      flush=True)
                if status != "ok":
                    print("      ", (job.get("error") or job.get("trace", ""))[:400], flush=True)
            except Exception as exc:  # noqa: BLE001
                rows.append({"id": it["id"], "status": "failed",
                             "seconds": round(time.time() - t0, 1), "metrics": {},
                             "outputs": 0, "error": f"{type(exc).__name__}: {exc}"[:400]})
                print(f"[{k:>2}/{len(items)}] {it['id']:<30} failed  {exc}"[:240], flush=True)
    finally:
        srv.should_exit = True
        time.sleep(0.8)

    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    with OUT_CSV.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["id", "status", "秒", "产物数", "关键指标", "错误"])
        for r in rows:
            w.writerow([r["id"], r["status"], r["seconds"], r["outputs"],
                        json.dumps(r["metrics"], ensure_ascii=False), r["error"]])
    ok = sum(1 for r in rows if r["status"] == "ok")
    print(f"\n合计 {len(rows)}，通过 {ok}，失败/跳过 {len(rows) - ok}")
    print("台账：", OUT_CSV)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
