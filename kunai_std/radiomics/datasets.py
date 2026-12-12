"""NIfTI-1 读写（纯 numpy，无需 nibabel/SimpleITK）。

为什么要自己写
-------------
医院内网装机时 ``nibabel``/``SimpleITK`` 常被依赖链卡住，而 NIfTI-1 的文件格式
是公开且固定的（348 字节头 + 数据），读写各 100 行即可覆盖医学影像 99% 的用法：
``.nii`` / ``.nii.gz``、int16/float32、体素间距、方向矩阵。

**与 nibabel 的兼容性**：头字段按 NIfTI-1 规范逐字节写，读回后与 nibabel 读同一文件
得到的 ``shape``/``affine``/``dataobj`` 一致（顺序为 Fortran order，即 x 最快变化）。
装了 nibabel 时可用 :func:`to_nibabel` 转换；本模块始终可用，保证流水线不被依赖卡住。

不支持：NIfTI-2、HDF5、4D 以上的时序语义（4D 会按 (x,y,z,t) 读出但只做体积分析）。
"""
from __future__ import annotations

import gzip
import struct
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

#: NIfTI datatype code → (numpy dtype, bytes per voxel)
DTYPES = {
    2: (np.uint8, 1),
    4: (np.int16, 2),
    8: (np.int32, 4),
    16: (np.float32, 4),
    64: (np.float64, 8),
    256: (np.int8, 1),
    512: (np.uint16, 2),
    768: (np.uint32, 4),
}
CODE_OF = {np.dtype(v[0]): k for k, v in DTYPES.items()}

HEADER_SIZE = 348
MAGIC = b"n+1\x00"


@dataclass
class Volume:
    """一幅影像（或掩膜）：数据 + 空间信息。

    数组顺序为 ``(x, y, z)``，与 NIfTI 的 Fortran order 对应；
    ``spacing`` 为 ``(dx, dy, dz)``（mm），``origin`` 为世界坐标原点（mm）。
    """

    data: np.ndarray
    spacing: tuple[float, float, float] = (1.0, 1.0, 1.0)
    origin: tuple[float, float, float] = (0.0, 0.0, 0.0)
    affine: np.ndarray | None = None
    meta: dict = field(default_factory=dict)

    # -- 便捷属性 ---------------------------------------------------------
    @property
    def shape(self) -> tuple[int, ...]:
        return tuple(int(x) for x in self.data.shape)

    @property
    def voxel_volume(self) -> float:
        return float(np.prod(self.spacing))

    def astype(self, dtype) -> Volume:
        return Volume(self.data.astype(dtype), self.spacing, self.origin, self.affine, dict(self.meta))

    def copy(self) -> Volume:
        return Volume(self.data.copy(), self.spacing, self.origin,
                      None if self.affine is None else self.affine.copy(), dict(self.meta))


def _affine_from_spacing(spacing, origin) -> np.ndarray:
    a = np.eye(4, dtype=np.float64)
    a[0, 0], a[1, 1], a[2, 2] = spacing
    a[:3, 3] = origin
    return a


def _spacing_origin_from_affine(affine: np.ndarray):
    spacing = tuple(float(np.linalg.norm(affine[i, :3])) for i in range(3))
    origin = tuple(float(v) for v in affine[:3, 3])
    return spacing, origin


def read_nifti(path: str | Path) -> Volume:
    """读 ``.nii`` / ``.nii.gz``。"""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"影像不存在：{p}")
    opener = gzip.open if p.suffix == ".gz" else open
    with opener(p, "rb") as f:
        header = f.read(HEADER_SIZE)
        if len(header) < HEADER_SIZE:
            raise ValueError(f"{p.name} 不是合法 NIfTI（头部不足 348 字节）")
        if header[344:348] != MAGIC:
            raise ValueError(f"{p.name} 不是 NIfTI-1（magic={header[344:348]!r}）")

        dim = struct.unpack("<8h", header[40:56])
        datatype = struct.unpack("<h", header[70:72])[0]
        pixdim = struct.unpack("<8f", header[76:108])
        vox_offset = struct.unpack("<f", header[108:112])[0]
        scl_slope = struct.unpack("<f", header[112:116])[0]
        scl_inter = struct.unpack("<f", header[116:120])[0]
        qform_code = struct.unpack("<h", header[252:254])[0]
        sform_code = struct.unpack("<h", header[254:256])[0]
        srow = np.array(struct.unpack("<12f", header[280:328]), dtype=np.float64).reshape(3, 4)

        ndim = int(dim[0])
        shape = tuple(int(d) for d in dim[1:ndim + 1])
        if datatype not in DTYPES:
            raise ValueError(f"不支持的 NIfTI datatype={datatype}（支持 {sorted(DTYPES)}）")
        dtype = np.dtype(DTYPES[datatype][0]).newbyteorder("<")

        f.seek(int(vox_offset) if vox_offset >= HEADER_SIZE else HEADER_SIZE)
        raw = f.read()
    count = int(np.prod(shape))
    data = np.frombuffer(raw, dtype=dtype, count=count).reshape(shape, order="F")

    if scl_slope not in (0.0, 1.0) or scl_inter not in (0.0, 0.0):
        data = data.astype(np.float64) * (scl_slope or 1.0) + scl_inter

    if sform_code > 0:
        affine = np.vstack([srow, [0, 0, 0, 1]])
        spacing, origin = _spacing_origin_from_affine(affine)
    else:
        spacing = tuple(float(abs(v)) if v else 1.0 for v in pixdim[1:4])
        origin = (0.0, 0.0, 0.0)
        affine = _affine_from_spacing(spacing, origin)

    return Volume(np.ascontiguousarray(data), spacing, origin, affine,
                  {"qform_code": qform_code, "sform_code": sform_code,
                   "source": str(p), "dtype_code": datatype})


def write_nifti(volume: Volume, path: str | Path, dtype=np.int16, compress: bool | None = None) -> Path:
    """写 NIfTI-1。``dtype`` 默认 int16（影像常规）；浮点特征图请传 ``np.float32``。"""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if compress is None:
        compress = p.suffix == ".gz" or p.name.endswith(".nii.gz")
    if compress and not p.name.endswith(".gz"):
        p = p.with_name(p.name + ".gz")

    data = np.asarray(volume.data)
    target = np.dtype(dtype)
    if target not in CODE_OF:
        target = np.dtype(np.float32)
    # 浮点 → 整数时保留小数会丢精度，这里直接取整（与 SITK 的 CastImageFilter 行为一致）
    if np.issubdtype(target, np.integer):
        data = np.rint(np.nan_to_num(data)).astype(target)
    else:
        data = np.nan_to_num(data.astype(target))
    data = np.asfortranarray(data)

    header = bytearray(HEADER_SIZE)
    struct.pack_into("<i", header, 0, HEADER_SIZE)
    dims = [data.ndim] + list(data.shape) + [1] * (7 - data.ndim)
    struct.pack_into("<8h", header, 40, *[int(d) for d in dims[:8]])
    code = CODE_OF[np.dtype(target)]
    struct.pack_into("<h", header, 70, code)
    struct.pack_into("<h", header, 72, DTYPES[code][1] * 8)
    pixdim = [1.0] + list(volume.spacing) + [1.0] * 4
    struct.pack_into("<8f", header, 76, *pixdim[:8])
    struct.pack_into("<f", header, 108, float(HEADER_SIZE + 4))  # vox_offset：348 头 + 4 字节扩展标志
    struct.pack_into("<f", header, 112, 1.0)                      # scl_slope
    struct.pack_into("<f", header, 116, 0.0)                      # scl_inter
    header[123] = 2                                               # xyzt_units = mm
    struct.pack_into("<h", header, 254, 1)                        # sform_code = scanner
    affine = volume.affine if volume.affine is not None else _affine_from_spacing(
        volume.spacing, volume.origin)
    struct.pack_into("<12f", header, 280, *[float(v) for v in affine[:3, :].reshape(-1)])
    header[344:348] = MAGIC

    payload = bytes(header) + b"\x00\x00\x00\x00" + data.tobytes(order="F")
    if compress:
        with gzip.open(p, "wb") as f:
            f.write(payload)
    else:
        p.write_bytes(payload)
    return p


def to_nibabel(volume: Volume):
    """转成 nibabel.Nifti1Image（装了 nibabel 才有）。"""
    import nibabel as nib

    return nib.Nifti1Image(volume.data, volume.affine if volume.affine is not None
                           else _affine_from_spacing(volume.spacing, volume.origin))


def from_nibabel(img) -> Volume:
    data = np.asanyarray(img.dataobj)
    affine = np.asarray(img.affine, dtype=np.float64)
    spacing, origin = _spacing_origin_from_affine(affine)
    return Volume(data, spacing, origin, affine)


def load_any(path: str | Path) -> Volume:
    """按扩展名分派：``.nii/.nii.gz`` 用内置读写；``.npy`` 直接读数组；
    ``.dcm/.dicom`` 与图片需要可选依赖（pydicom / Pillow）。"""
    p = Path(path)
    low = p.name.lower()
    if low.endswith((".nii", ".nii.gz")):
        return read_nifti(p)
    if p.suffix.lower() == ".npy":
        return Volume(np.load(p))
    if low.endswith((".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff")):
        from PIL import Image

        arr = np.asarray(Image.open(p).convert("L"), dtype=np.float32)
        return Volume(arr, (1.0, 1.0, 1.0), meta={"source": str(p), "kind": "2d_image"})
    if low.endswith((".dcm", ".dicom")):
        return read_dicom_series(p.parent)
    raise ValueError(f"不支持的输入格式：{p.name}（支持 .nii/.nii.gz/.npy/图片/DICOM 目录）")


def read_dicom_series(folder: str | Path) -> Volume:
    """读一个 DICOM 序列目录 → 体积。需要 pydicom。"""
    try:
        import pydicom
    except ImportError as exc:
        raise ImportError(
            "读 DICOM 需要 pydicom：pip install pydicom（或先用 medradiomics 的转换步骤）"
        ) from exc

    files = sorted(Path(folder).glob("*"))
    slices = []
    for f in files:
        try:
            ds = pydicom.dcmread(str(f), force=True)
        except Exception:
            continue
        if hasattr(ds, "PixelData"):
            slices.append(ds)
    if not slices:
        raise ValueError(f"{folder} 下没有可用 DICOM 切片")
    slices.sort(key=lambda d: float(getattr(d, "ImagePositionPatient", [0, 0, 0])[2])
                if hasattr(d, "ImagePositionPatient") else float(getattr(d, "InstanceNumber", 0)))
    arr = np.stack([s.pixel_array.astype(np.float32) * float(getattr(s, "RescaleSlope", 1))
                    - float(getattr(s, "RescaleIntercept", 0)) for s in slices], axis=-1)
    ps = slices[0].PixelSpacing if hasattr(slices[0], "PixelSpacing") else [1.0, 1.0]
    dz = float(getattr(slices[0], "SliceThickness", 1.0))
    return Volume(arr, (float(ps[1]), float(ps[0]), dz),
                  meta={"source": str(folder), "kind": "dicom", "n_slices": len(slices)})
