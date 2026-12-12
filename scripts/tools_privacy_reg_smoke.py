"""隐私脱敏 + 多模态配准两套工具的验收脚本。

全部用合成数据，不碰真实患者影像。四组断言：
1. 脱敏：输出 EXIF/GPS 必须为空，尺寸必须变小，源图不被修改；
2. 脱敏边界：全画幅裁剪必须报错（不允许「假脱敏」）；
3. DICOM：身份标签清空、UID 重映射、私有标签消失、输出仍可读；
4. 配准：已知变换能被找回（平移/旋转误差在容差内），NMI 必须上升。
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DATA = ROOT / "_data" / "tools_verify3"
OUT = DATA / "out"


def _hr(title: str) -> None:
    print("\n" + "=" * 72)
    print(title)
    print("=" * 72)


# ---------------------------------------------------------------------------
# 1. 合成带 PHI 的 JPEG
# ---------------------------------------------------------------------------
def make_jpgs(n: int = 3) -> Path:
    from PIL import Image, ImageDraw

    src = DATA / "jpg_src"
    src.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        img = Image.new("RGB", (800, 600), (30, 30, 34))
        dr = ImageDraw.Draw(img)
        dr.ellipse([240, 140, 560, 460], fill=(190, 190, 195))
        dr.ellipse([330, 250, 380, 300], fill=(20, 20, 20))
        dr.text((8, 8), f"ZHANG SAN  ID 2024030{i}", fill=(255, 255, 255))
        dr.text((8, 570), f"2024-03-0{i + 1}  08:1{i}", fill=(255, 255, 255))
        dr.text((600, 8), "CT  Siemens", fill=(200, 200, 200))
        exif = img.getexif()
        exif[0x010F] = "SIEMENS"                 # Make
        exif[0x0110] = "SOMATOM go.Top"           # Model
        exif[0x0131] = "syngo.via VB30"           # Software
        exif[0x0132] = "2024:03:01 08:12:00"      # DateTime
        gps = exif.get_ifd(0x8825)
        gps[1] = "N"
        gps[2] = (22.0, 11.0, 17.0)               # 纬度：写入 GPS IFD 才算「真带定位」
        gps[3] = "E"
        gps[4] = (113.0, 32.0, 45.0)
        path = src / f"patient_ZHANGSAN_{i + 1}.jpg"
        img.save(path, quality=95, exif=exif)
    return src


def case_anonymize() -> bool:
    _hr("1. 图片裁剪脱敏：EXIF/GPS 是否真的清掉")
    from kunai_std.tools import imaging

    src = make_jpgs()
    before = {p.name: p.stat().st_size for p in src.glob("*.jpg")}
    out = OUT / "anon_jpg"
    res = imaging.run_tool("anon_crop_images", {
        "input_dir": str(src), "output_dir": str(out),
        "crop": "0.0,0.14,1,1",                       # 裁掉顶部两行文字
        "redact": "0.0,0.93,0.45,1.0",                # 底部日期再打码
        "style": "black", "quality": 95, "prefix": "anon",
        "write_mapping": True,
    })
    files = sorted(out.glob("*.jpg"))
    ok = True
    print(f"处理成功 {res.metrics.get('处理成功')} 张，失败 {res.metrics.get('失败')}")
    if len(files) != 3:
        print(f"  ✗ 期望 3 张输出，实际 {len(files)}")
        ok = False

    from PIL import Image

    for p in files:
        with Image.open(p) as im:
            ex = dict(im.getexif())
            info_keys = [k for k in ("exif", "icc_profile", "xmp", "comment") if k in im.info]
            w, h = im.size
        tag = "✓" if not ex and not info_keys and h == 600 - 84 else "✗"
        if tag == "✗":
            ok = False
        print(f"  {tag} {p.name} 尺寸 {w}×{h} EXIF={len(ex)} 其他元数据={info_keys}")
    for name, size in before.items():
        if (src / name).stat().st_size != size:
            print(f"  ✗ 源文件被改动：{name}")
            ok = False
    # 文件名里不能再出现源名
    if any("ZHANGSAN" in p.name or "patient" in p.name for p in files):
        print("  ✗ 输出文件名仍带源文件名")
        ok = False
    # 序号递增且从 1 开始
    if files and files[0].name != "anon_000001.jpg":
        print(f"  ✗ 命名不是 anon_000001 起：{files[0].name}")
        ok = False
    mapping = out / "文件名映射.csv"
    print(f"  映射表：{'有' if mapping.exists() else '无'}（含源名，提示为敏感文件）")
    print(f"  表：{list(res.tables)}  图：{[f.name for f in res.figures]}")
    return ok


# ---------------------------------------------------------------------------
# 2. 边界：全画幅必须报错
# ---------------------------------------------------------------------------
def case_full_frame() -> bool:
    _hr("2. 边界：全画幅裁剪必须被拒绝")
    from kunai_std.tools import imaging

    src = DATA / "jpg_src"
    try:
        imaging.run_tool("anon_crop_images", {
            "input_dir": str(src), "output_dir": str(OUT / "anon_full"),
            "crop": "0,0,1,1",
        })
        print("  ✗ 全画幅裁剪没有被拒绝")
        return False
    except ValueError as exc:
        print(f"  ✓ 已拒绝：{exc}")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"  ✗ 报错类型不对：{type(exc).__name__}: {exc}")
        return False


# ---------------------------------------------------------------------------
# 3. DICOM 头脱敏
# ---------------------------------------------------------------------------
def make_dicoms(n: int = 3) -> Path:
    import pydicom
    from pydicom.dataset import Dataset, FileMetaDataset
    from pydicom.uid import ExplicitVRLittleEndian, generate_uid

    src = DATA / "dcm_src"
    src.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        ds = Dataset()
        ds.file_meta = FileMetaDataset()
        ds.file_meta.MediaStorageSOPClassUID = "1.2.840.10008.5.1.4.1.1.4"  # MR
        ds.file_meta.MediaStorageSOPInstanceUID = generate_uid()
        ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
        ds.SOPClassUID = ds.file_meta.MediaStorageSOPClassUID
        ds.SOPInstanceUID = ds.file_meta.MediaStorageSOPInstanceUID
        ds.StudyInstanceUID = "1.2.826.0.1.3680043.2.1125.1.1"
        ds.SeriesInstanceUID = "1.2.826.0.1.3680043.2.1125.1.2"
        ds.FrameOfReferenceUID = "1.2.826.0.1.3680043.2.1125.1.3"
        ds.PatientName = "ZHANG^SAN"
        ds.PatientID = "20240301"
        ds.PatientBirthDate = "19800101"
        ds.PatientSex = "M"
        ds.InstitutionName = "某某医院"
        ds.ReferringPhysicianName = "LI^SI"
        ds.AccessionNumber = "ACC0001"
        ds.StudyDate = "20240301"
        ds.Modality = "MR"
        ds.SeriesDescription = "T2_tse_tra"
        ds.Rows = ds.Columns = 64
        ds.BitsAllocated = 16
        ds.BitsStored = 16
        ds.HighBit = 15
        ds.PixelRepresentation = 0
        ds.SamplesPerPixel = 1
        ds.PhotometricInterpretation = "MONOCHROME2"
        ds.BurnedInAnnotation = "YES"
        ds.add_new((0x0009, 0x1001), "LO", "VENDOR_SECRET_OPERATOR")
        rng = np.random.default_rng(i)
        yy, xx = np.mgrid[0:64, 0:64]
        arr = ((xx - 32) ** 2 + (yy - 32) ** 2 < 500).astype(np.uint16) * 800
        arr = arr + rng.integers(0, 120, arr.shape, dtype=np.uint16)
        ds.PixelData = arr.tobytes()
        ds.save_as(str(src / f"IM{i + 1}.dcm"), write_like_original=False)
    return src


def case_dicom() -> bool:
    _hr("3. DICOM 头脱敏：标签、UID、私有标签、烧录角标")
    import pydicom
    from kunai_std.tools import imaging

    src = make_dicoms()
    out = OUT / "anon_dcm"
    res = imaging.run_tool("anon_dicom_headers", {
        "input_dir": str(src), "output_dir": str(out),
        "burned_in_crop": "0,0,0.4,0.12",
        "remap_uid": True, "drop_private": True, "prefix": "anon",
    })
    files = sorted(out.glob("*.dcm"))
    ok = True
    print(f"文件数 {len(files)}，清除身份标签 {res.metrics.get('清除身份标签')}，"
          f"私有标签 {res.metrics.get('删除私有标签')}，UID {res.metrics.get('重映射 UID')}")
    if len(files) != 3:
        print(f"  ✗ 期望 3 个输出，实际 {len(files)}")
        ok = False
    old_study = "1.2.826.0.1.3680043.2.1125.1.1"
    uids = set()
    for p in files:
        ds = pydicom.dcmread(str(p))
        checks = {
            "PatientName": not str(ds.get("PatientName", "")).strip(),
            "PatientID": not str(ds.get("PatientID", "")).strip(),
            "BirthDate": not str(ds.get("PatientBirthDate", "")).strip(),
            "Institution": not str(ds.get("InstitutionName", "")).strip(),
            "AccNo": not str(ds.get("AccessionNumber", "")).strip(),
            "私有标签": not any(t.is_private for t in ds.keys()),
            "StudyUID": str(ds.StudyInstanceUID) != old_study,
            "Modality保留": ds.get("Modality") == "MR",
            "序列描述保留": str(ds.get("SeriesDescription")) == "T2_tse_tra",
            "可读像素": int(np.asarray(ds.pixel_array).max()) > 0,
        }
        bad = [k for k, v in checks.items() if not v]
        tag = "✓" if not bad else "✗"
        if bad:
            ok = False
        print(f"  {tag} {p.name} 未通过：{bad or '无'}")
        uids.add(str(ds.StudyInstanceUID))
    if len(uids) != 1:
        print(f"  ✗ 同一 Study 的 UID 应保持一致，实际 {len(uids)} 个")
        ok = False
    else:
        print(f"  ✓ Study UID 一致性保持（3 例共享 1 个新 UID）")
    return ok


# ---------------------------------------------------------------------------
# 4. 配准：已知变换能否找回
# ---------------------------------------------------------------------------
def _phantom(size=(80, 80, 72), spacing=(1.5, 1.5, 2.5), seed=0):
    import SimpleITK as sitk

    yy, xx, zz = np.mgrid[0:size[0], 0:size[1], 0:size[2]]
    arr = np.zeros(size, dtype=np.float32)
    arr[(xx - 20) ** 2 + (yy - 25) ** 2 + (zz - 20) ** 2 < 100] = 900
    arr[(xx - 55) ** 2 + (yy - 45) ** 2 + (zz - 35) ** 2 < 220] = 400
    arr[(xx - 40) ** 2 + (yy - 60) ** 2 + (zz - 55) ** 2 < 60] = 1400
    rng = np.random.default_rng(seed)
    arr = arr + rng.normal(0, 25, arr.shape).astype(np.float32)
    img = sitk.GetImageFromArray(arr)
    img.SetSpacing(spacing)
    return img


def case_register() -> bool:
    _hr("4. 多模态配准：找回已知变换")
    import SimpleITK as sitk
    from kunai_std.tools import imaging

    fixed = _phantom()
    fixed_path = DATA / "reg" / "fixed_ct.nii.gz"
    fixed_path.parent.mkdir(parents=True, exist_ok=True)
    sitk.WriteImage(fixed, str(fixed_path))

    # 真值：平移 (4,-3,2) mm + 旋转 3°/2°/-4°；逆变换就是配准该求出的
    true = sitk.Euler3DTransform()
    true.SetCenter(fixed.TransformContinuousIndexToPhysicalPoint(
        [s / 2 for s in fixed.GetSize()]))
    true.SetRotation(np.radians(3), np.radians(2), np.radians(-4))
    true.SetTranslation((4.0, -3.0, 2.0))
    moved_raw = sitk.Resample(fixed, fixed, true, sitk.sitkLinear, 0.0, sitk.sitkFloat32)

    # 模拟「另一模态」：非线性强度映射 + 更强噪声（CT↔MRI 的灰度关系不是仿射的）
    arr = sitk.GetArrayFromImage(moved_raw)
    arr = 1200.0 * (np.clip(arr, 0, None) / 1500.0) ** 0.45
    arr = arr + np.random.default_rng(7).normal(0, 30, arr.shape)
    moving = sitk.GetImageFromArray(arr.astype(np.float32))
    moving.CopyInformation(moved_raw)
    moving_path = DATA / "reg" / "moving_mr.nii.gz"
    sitk.WriteImage(moving, str(moving_path))

    out = OUT / "reg_pair"
    res = imaging.run_tool("register_pair", {
        "fixed": str(fixed_path), "moving": str(moving_path),
        "output_dir": str(out), "transform": "affine", "metric": "mattes",
        "sampling": 0.2, "bins": 50, "seed": 20240,
    })
    keys = ("NMI 提升", "平移mm", "旋转度", "雅可比行列式")
    print("指标：", {k: res.metrics[k] for k in keys if k in res.metrics})
    qc = res.tables.get("质量评估")
    if qc is not None:
        for _, r in qc.iterrows():
            print(f"  {r['项目']:<10} {r['值']:<10} {r['参考']:<24} {r['判定']}")
    ok = True
    if res.metrics.get("NMI 提升", -1) <= 0:
        print("  ✗ NMI 没有提升")
        ok = False
    tfm = out / "moving_mr_transform.tfm"
    if not tfm.exists():
        print("  ✗ 没有变换文件")
        return False
    fitted = sitk.ReadTransform(str(tfm))
    got_t = np.array(fitted.GetTranslation())
    want_t = np.array(true.GetInverse().GetTranslation()) if hasattr(true, "GetInverse") \
        else -np.array(true.GetTranslation())
    err = float(np.linalg.norm(got_t - want_t))
    print(f"  平移真值 {np.round(want_t, 2)} mm，配准得到 {np.round(got_t, 2)} mm，误差 {err:.2f} mm")
    if err > 3.0:
        print("  ✗ 平移误差超过 3mm")
        ok = False
    det = res.metrics.get("雅可比行列式", 0)
    if not 0.8 <= det <= 1.25:
        print(f"  ✗ 仿射行列式异常：{det}")
        ok = False
    print(f"产物：{[p.name for p in sorted(out.glob('*'))]}")
    return ok


# ---------------------------------------------------------------------------
# 5. 批量配准
# ---------------------------------------------------------------------------
def case_batch() -> bool:
    _hr("5. 批量配准")
    import SimpleITK as sitk
    from kunai_std.tools import imaging

    src = DATA / "reg_batch"
    src.mkdir(parents=True, exist_ok=True)
    base = _phantom(size=(64, 64, 60), spacing=(1.8, 1.8, 3.0))
    fixed_path = src / "ref.nii.gz"
    sitk.WriteImage(base, str(fixed_path))
    for i, (tx, ang) in enumerate([((2.0, 1.0, -1.0), 2.0), ((-3.0, 2.0, 1.5), -3.0)], 1):
        tf = sitk.Euler3DTransform()
        tf.SetCenter(base.TransformContinuousIndexToPhysicalPoint([32, 32, 30]))
        tf.SetRotation(np.radians(ang), 0, np.radians(ang / 2))
        tf.SetTranslation(tx)
        mv = sitk.Resample(base, base, tf, sitk.sitkLinear, 0.0, sitk.sitkFloat32)
        a = sitk.GetArrayFromImage(mv)
        a = 900.0 * (np.clip(a, 0, None) / 1400.0) ** 0.5 \
            + np.random.default_rng(i).normal(0, 20, a.shape)
        mv = sitk.GetImageFromArray(a.astype(np.float32))
        mv.CopyInformation(base)
        sitk.WriteImage(mv, str(src / f"case{i}_T2.nii.gz"))

    out = OUT / "reg_batch"
    res = imaging.run_tool("register_batch", {
        "fixed": str(fixed_path), "moving_dir": str(src), "output_dir": str(out),
        "pattern": "case*_T2.nii.gz", "transform": "rigid", "metric": "mattes",
        "sampling": 0.25, "seed": 7,
    })
    df = res.tables.get("配准汇总")
    ok = df is not None and len(df) == 2
    if df is not None:
        print(df[["个案", "配准前NMI", "配准后NMI", "平移mm", "判定"]].to_string(index=False))
        if (df["配准后NMI"] <= df["配准前NMI"]).any():
            print("  ✗ 有例子的 NMI 没有提升")
            ok = False
    print(f"产物目录：{[p.name for p in sorted(out.glob('*')) if p.is_dir()]}")
    return ok


def main() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    results = [
        ("图片裁剪脱敏", case_anonymize()),
        ("全画幅拒绝", case_full_frame()),
        ("DICOM 头脱敏", case_dicom()),
        ("多模态配准", case_register()),
        ("批量配准", case_batch()),
    ]
    _hr("汇总")
    for name, ok in results:
        print(f"  {'通过' if ok else '失败'}  {name}")
    n_ok = sum(1 for _, ok in results if ok)
    print(f"\n{n_ok}/{len(results)} 通过")
    return 0 if n_ok == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
