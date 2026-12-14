"""批处理页面与本地回归共用的合成体模参数。"""
from pathlib import Path

SAMPLES = Path(__file__).resolve().parents[2] / "data" / "_derived" / "imaging"


def specs(output: Path) -> list[dict]:
    def p(x: str) -> str:
        return str(SAMPLES / x)

    def out(x: str) -> str:
        return str(output / x)

    return [
        {"id": "structure_data", "params": {"input_dir": p("csv"), "output_dir": out("structured")}},
        {"id": "standardize", "params": {"input_dir": p("nii_feat_a"), "output_dir": out("zscore")}},
        {"id": "convert_labelme2coco", "params": {
            "input_dir": str(Path(__file__).with_name("samples") / "labelme"), "output_dir": out("coco")}},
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
            "mode": "diff"}},
        {"id": "mask_padding", "params": {
            "input_dir": p("nii_mask"), "output_dir": out("mask_pad"), "label": 1, "radius": 5}},
        {"id": "mask_super_resolution", "params": {
            "input_dir": p("nii_mask"), "output_dir": out("mask_sr"), "factor": 2.0}},
        {"id": "registration", "params": {
            "fixed_dir": p("nii"), "moving_dir": p("nii_feat_b"), "output_dir": out("reg"),
            "transform": "affine", "metric": "mi"}},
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
            "input_dir": p("csv"), "output_dir": out("feat_cluster"), "n_clusters": 2,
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
