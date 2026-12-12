"""隐私脱敏（2 个）：图片裁剪脱敏、DICOM 头脱敏。

为什么单独一类
--------------
「把图给人看」和「把图给合作方/投稿/上传」是两件事。后者必须保证三件事同时成立：

1. **像素层面确实少了东西** —— 只裁 1 像素也叫裁剪，但角标上的姓名还在。
   所以这里拒绝「全画幅」：crop 或打码必须真的覆盖掉一片像素，否则直接报错，
   不允许用一次「什么都没改」的操作冒充脱敏。
2. **元数据层面确实干净了** —— JPEG 的 EXIF 里有拍摄设备、GPS、甚至 Photoshop
   历史记录；PNG 有 tEXt 块。临床截图的 EXIF 里出现科室、设备序列号并不罕见。
3. **文件名不携带身份** —— 源文件名常是「张三_20240301.jpg」。默认改成
   ``anon_000001.jpg`` 的顺序名，源名只在用户显式要求时才写进映射表。

DICOM 更麻烦：身份信息写在标签里（PatientName/ID/BirthDate/机构名/医师名），
还有厂商私有标签。只删 PatientName 是不够的，所以这里按 PS3.15 的常用清单批量
清空、清私有标签、重映射 UID，并可选遮蔽「烧录在像素里」的角标。

两者都输出到**新目录**，且拒绝与输入目录重叠 —— 原地覆盖一旦出错就没有回头路。
"""
from __future__ import annotations

import hashlib
import uuid
from pathlib import Path

import numpy as np
import pandas as pd

from .registry import ToolRun, iter_files, mirror_path, register, require, stem_of

# ---------------------------------------------------------------------------
# 公共小工具
# ---------------------------------------------------------------------------
IMAGE_SUFFIX = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}

#: 输出重开时若出现这些键，说明元数据没清干净
_DIRTY_INFO_KEYS = ("exif", "icc_profile", "xmp", "comment", "XML:com.adobe.xmp",
                    "photoshop", "Software")


def _norm_box(text: str | None, what: str) -> tuple[float, float, float, float] | None:
    """解析 ``left,top,right,bottom``（0–1 归一化）。空 → None。"""
    if text is None or str(text).strip() == "":
        return None
    parts = [s.strip() for s in str(text).replace("，", ",").split(",")]
    if len(parts) != 4:
        raise ValueError(f"{what} 需要 4 个数（左,上,右,下，0–1 归一化），收到 {text!r}")
    try:
        vals = tuple(float(v) for v in parts)
    except ValueError as exc:
        raise ValueError(f"{what} 含非数字：{text!r}") from exc
    left, top, right, bottom = vals
    if not all(0.0 <= v <= 1.0 for v in vals):
        raise ValueError(f"{what} 的每个数都要在 0–1 之间，收到 {vals}")
    # 日期水印常常只有 0.5% 高，门槛放到 0.5% 而不是 1%
    if right - left <= 0.005 or bottom - top <= 0.005:
        raise ValueError(f"{what} 宽或高不足 0.5%，等于没改：{vals}")
    return left, top, right, bottom


def _norm_boxes(text: str | None) -> list[tuple[float, float, float, float]]:
    """解析多个矩形，用 ``;`` 或换行分隔。"""
    if text is None or str(text).strip() == "":
        return []
    chunks = [c for c in str(text).replace("；", ";").replace("\n", ";").split(";") if c.strip()]
    return [_norm_box(c, f"打码区 {i + 1}") for i, c in enumerate(chunks)]


def _pixel_box(box, width: int, height: int) -> tuple[int, int, int, int]:
    left, top, right, bottom = box
    x0 = max(0, min(width - 1, int(np.floor(left * width))))
    y0 = max(0, min(height - 1, int(np.floor(top * height))))
    x1 = max(x0 + 1, min(width, int(np.ceil(right * width))))
    y1 = max(y0 + 1, min(height, int(np.ceil(bottom * height))))
    return x0, y0, x1, y1


def _is_full_frame(box, width: int, height: int) -> bool:
    x0, y0, x1, y1 = _pixel_box(box, width, height)
    # 允许 1 像素的取整误差
    return x0 <= 1 and y0 <= 1 and x1 >= width - 1 and y1 >= height - 1


def _safe_output(input_root: Path, output_root: Path) -> Path:
    """输出目录不能落在输入目录里，也不能反过来包含输入。"""
    a = input_root.resolve()
    b = output_root.resolve()
    if a == b or a in b.parents or b in a.parents:
        raise ValueError(f"输出目录不能与输入目录重叠：输入 {a}，输出 {b}。"
                         "脱敏是破坏性操作，原地覆盖无法回退。")
    return b


def _open_rgb(path: Path):
    """读图并按 EXIF 方向转正；返回 (image, 原始模式, 源 EXIF 键数)。"""
    Image = require("PIL.Image", "图片脱敏")
    ImageOps = require("PIL.ImageOps", "图片脱敏")
    img = Image.open(path)
    n_tags = 0
    try:
        exif = img.getexif()
        n_tags = len(dict(exif))
        # 0x8769 = Exif 子 IFD，GPS 在 0x8825；这些不数进来会低估「清掉了多少」
        for ifd_tag in (0x8769, 0x8825):
            if ifd_tag in exif:
                n_tags += len(dict(exif.get_ifd(ifd_tag)))
    except Exception:  # noqa: BLE001 - 损坏的 EXIF 不该阻断脱敏
        n_tags = 0
    mode = img.mode
    try:
        img = ImageOps.exif_transpose(img)  # 手机/相机照片常带方向标记
    except Exception:  # noqa: BLE001
        pass
    return img, mode, n_tags


def _to_saveable(img, mode: str):
    """统一成可写 JPEG/PNG 的模式；16 位灰度压到 8 位（JPEG 不支持 16 位）。"""
    Image = require("PIL.Image", "图片脱敏")
    if mode in ("I;16", "I;16B", "I;16L", "I", "F"):
        arr = np.asarray(img).astype(np.float64)
        hi = float(arr.max()) or 1.0
        arr = np.clip(arr / hi * 255.0, 0, 255).astype(np.uint8)
        return Image.fromarray(arr, mode="L"), "L"
    if img.mode == "RGBA":
        bg = Image.new("RGB", img.size, (255, 255, 255))
        bg.paste(img, mask=img.split()[3])
        return bg, "RGB"
    if img.mode == "P":
        return img.convert("RGB"), "RGB"
    if img.mode == "CMYK":
        return img.convert("RGB"), "RGB"
    return img, img.mode


def _redact(img, boxes, style: str):
    """在指定归一化矩形内涂黑/高斯模糊/马赛克。返回处理后的图。"""
    Image = require("PIL.Image", "图片脱敏")
    from PIL import ImageFilter

    w, h = img.size
    out = img
    for box in boxes:
        x0, y0, x1, y1 = _pixel_box(box, w, h)
        region = out.crop((x0, y0, x1, y1))
        if style == "black":
            patch = None
        elif style == "pixelate":
            # 马赛克块边长取区域短边的 1/12，至少 4 像素，保住「这里有东西」的视觉线索
            block = max(4, min(region.size) // 12)
            small = region.resize((max(1, region.width // block),
                                   max(1, region.height // block)),
                                  resample=Image.BICUBIC)
            patch = small.resize(region.size, resample=Image.NEAREST)
        else:
            radius = max(6.0, min(region.size) / 8.0)
            patch = region.filter(ImageFilter.GaussianBlur(radius=radius))
        out = out.copy()
        if patch is None:
            out.paste((0, 0, 0), (x0, y0, x1, y1))
        else:
            out.paste(patch, (x0, y0, x1, y1))
    return out


def _verify_clean(dst: Path) -> list[str]:
    """重开输出文件，确认元数据确实没了。返回仍存在的可疑键。"""
    Image = require("PIL.Image", "图片脱敏")
    left = []
    with Image.open(dst) as chk:
        try:
            exif = dict(chk.getexif())
            if exif:
                left.append(f"EXIF({len(exif)} 项)")
        except Exception:  # noqa: BLE001
            pass
        for k in _DIRTY_INFO_KEYS:
            if k in (chk.info or {}):
                left.append(str(k))
    return left


def _ghash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


# ---------------------------------------------------------------------------
# 1. 图片裁剪脱敏
# ---------------------------------------------------------------------------
@register(
    "anon_crop_images", "图片裁剪脱敏", "privacy",
    "批量裁掉身份角标（姓名/住院号/日期水印），可再加区域打码，"
    "同时彻底清除 EXIF/ICC/XMP 等元数据，按匿名序号重命名输出到新目录。",
    params=[
        {"key": "input_dir", "label": "原图目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "脱敏输出目录", "type": "dir", "required": True},
        {"key": "crop", "label": "裁剪框(左,上,右,下)", "type": "text", "default": "",
         "help": "0–1 归一化，例如 0.18,0.06,1,1 表示裁掉左侧 18% 与上方 6%；留空=不裁"},
        {"key": "redact", "label": "打码区(可多个)", "type": "text", "default": "",
         "help": "0–1 归一化矩形，分号分隔，例如 0.02,0.9,0.4,0.98;0.7,0.02,0.98,0.1"},
        {"key": "style", "label": "打码样式", "type": "select", "default": "black",
         "choices": ["black", "blur", "pixelate"]},
        {"key": "quality", "label": "JPEG 质量", "type": "int", "default": 95,
         "help": "80–100；低于 80 会被多数期刊要求重传"},
        {"key": "prefix", "label": "匿名文件名前缀", "type": "text", "default": "anon"},
        {"key": "keep_names", "label": "保留原文件名", "type": "bool", "default": False,
         "help": "仅当文件名本身不含身份信息时才勾选"},
        {"key": "write_mapping", "label": "导出源文件名映射表", "type": "bool", "default": False,
         "help": "映射表本身是敏感文件，需自行保管，勿随数据外发"},
    ],
    needs=("PIL",),
    note="裁剪框与打码区都按每张图自身尺寸换算；若两者都没真的改到像素，直接报错。",
)
def anon_crop_images(input_dir: str, output_dir: str, crop: str = "", redact: str = "",
                     style: str = "black", quality: int = 95, prefix: str = "anon",
                     keep_names: bool = False, write_mapping: bool = False, run=None):
    Image = require("PIL.Image", "图片脱敏")
    Image.MAX_IMAGE_PIXELS = None          # 病理全景图会超过 PIL 默认的解压炸弹阈值
    src_root = Path(input_dir)
    out_root = _safe_output(src_root, Path(output_dir))
    quality = int(quality)
    if not 80 <= quality <= 100:
        raise ValueError(f"JPEG 质量必须在 80–100，收到 {quality}")
    prefix = (str(prefix or "anon").strip() or "anon")
    if not all(c.isalnum() or c in "_-" for c in prefix):
        raise ValueError(f"匿名前缀只允许字母、数字、下划线、短横线，收到 {prefix!r}")
    style = str(style or "black").lower()
    if style not in ("black", "blur", "pixelate"):
        raise ValueError(f"style 只能是 black/blur/pixelate，收到 {style}")

    crop_box = _norm_box(crop, "裁剪框")
    redact_boxes = _norm_boxes(redact)
    if crop_box is None and not redact_boxes:
        raise ValueError("裁剪框与打码区至少填一个：不做任何像素改动的输出不叫脱敏。")

    t = ToolRun("图片裁剪脱敏", run, tool="anon_crop_images")
    files = iter_files(src_root, IMAGE_SUFFIX)
    if not files:
        raise FileNotFoundError(f"{src_root} 下没有找到图片（支持 {sorted(IMAGE_SUFFIX)}）")
    # 先拿第一张量一下：全画幅等于什么都没裁，这类「假脱敏」必须当场拦下，
    # 否则用户会拿到一批「看起来处理过了」的原图
    if crop_box is not None:
        probe, _, _ = _open_rgb(files[0])
        probe_w, probe_h = probe.size
        probe.close()
        if _is_full_frame(crop_box, probe_w, probe_h):
            raise ValueError(
                f"裁剪框等于全画幅（{probe_w}×{probe_h}），没有裁掉任何像素。"
                "请把左/上/右/下调到角标之内；若只想打码，请留空裁剪框。")
    out_root.mkdir(parents=True, exist_ok=True)

    rows: list[dict] = []
    mapping: list[dict] = []
    used: set[str] = set()
    previews: list[dict] = []
    removed_tags = 0
    idx = 0

    for p in files:
        try:
            img, src_mode, n_tags = _open_rgb(p)
            w0, h0 = img.size
            work, _ = _to_saveable(img, src_mode)
            if crop_box is not None:
                if _is_full_frame(crop_box, w0, h0):
                    raise ValueError("裁剪框等于全画幅，没有裁掉任何像素")
                work = work.crop(_pixel_box(crop_box, w0, h0))
            if redact_boxes:
                work = _redact(work, redact_boxes, style)
            w1, h1 = work.size

            if keep_names:
                base = stem_of(p)
                name = f"{base}.jpg"
                k = 2
                while name.casefold() in used:
                    name = f"{base}__{k}.jpg"
                    k += 1
            else:
                idx += 1
                name = f"{prefix}_{idx:06d}.jpg"
            used.add(name.casefold())
            dst = out_root / name

            # 关键：清空 info 与 exif。PIL 在保存 JPEG 时会回填 im.info["comment"]、
            # icc_profile、exif 等键，只传 quality 是不够的。
            work.info = {}
            save_kw = {"quality": quality, "optimize": True, "progressive": False}
            work.save(dst, format="JPEG", **save_kw)

            left = _verify_clean(dst)
            if left:
                dst.unlink(missing_ok=True)      # 不让残留元数据的文件留在输出目录
                t.fail(p, RuntimeError(f"输出仍残留元数据：{left}"))
                continue
            removed_tags += n_tags
            rows.append({
                "输出文件": name, "原尺寸": f"{w0}×{h0}", "脱敏后": f"{w1}×{h1}",
                "裁掉面积%": round((1 - (w1 * h1) / (w0 * h0)) * 100, 1),
                "清除EXIF项": n_tags, "打码区数": len(redact_boxes),
                "源指纹": _ghash(p),
            })
            mapping.append({"输出文件": name, "源文件名": p.name,
                            "相对路径": str(p.relative_to(src_root))})
            if len(previews) < 4:
                previews.append({"name": name, "orig": img.copy(), "done": work.copy(),
                                 "crop": crop_box, "redact": redact_boxes})
            t.ok(p, dst)
            img.close()
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)

    if rows:
        df = pd.DataFrame(rows)
        t.res.add_table("脱敏清单", df)
        t.res.add_metric("清除 EXIF 项", removed_tags)
        t.res.add_metric("平均裁掉面积%", round(float(df["裁掉面积%"].mean()), 1))
    if write_mapping and mapping:
        mpath = out_root / "文件名映射.csv"
        pd.DataFrame(mapping).to_csv(mpath, index=False, encoding="utf-8-sig")
        t.res.add_text(f"映射表：{mpath}（含源文件名，属敏感文件，不要随数据外发）")

    # 对比图：上排原图、下排处理后，红框标出裁剪线与打码区，便于一眼确认位置对不对
    if previews:
        try:
            t.res.add_figure(_preview_figure(previews), "脱敏前后对比")
        except Exception as exc:  # noqa: BLE001
            t.res.warn(f"对比图生成失败：{type(exc).__name__}: {exc}")

    t.res.add_metric("脱敏张数", len(rows))
    if not rows and t.failed:
        # 一张都没成功 = 系统性错误（框选错、目录选错、格式不支持），
        # 直接把第一条原因抛出去，不要留一个「失败 3 / 成功 0」的模糊结果
        first = t.failed[0]
        raise RuntimeError(f"全部失败，首条原因：{first['error']}（{first['file']}）")
    return t.finish(
        note="输出目录内所有图片已重写为无 EXIF/ICC/XMP 的 JPEG；"
             "原始文件未被修改。抽查时请确认关键角标确实落在裁剪框外。")


def _preview_figure(previews: list[dict]):
    """脱敏前后对比图（最多 4 例）。"""
    import matplotlib.pyplot as plt
    from PIL import ImageDraw

    from ...core.fonts import set_font

    set_font("zh")
    n = len(previews)
    fig, axes = plt.subplots(2, n, figsize=(3.1 * n, 5.4), squeeze=False)
    for j, item in enumerate(previews):
        orig = item["orig"].convert("RGB")
        done = item["done"].convert("RGB")
        # 原图上画裁剪线与打码框
        marked = orig.copy()
        dr = ImageDraw.Draw(marked)
        w, h = marked.size
        if item["crop"]:
            x0, y0, x1, y1 = _pixel_box(item["crop"], w, h)
            dr.rectangle([x0, y0, x1 - 1, y1 - 1], outline=(220, 30, 30), width=max(2, w // 300))
        for b in item["redact"]:
            dr.rectangle(_pixel_box(b, w, h), outline=(30, 90, 220), width=max(2, w // 300))
        axes[0][j].imshow(marked)
        axes[0][j].set_title(f"原图（红=裁剪，蓝=打码）\n{item['name']}", fontsize=8)
        axes[1][j].imshow(done)
        axes[1][j].set_title("脱敏后", fontsize=8)
        for ax in (axes[0][j], axes[1][j]):
            ax.axis("off")
    fig.tight_layout()
    return fig


# ---------------------------------------------------------------------------
# 2. DICOM 头脱敏
# ---------------------------------------------------------------------------
#: PS3.15 基本应用级保密性配置文件里最常见的身份/机构字段
PHI_TAGS = [
    "PatientName", "PatientID", "IssuerOfPatientID", "OtherPatientIDs",
    "OtherPatientNames", "PatientBirthDate", "PatientBirthTime", "PatientAddress",
    "PatientTelephoneNumbers", "PatientMotherBirthName", "PatientReligiousPreference",
    "PatientComments", "PatientInsurancePlanCodeSequence", "MilitaryRank",
    "AccessionNumber", "StudyID", "InstitutionName", "InstitutionAddress",
    "InstitutionalDepartmentName", "StationName", "DeviceSerialNumber",
    "ReferringPhysicianName", "PerformingPhysicianName", "NameOfPhysiciansReadingStudy",
    "OperatorsName", "PhysiciansOfRecord", "RequestingPhysician",
    "AdmittingDiagnosesDescription", "AdditionalPatientHistory", "Occupation",
    "MedicalRecordLocator", "FillerOrderNumberImagingServiceRequest",
    "PlacerOrderNumberImagingServiceRequest", "OrderEnteredBy", "OrderCallbackPhoneNumber",
]

#: 描述性字段：默认保留，因为下游按它们筛序列（清了就分不清 T1/T2）
KEEP_DEFAULT = ["Modality", "StudyDescription", "SeriesDescription", "ProtocolName",
                "BodyPartExamined", "Manufacturer", "ManufacturerModelName",
                "MagneticFieldStrength", "SliceThickness", "KVP", "WindowCenter",
                "WindowWidth", "Rows", "Columns", "PixelSpacing"]

UID_TAGS = ["StudyInstanceUID", "SeriesInstanceUID", "SOPInstanceUID",
            "FrameOfReferenceUID", "MediaStorageSOPInstanceUID",
            "ReferencedSOPInstanceUID", "RelatedFrameOfReferenceUID"]


def _new_uid(keep: dict[str, str], old: str) -> str:
    """同一原始 UID 映射到同一新 UID（Study/Series 的引用才不会断）。"""
    if old in keep:
        return keep[old]
    new = f"2.25.{uuid.uuid4().int}"
    keep[old] = new
    return new


@register(
    "anon_dicom_headers", "DICOM 头脱敏", "privacy",
    "批量清空 DICOM 中的患者/机构/医师等身份标签与厂商私有标签，"
    "重映射 Study/Series/SOP UID，可选抹掉烧录在像素角标里的信息。",
    params=[
        {"key": "input_dir", "label": "DICOM 目录", "type": "dir", "required": True},
        {"key": "output_dir", "label": "脱敏输出目录", "type": "dir", "required": True},
        {"key": "burned_in_crop", "label": "烧录角标区域(可空)", "type": "text", "default": "",
         "help": "0–1 归一化 左,上,右,下，例如 0,0,0.35,0.08；只抹角标、不动诊断区域"},
        {"key": "remap_uid", "label": "重映射 UID", "type": "bool", "default": True,
         "help": "不重映射时，不同中心的数据仍能通过 UID 追溯到同一检查"},
        {"key": "drop_private", "label": "删除厂商私有标签", "type": "bool", "default": True},
        {"key": "date_shift_days", "label": "日期整体平移(天)", "type": "int", "default": 0,
         "help": "保留相对时间间隔的同时打乱绝对日期；0=不处理"},
        {"key": "prefix", "label": "输出文件名前缀", "type": "text", "default": "anon"},
    ],
    needs=("pydicom",),
    note="默认保留 Modality/序列描述/扫描参数，否则下游分不清 T1 与 T2；请在报告里核对保留项。",
)
def anon_dicom_headers(input_dir: str, output_dir: str, burned_in_crop: str = "",
                       remap_uid: bool = True, drop_private: bool = True,
                       date_shift_days: int = 0, prefix: str = "anon", run=None):
    pydicom = require("pydicom", "DICOM 头脱敏")
    src_root = Path(input_dir)
    out_root = _safe_output(src_root, Path(output_dir))
    crop_box = _norm_box(burned_in_crop, "烧录角标区域")
    shift = int(date_shift_days or 0)

    t = ToolRun("DICOM 头脱敏", run, tool="anon_dicom_headers")
    files = iter_files(src_root, {".dcm"})
    if not files:
        # 有些导出没有 .dcm 扩展名：按「有 DICM 魔数」再兜一次
        files = [p for p in iter_files(src_root, None)
                 if p.is_file() and p.suffix.lower() not in (".json", ".csv", ".txt", ".xml")
                 and _looks_dicom(p)]
    if not files:
        raise FileNotFoundError(f"{src_root} 下没有识别到 DICOM 文件")

    out_root.mkdir(parents=True, exist_ok=True)
    uid_map: dict[str, str] = {}
    rows: list[dict] = []
    idx = 0
    n_tag = n_priv = n_uid = n_pix = 0

    for p in files:
        try:
            ds = pydicom.dcmread(str(p), force=False)
            cleared: list[str] = []
            for name in PHI_TAGS:
                if name in ds and name not in KEEP_DEFAULT:
                    # 序列型 VR（SQ）不能直接赋空串，统一走删除
                    try:
                        if ds[name].VR == "SQ":
                            del ds[name]
                        else:
                            setattr(ds, name, "")
                        cleared.append(name)
                    except Exception:  # noqa: BLE001
                        try:
                            del ds[name]
                            cleared.append(name)
                        except Exception:  # noqa: BLE001
                            continue
            # PatientSex 属准标识符但研究必需，保留并在报告里显式列出
            dropped_priv = 0
            if drop_private:
                priv = [tag for tag in ds.keys() if tag.is_private]
                for tag in priv:
                    try:
                        del ds[tag]
                        dropped_priv += 1
                    except Exception:  # noqa: BLE001
                        continue
            if shift:
                for name in ("StudyDate", "SeriesDate", "AcquisitionDate", "ContentDate"):
                    if name in ds:
                        try:
                            el = ds.data_element(name)
                            el.value = _shift_date(el.value, shift)
                            cleared.append(name + "(平移)")
                        except Exception:  # noqa: BLE001
                            continue
            if remap_uid:
                for name in UID_TAGS:
                    if name in ds and ds[name].value:
                        # 注意 pydicom 的 ds.get(keyword) 返回的是「值」不是 DataElement，
                        # 要改值必须走 ds[name].value
                        ds[name].value = _new_uid(uid_map, str(ds[name].value))
                        n_uid += 1
                fm = getattr(ds, "file_meta", None)
                if fm is not None and fm.get("MediaStorageSOPInstanceUID"):
                    fm.MediaStorageSOPInstanceUID = _new_uid(
                        uid_map, str(fm.MediaStorageSOPInstanceUID))

            if crop_box is not None:
                arr = ds.pixel_array
                h, w = arr.shape[:2]
                if _is_full_frame(crop_box, w, h):
                    raise ValueError("烧录角标区域等于全画幅，会抹掉整幅图像")
                x0, y0, x1, y1 = _pixel_box(crop_box, w, h)
                arr = arr.copy()
                if arr.ndim == 2:
                    arr[y0:y1, x0:x1] = 0
                else:
                    arr[y0:y1, x0:x1, :] = 0
                # 形状不变，PixelData 长度仍与 BitsAllocated/Rows/Columns 自洽，
                # 不需要（也不应）手改 VR
                ds.PixelData = arr.tobytes()
                if "BurnedInAnnotation" in ds:
                    ds.BurnedInAnnotation = "NO"
                n_pix += 1

            idx += 1
            name = f"{prefix}_{idx:06d}.dcm"
            dst = out_root / name
            ds.save_as(str(dst), write_like_original=False)   # 重写文件元信息，避免旧 UID 残留
            n_tag += len(cleared)
            n_priv += dropped_priv
            rows.append({"输出文件": name, "源相对路径": str(p.relative_to(src_root)),
                         "清除标签数": len(cleared), "私有标签": dropped_priv,
                         "清除项": ",".join(cleared[:8]) or "—",
                         "源指纹": _ghash(p)})
            t.ok(p, dst)
        except Exception as exc:  # noqa: BLE001
            t.fail(p, exc)

    if rows:
        t.res.add_table("脱敏清单", pd.DataFrame(rows))
    t.res.add_metric("清除身份标签", n_tag)
    t.res.add_metric("删除私有标签", n_priv)
    t.res.add_metric("重映射 UID", n_uid)
    t.res.add_metric("像素遮蔽", n_pix)
    t.res.add_metric("文件数", len(rows))
    t.res.add_table("检查项", pd.DataFrame([
        {"项目": "身份/机构/医师标签", "处理": "清空", "说明": "PS3.15 常用清单"},
        {"项目": "厂商私有标签", "处理": "删除" if drop_private else "保留",
         "说明": "私有标签常含设备与操作者信息"},
        {"项目": "Study/Series/SOP UID", "处理": "重映射" if remap_uid else "保留",
         "说明": "同一原始 UID 映射到同一新 UID，序列关系不断"},
        {"项目": "Modality/序列描述/扫描参数", "处理": "保留", "说明": "下游筛序列必需"},
        {"项目": "PatientSex", "处理": "保留", "说明": "研究必需，但属准标识符，外发前自评风险"},
        {"项目": "烧录角标", "处理": "遮蔽" if crop_box else "未处理",
         "说明": "需人工确认 BurnedInAnnotation=YES 的序列"},
    ]))
    return t.finish(
        note="报告只记录标签名与数量，不记录标签值 —— 报告本身也不应成为泄露渠道。"
             "外发前请用 dcmdump 抽查 3–5 个文件确认无残留。")


def _looks_dicom(path: Path) -> bool:
    """不看扩展名，读 132 字节判断是否 DICOM（Part-10 有 DICM 魔数）。"""
    try:
        with path.open("rb") as fh:
            head = fh.read(132)
        if len(head) >= 132 and head[128:132] == b"DICM":
            return True
        return False
    except OSError:
        return False


def _shift_date(value, days: int) -> str:
    """DICOM 日期（YYYYMMDD）整体平移；解析失败原样返回。"""
    from datetime import datetime, timedelta

    text = str(value or "").strip()
    if len(text) != 8 or not text.isdigit():
        return value
    try:
        dt = datetime.strptime(text, "%Y%m%d") + timedelta(days=days)
        return dt.strftime("%Y%m%d")
    except Exception:  # noqa: BLE001
        return value
