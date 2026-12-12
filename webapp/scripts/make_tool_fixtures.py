# -*- coding: utf-8 -*-
"""为一组影像工具生成最小可跑输入（全部由 data/ 里的示例图派生）。

为什么不用真实病例
------------------
data/ 只有图表示例 PNG，没有 DICOM / NIfTI。为了让 40 个目录进目录出的工具
都能被真正执行（而不是「缺输入就跳过」），这里把 data 里的 PNG 转成一个合成
体模：CT 序列（可被 SimpleITK 当序列读）、同名 NIfTI 与 mask、WSI 大图、
视频、特征表。所有内容都是合成像素，不含任何患者信息。

产物目录：data/_derived/imaging/
    dicom/            6 层 CT + RTSTRUCT
    nii/              img_01.nii.gz / mask_01.nii.gz / img_02 / mask_02
    nii_feat_a|b/     Habitat 用的两套特征图
    png/ jpg/         普通图片（crop / patch / 脱敏）
    wsi/              2000×2000 组织图
    video/            2 秒 mp4
    csv/              labels.csv / features.csv / prob.csv
    bbox/             bbox.txt + 同名图
    project/          config.yaml + results.csv + figure.png + metrics.json
    svg/              论文矢量图
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
OUT = DATA / "_derived" / "imaging"


def _pick_images(n: int) -> list[Path]:
    """从 data 里挑几张体积足够大的 PNG 当底图（越大的越像组织切片）。"""
    pngs = [p for p in DATA.glob("*.png") if p.stat().st_size > 40_000]
    pngs.sort(key=lambda p: -p.stat().st_size)
    seen, out = set(), []
    for p in pngs:
        if p.name.startswith("_"):
            continue
        if p.name in seen:
            continue
        seen.add(p.name)
        out.append(p)
        if len(out) >= n:
            break
    if len(out) < n:  # 命名不带下划线的图不够就放宽
        for p in pngs:
            out.append(p)
            if len(out) >= n:
                break
    return out


def _gray(path: Path, size: int = 256) -> np.ndarray:
    import cv2

    im = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if im is None:
        im = np.tile(np.linspace(0, 255, size, dtype=np.uint8), (size, 1))
    return cv2.resize(im, (size, size), interpolation=cv2.INTER_AREA)


def build_dicom(vol: np.ndarray) -> Path:
    import pydicom
    from pydicom.dataset import Dataset, FileDataset
    from pydicom.uid import CTImageStorage, ExplicitVRLittleEndian, generate_uid

    d = OUT / "dicom"
    d.mkdir(parents=True, exist_ok=True)
    study_uid, series_uid = generate_uid(), generate_uid()
    frame_uid = generate_uid()
    sop_uids = []
    for i in range(vol.shape[0]):
        sop = generate_uid()
        sop_uids.append(sop)
        meta = Dataset()
        meta.MediaStorageSOPClassUID = CTImageStorage
        meta.MediaStorageSOPInstanceUID = sop
        meta.TransferSyntaxUID = ExplicitVRLittleEndian
        ds = FileDataset(str(d / f"slice_{i:03d}.dcm"), {}, file_meta=meta, preamble=b"\0" * 128)
        ds.SOPClassUID = CTImageStorage
        ds.SOPInstanceUID = sop
        ds.StudyInstanceUID = study_uid
        ds.SeriesInstanceUID = series_uid
        ds.FrameOfReferenceUID = frame_uid
        ds.Modality = "CT"
        ds.PatientName = "PHANTOM^TEST"
        ds.PatientID = "PHANTOM001"
        ds.PatientBirthDate = "19700101"
        ds.PatientSex = "O"
        ds.StudyDate = ds.SeriesDate = ds.ContentDate = "20260101"
        ds.StudyTime = ds.SeriesTime = ds.ContentTime = "120000"
        ds.AccessionNumber = "AUDIT"
        ds.StudyID = "1"
        ds.SeriesNumber = 1
        ds.InstanceNumber = i + 1
        ds.ImagePositionPatient = [0.0, 0.0, float(i) * 1.25]
        ds.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
        ds.PixelSpacing = [1.0, 1.0]
        ds.SliceThickness = 1.25
        ds.Rows, ds.Columns = vol.shape[1], vol.shape[2]
        ds.SamplesPerPixel = 1
        ds.PhotometricInterpretation = "MONOCHROME2"
        ds.BitsAllocated = 16
        ds.BitsStored = 16
        ds.HighBit = 15
        ds.PixelRepresentation = 1
        ds.RescaleIntercept = -1024
        ds.RescaleSlope = 1
        ds.WindowCenter = 40
        ds.WindowWidth = 400
        ds.PixelData = vol[i].astype(np.int16).tobytes()
        ds.save_as(d / f"slice_{i:03d}.dcm", enforce_file_format=True)

    # RTSTRUCT：一个方框 ROI，引用每层
    meta = Dataset()
    meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.481.3"
    meta.MediaStorageSOPInstanceUID = generate_uid()
    meta.TransferSyntaxUID = ExplicitVRLittleEndian
    rt = FileDataset(str(d / "rtstruct.dcm"), {}, file_meta=meta, preamble=b"\0" * 128)
    rt.SOPClassUID = meta.MediaStorageSOPClassUID
    rt.SOPInstanceUID = meta.MediaStorageSOPInstanceUID
    rt.StudyInstanceUID = study_uid
    rt.SeriesInstanceUID = generate_uid()
    rt.FrameOfReferenceUID = frame_uid
    rt.Modality = "RTSTRUCT"
    rt.PatientName = "PHANTOM^TEST"
    rt.PatientID = "PHANTOM001"
    rt.PatientBirthDate = "19700101"
    rt.StudyDate = rt.SeriesDate = "20260101"
    rt.StudyTime = rt.SeriesTime = "120000"
    rt.StructureSetLabel = "AUDIT"
    rt.StructureSetDate = "20260101"
    rt.StructureSetTime = "120000"

    roi = Dataset()
    roi.ROINumber = 1
    roi.ReferencedFrameOfReferenceUID = frame_uid
    roi.ROIName = "GTV"
    roi.ROIGenerationAlgorithm = "MANUAL"
    rt.StructureSetROISequence = [roi]

    contour_seq = []
    for i in range(vol.shape[0]):
        c = Dataset()
        c.ContourGeometricType = "CLOSED_PLANAR"
        c.NumberOfContourPoints = 4
        z = float(i) * 1.25
        c.ContourData = [40.0, 40.0, z, 80.0, 40.0, z, 80.0, 80.0, z, 40.0, 80.0, z]
        ref = Dataset()
        ref.ReferencedSOPClassUID = CTImageStorage
        ref.ReferencedSOPInstanceUID = sop_uids[i]
        c.ContourImageSequence = [ref]
        contour_seq.append(c)
    roi_contour = Dataset()
    roi_contour.ROIDisplayColor = [255, 0, 0]
    roi_contour.ReferencedROINumber = 1
    roi_contour.ContourSequence = contour_seq
    rt.ROIContourSequence = [roi_contour]

    obs = Dataset()
    obs.ObservationNumber = 1
    obs.ReferencedROINumber = 1
    obs.ROIObservationLabel = "GTV"
    obs.RTROIInterpretedType = "GTV"
    obs.ROIInterpreter = ""
    rt.RTROIObservationsSequence = [obs]

    # 帧参考：Study → Series → 每层 ContourImage。缺这一段 dcmrtstruct2nii 会报
    # 「no referenced frame of reference」直接失败。
    frame = Dataset()
    frame.FrameOfReferenceUID = frame_uid
    study = Dataset()
    study.ReferencedSOPClassUID = "1.2.840.10008.3.1.2.3.1"
    study.ReferencedSOPInstanceUID = study_uid
    series = Dataset()
    series.SeriesInstanceUID = series_uid
    series.ContourImageSequence = []
    for sop in sop_uids:
        ci = Dataset()
        ci.ReferencedSOPClassUID = CTImageStorage
        ci.ReferencedSOPInstanceUID = sop
        series.ContourImageSequence.append(ci)
    study.RTReferencedSeriesSequence = [series]
    frame.RTReferencedStudySequence = [study]
    rt.ReferencedFrameOfReferenceSequence = [frame]
    rt.save_as(d / "rtstruct.dcm", enforce_file_format=True)
    return d


def build_nii(vol: np.ndarray) -> Path:
    import SimpleITK as sitk

    d = OUT / "nii"
    d.mkdir(parents=True, exist_ok=True)
    for k in range(2):
        arr = vol if k == 0 else np.roll(vol, 3, axis=2)
        img = sitk.GetImageFromArray(arr.astype(np.int16))
        img.SetSpacing((1.0, 1.0, 1.25))
        sitk.WriteImage(img, str(d / f"img_{k + 1:02d}.nii.gz"))
        mask = np.zeros_like(arr, dtype=np.uint8)
        yy, xx = np.mgrid[0:arr.shape[1], 0:arr.shape[2]]
        mask[:, (yy - 128) ** 2 + (xx - 128) ** 2 < 38 ** 2] = 1
        mask[:, (yy - 70) ** 2 + (xx - 70) ** 2 < 18 ** 2] = 2
        m = sitk.GetImageFromArray(mask)
        m.CopyInformation(img)
        sitk.WriteImage(m, str(d / f"mask_{k + 1:02d}.nii.gz"))
    return d


def build_other(imgs: list[Path], vol: np.ndarray) -> None:
    import cv2
    import SimpleITK as sitk

    for sub in ("png", "jpg", "patch", "patches"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)
    for i, p in enumerate(imgs[:6]):
        im = cv2.imread(str(p))
        if im is None:
            continue
        im = cv2.resize(im, (512, 512))
        cv2.imwrite(str(OUT / "png" / f"case_{i + 1:02d}.png"), im)
        cv2.imwrite(str(OUT / "jpg" / f"case_{i + 1:02d}.jpg"), im,
                    [int(cv2.IMWRITE_JPEG_QUALITY), 92])
        cv2.imwrite(str(OUT / "patch" / f"case_{i + 1:02d}.png"), im)
        cv2.imwrite(str(OUT / "patches" / f"case_{i + 1:02d}_0.png"), im[:256, :256])

    # WSI：2000×2000 的合成组织图（白底 + 紫核 + 粉质）
    wsi = np.full((2000, 2000, 3), 245, np.uint8)
    rng = np.random.default_rng(7)
    for _ in range(2600):
        cy, cx = rng.integers(0, 2000, 2)
        r = rng.integers(3, 9)
        cv2.circle(wsi, (int(cx), int(cy)), int(r), (110, 60, 150), -1)
    wsi = cv2.GaussianBlur(wsi, (3, 3), 0)
    (OUT / "wsi").mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(OUT / "wsi" / "slide_01.png"), wsi)

    # 视频：3 帧循环 2 秒
    (OUT / "video").mkdir(parents=True, exist_ok=True)
    vw = cv2.VideoWriter(str(OUT / "video" / "clip.mp4"), cv2.VideoWriter_fourcc(*"mp4v"),
                         5, (256, 256))
    base = _gray(imgs[0], 256)
    for k in range(10):
        frame = np.roll(base, k * 2, axis=1)
        vw.write(cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR))
    vw.release()

    # Habitat 特征源：两个子目录，各放与 mask 同名的 NIfTI
    for tag, arr in (("a", vol.astype(np.float32)),
                     ("b", np.roll(vol, 2, axis=1).astype(np.float32))):
        fd = OUT / f"nii_feat_{tag}"
        fd.mkdir(parents=True, exist_ok=True)
        for k in range(2):
            img = sitk.GetImageFromArray(arr if k == 0 else np.roll(arr, 4, axis=2))
            img.SetSpacing((1.0, 1.0, 1.25))
            sitk.WriteImage(img, str(fd / f"img_{k + 1:02d}.nii.gz"))

    # 多通道 NPY：两个通道子目录，文件名一一对应
    chan = OUT / "chan"
    for tag in ("t1", "t2"):
        dst_dir = chan / tag
        if dst_dir.exists():
            shutil.rmtree(dst_dir)
        dst_dir.mkdir(parents=True)
        for p in sorted((OUT / "jpg").glob("*.jpg"))[:4]:
            shutil.copy2(p, dst_dir / p.name)

    # CSV：标签、特征、概率
    cd = OUT / "csv"
    cd.mkdir(parents=True, exist_ok=True)
    ids = [f"case_{i:02d}" for i in range(1, 41)]
    labs = [1 if i % 2 else 0 for i in range(40)]
    with (cd / "labels.csv").open("w", encoding="utf-8-sig", newline="") as f:
        f.write("ID,label,center\n")
        for i, (cid, y) in enumerate(zip(ids, labs)):
            f.write(f"{cid},{y},{'A' if i < 20 else 'B'}\n")
    with (cd / "features.csv").open("w", encoding="utf-8-sig", newline="") as f:
        f.write("ID,f1,f2,f3,f4,f5,label\n")
        for cid, y in zip(ids, labs):
            vals = [round(float(v), 4) for v in np.random.default_rng(len(cid)).normal(size=5)]
            f.write(",".join([cid] + [str(v) for v in vals] + [str(y)]) + "\n")
    with (cd / "prob.csv").open("w", encoding="utf-8-sig", newline="") as f:
        f.write("x,y,prob\n")
        for yy in range(0, 256, 8):
            for xx in range(0, 256, 8):
                v = 1 / (1 + np.exp(-((xx - 128) ** 2 + (yy - 128) ** 2) / 3000 + 3))
                f.write(f"{xx},{yy},{v:.4f}\n")

    # BBox：目录内一张图 + 同名 txt
    bd = OUT / "bbox"
    bd.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(bd / "slide.png"), cv2.resize(cv2.imread(str(imgs[0])), (512, 512)))
    (bd / "bbox.txt").write_text("40,40,220,260,tumor\n260,60,480,300,stroma\n", encoding="utf-8")

    # 项目目录：论文草稿能引用的最小结构
    pd = OUT / "project"
    (pd / "results").mkdir(parents=True, exist_ok=True)
    (pd / "figures").mkdir(parents=True, exist_ok=True)
    (pd / "config.yaml").write_text(
        "title: 合成体模影像组学流水线\ntask: radiomics\nseed: 42\n", encoding="utf-8")
    (pd / "results" / "metrics.csv").write_text(
        "model,auc,sens,spec\nLR,0.81,0.74,0.78\nRF,0.84,0.77,0.80\n", encoding="utf-8")
    (pd / "results" / "metrics.json").write_text(json.dumps(
        {"name": "LR", "metrics": {"auc": 0.81, "sens": 0.74, "spec": 0.78}}), encoding="utf-8")
    cv2.imwrite(str(pd / "figures" / "roc.png"), cv2.resize(cv2.imread(str(imgs[0])), (640, 480)))

    # SVG：论文矢量图转换
    sd = OUT / "svg"
    sd.mkdir(parents=True, exist_ok=True)
    src_svg = next((p for p in DATA.glob("*.svg")), None)
    if src_svg:
        shutil.copy2(src_svg, sd / src_svg.name)
    else:
        (sd / "plot.svg").write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="120">'
            '<rect width="200" height="120" fill="#fff"/><circle cx="100" cy="60" r="40" '
            'fill="#3B6FF5"/></svg>', encoding="utf-8")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    imgs = _pick_images(6)
    if not imgs:
        raise SystemExit("data/ 里没有可用的 PNG 底图")
    vol = np.stack([_gray(p) for p in imgs[:6]], axis=0)
    build_dicom(vol)
    build_nii(vol)
    build_other(imgs, vol)
    print("fixtures ->", OUT)
    for d in sorted(p for p in OUT.iterdir() if p.is_dir()):
        print(" ", d.name, len(list(d.glob("*"))), "files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
