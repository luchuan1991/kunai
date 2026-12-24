"""Figure 工作台 API：结构图生成、AI 草稿、许可汇总。

与 ``/api/charts`` 的分工
-------------------------
charts 是「声明式出图」：选图型 → 选列 → 后端 matplotlib 渲染成位图，用户改不了细节。
draw 是「编辑器」：前端持有场景 JSON，后端只做三件它做不了的事——
按 DSL 排结构图、把中文描述转成初始场景、把素材许可拼成可粘贴的英文段落。

为什么 scene 由后端也会生成一份
------------------------------
前端本地已经能解析 DSL（断网也要能用）。后端再实现一遍是为了两个后手：
① 将来接分支结构（ResNet 残差、U-Net skip）时，布局要算图，放 Python 里好写；
② 让 MCP / 脚本也能直接调，不必经过浏览器。
两边常量必须一致，改布局时同步改 ``static/assets/draw_core.js``。
"""
from __future__ import annotations

import json
import re
import uuid
from typing import Any

import base64
import io

import urllib.error
import urllib.request
from urllib.parse import quote

from ..auth_dep import current_user
from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile

from .. import llm_config, llm_costing, user_llm, user_model
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/draw", tags=["draw"])

W, H = 840, 630
BW, BH, GAP, PAD_TOP, PER_ROW = 104, 52, 28, 78, 6


def _uid() -> str:
    return "o" + uuid.uuid4().hex[:6]


#: 算子 → 展示名与配色。键必须与 draw_core.js 的 OP_MAP 一致。
OP_MAP: dict[str, dict[str, str]] = {
    "input": {"label": "输入", "fill": "#F1F5F9", "ink": "#475569"},
    "conv": {"label": "Conv", "fill": "#E8F0FF", "ink": "#1D4ED8"},
    "pool": {"label": "Pool", "fill": "#EAF6F0", "ink": "#0F6E56"},
    "bn": {"label": "BN", "fill": "#F3F0FF", "ink": "#5B21B6"},
    "relu": {"label": "ReLU", "fill": "#FFF4E6", "ink": "#9A5B12"},
    "gelu": {"label": "GELU", "fill": "#FFF4E6", "ink": "#9A5B12"},
    "fc": {"label": "FC", "fill": "#FDEFF4", "ink": "#9D174D"},
    "gap": {"label": "GAP", "fill": "#EAF6F0", "ink": "#0F6E56"},
    "concat": {"label": "Concat", "fill": "#F3F0FF", "ink": "#5B21B6"},
    "add": {"label": "Add", "fill": "#F3F0FF", "ink": "#5B21B6"},
    "dropout": {"label": "Dropout", "fill": "#F1F5F9", "ink": "#475569"},
    "attn": {"label": "Attention", "fill": "#E8F0FF", "ink": "#1D4ED8"},
    "mhsa": {"label": "MHSA", "fill": "#E8F0FF", "ink": "#1D4ED8"},
    "transformer": {"label": "Transformer", "fill": "#E8F0FF", "ink": "#1D4ED8"},
    "lstm": {"label": "LSTM", "fill": "#EAF6F0", "ink": "#0F6E56"},
    "softmax": {"label": "Softmax", "fill": "#FDEFF4", "ink": "#9D174D"},
    "loss": {"label": "Loss", "fill": "#FDECEC", "ink": "#A32D2D"},
    "unet": {"label": "U-Net", "fill": "#E8F0FF", "ink": "#1D4ED8"},
}


#: 常见别名 → 标准算子键。不认别名会让 "MaxPool" 显示成灰色 MAXPOOL 块，
#: 与旁边彩色的 Conv 格格不入，一眼就是模板没做完。
ALIAS = {"maxpool": "pool", "avgpool": "pool", "conv2d": "conv", "conv1d": "conv",
         "linear": "fc", "dense": "fc", "batchnorm": "bn", "sigmoid": "relu",
         "tanh": "relu", "relu6": "relu", "selfattention": "attn"}


class ModelReq(BaseModel):
    spec: str
    input_size: int = 224
    title: str = "模型结构"


class DraftReq(BaseModel):
    prompt: str


class PdfReq(BaseModel):
    png_base64: str
    width_in: float = Field(gt=0, allow_inf_nan=False)
    height_in: float = Field(gt=0, allow_inf_nan=False)
    title: str = "figure"


@router.post("/pdf")
def make_pdf(req: PdfReq) -> Response:
    """按实际尺寸嵌入浏览器渲染的 PNG，文字和字体由客户端负责。"""
    from PIL import Image

    w, h = req.width_in * 72, req.height_in * 72
    bio = io.BytesIO()
    try:
        data = base64.b64decode(req.png_base64.split(",")[-1], validate=True)
        with Image.open(io.BytesIO(data), formats=["PNG"]) as png:
            if png.width * png.height > 64_000_000:
                raise ValueError
            png.verify()
    except (ValueError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise HTTPException(400, "请提供有效的 PNG，最多 6400 万像素") from exc

    try:
        from reportlab.lib.utils import ImageReader
        from reportlab.pdfgen.canvas import Canvas
    except ImportError:
        with Image.open(io.BytesIO(data)) as png:
            dpi = (png.width / req.width_in, png.height / req.height_in)
            png.convert("RGB").save(bio, "PDF", dpi=dpi, quality=100, subsampling=0)
    else:
        pdf = Canvas(bio, pagesize=(w, h))
        pdf.drawImage(ImageReader(io.BytesIO(data)), 0, 0, w, h)
        pdf.save()
    name = quote((req.title or "figure")[:40], safe="")
    return Response(content=bio.getvalue(), media_type="application/pdf",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{name}.pdf"})


def _blank() -> dict[str, Any]:
    return {"version": 1, "canvas": {"w": W, "h": H, "preset": "custom"},
            "objects": [], "meta": {"author": "", "journal": ""}}


def _parse_spec(spec: str) -> list[dict[str, Any]]:
    """``Conv(3,64,k3,s1) > BN > ReLU`` → [{name, args, kv}, ...]

    允许中文标点与箭头写法，因为用户是从论文里复制过来的。
    """
    raw = re.sub(r"[，、]", ",", spec)
    raw = re.sub(r"→|->|—>|=>", ">", raw)
    ops = []
    for seg in [s.strip() for s in raw.split(">") if s.strip()]:
        m = re.match(r"^([A-Za-z_][A-Za-z0-9_\-]*)\s*(?:\((.*)\))?$", seg)
        if not m:
            ops.append({"name": seg.lower(), "args": [], "kv": {}})
            continue
        args, kv = [], {}
        for tok in [t.strip() for t in (m.group(2) or "").split(",") if t.strip()]:
            if "=" in tok:
                k, v = tok.split("=", 1)
                kv[k.strip().lower()] = v.strip()
                continue
            tight = re.match(r"^([kspg])(\d+)$", tok, re.I)
            if tight:
                kv[tight.group(1).lower()] = tight.group(2)
                continue
            args.append(tok)
        ops.append({"name": m.group(1).lower(), "args": args, "kv": kv})
    return ops


def _out_size(hw: int, op: dict[str, Any]) -> int | None:
    """卷积/池化的输出边长。算不出来就返回 None，不要瞎猜。"""
    try:
        k = int(op["kv"].get("k") or (op["args"][2] if len(op["args"]) > 2 else 0))
        s = int(op["kv"].get("s") or (op["args"][3] if len(op["args"]) > 3 else 1)) or 1
        p = int(op["kv"].get("p") or 0)
    except (TypeError, ValueError):
        return None
    if not k or not hw:
        return None
    return (hw + 2 * p - k) // s + 1


def build_model_scene(spec: str, input_size: int = 224, title: str = "模型结构") -> dict[str, Any]:
    ops = _parse_spec(spec)
    scene = _blank()
    hw = int(input_size or 0)
    last_id = None
    for i, op in enumerate(ops):
        key = ALIAS.get(op["name"], op["name"])
        meta = OP_MAP.get(key, {"label": op["name"].upper(), "fill": "#F1F5F9", "ink": "#475569"})
        row, col = divmod(i, PER_ROW)
        count = min(PER_ROW, len(ops))
        if row % 2:
            col = PER_ROW - 1 - col
        total_w = count * BW + (count - 1) * GAP
        x = (W - total_w) / 2 + col * (BW + GAP)
        y = PAD_TOP + row * (BH + 74)
        size = _out_size(hw, op) if key in {"conv", "pool"} else None
        if size:
            hw = size
        sub = f"{hw}×{hw}" if size else "→".join(op["args"][:2])
        node = {"id": _uid(), "type": "block", "x": round(x), "y": y, "w": BW, "h": BH,
                "z": i * 2 + 10, "text": meta["label"], "sub": sub,
                "fill": meta["fill"], "stroke": meta["ink"], "size": 12}
        scene["objects"].append(node)
        if last_id:
            scene["objects"].append({"id": _uid(), "type": "arrow", "from": last_id, "to": node["id"],
                                     "semantics": "stimulate", "width": 1.5, "z": i * 2 + 9})
        last_id = node["id"]

    rows = max(1, -(-len(ops) // PER_ROW))
    scene["canvas"]["h"] = max(H, PAD_TOP + rows * (BH + 74) + 40)
    scene["objects"].append({"id": _uid(), "type": "text", "x": W / 2, "y": 36, "z": 999,
                             "text": title, "size": 15, "stroke": "#1c2230", "anchor": "middle"})
    scene["objects"].append({"id": _uid(), "type": "text", "x": W / 2, "y": PAD_TOP + rows * (BH + 74) + 6,
                             "z": 999, "text": f"输入 {input_size}×{input_size}，箭头为前向传播",
                             "size": 11, "stroke": "#6b7484", "anchor": "middle"})
    return scene


# ---------------------------------------------------------------- 草稿规则

def _chain(scene: dict[str, Any], nodes: list[tuple[str, str, str, str]], title: str,
           inhibit: tuple[int, int] | None = None) -> dict[str, Any]:
    """水平四联图：图标 + 下方标签 + 激活箭头，可选一条抑制边。"""
    ids = []
    for i, (asset, text, fill, ink) in enumerate(nodes):
        x = 60 + i * 190
        node = {"id": _uid(), "type": "icon", "asset": asset, "x": x, "y": 96, "w": 96, "h": 96,
                "z": 10 + i, "fill": fill, "stroke": ink}
        scene["objects"].append(node)
        scene["objects"].append({"id": _uid(), "type": "text", "x": x + 48, "y": 214,
                                 "z": 20 + i, "text": text, "size": 13})
        ids.append(node["id"])
    for i in range(len(ids) - 1):
        scene["objects"].append({"id": _uid(), "type": "arrow", "from": ids[i], "to": ids[i + 1],
                                 "semantics": "stimulate", "z": 40 + i})
    if inhibit:
        a, b = inhibit
        scene["objects"].append({"id": _uid(), "type": "arrow", "from": ids[a], "to": ids[b],
                                 "semantics": "inhibit", "z": 60, "text": "负反馈"})
    scene["objects"].append({"id": _uid(), "type": "text", "x": W / 2, "y": 44, "z": 999,
                             "text": title, "size": 15, "anchor": "middle"})
    return scene


#: 关键词 → 预置场景。命中即用，不命中走通用流程。
#: 这些不是「智能」，是兜底：模型不在线时也得有东西出来，否则演示会当场哑火。
RULES: list[tuple[tuple[str, ...], str]] = [
    (("avf", "透析", "血管通路", "内瘘", "ckd", "尿毒症", "肾"),
     "ckd"),
    (("炎症", "免疫", "巨噬", "细胞因子", "nf"), "inflam"),
    (("肿瘤", "癌", "微环境", "pd-l1", "tme"), "tumor"),
    (("纤维化", "纤维"), "fibro"),
]


def _rule_scene(prompt: str) -> tuple[dict[str, Any], str] | None:
    p = prompt.lower()
    hit = next((k for kws, k in RULES if any(w in p for w in kws)), None)
    if hit == "ckd":
        return _chain(_blank(), [
            ("cytokine", "尿毒症毒素", "#FDECEC", "#A32D2D"),
            ("cell_membrane", "内皮损伤", "#FFF4E6", "#9A5B12"),
            ("tubule", "内膜增生", "#FFF4E6", "#9A5B12"),
            ("channel", "管腔狭窄", "#E8F0FF", "#1D4ED8"),
        ], "血液透析通路失功机制", inhibit=(2, 1)), "按「毒素—内皮—增生—狭窄」四段铺开，附一条负反馈抑制边"
    if hit == "inflam":
        return _chain(_blank(), [
            ("virus", "病原刺激", "#FDECEC", "#A32D2D"),
            ("receptor_7tm", "受体激活", "#E8F0FF", "#1D4ED8"),
            ("cytokine", "细胞因子释放", "#FFF4E6", "#9A5B12"),
            ("cell_generic", "组织损伤", "#F3F0FF", "#5B21B6"),
        ], "炎症反应通路", inhibit=(2, 0)), "按「刺激—受体—因子—损伤」铺开"
    if hit == "tumor":
        return _chain(_blank(), [
            ("cell_generic", "肿瘤细胞", "#FDECEC", "#A32D2D"),
            ("exosome", "外泌体", "#FDEFF4", "#9D174D"),
            ("receptor_7tm", "免疫检查点", "#E8F0FF", "#1D4ED8"),
            ("flow_validate", "免疫逃逸", "#F3F0FF", "#5B21B6"),
        ], "肿瘤免疫微环境", inhibit=(2, 1)), "按「肿瘤—囊泡—检查点—逃逸」铺开"
    if hit == "fibro":
        return _chain(_blank(), [
            ("cell_generic", "损伤上皮", "#FFF4E6", "#9A5B12"),
            ("cytokine", "TGF-β", "#FDECEC", "#A32D2D"),
            ("enzyme", "成纤维细胞活化", "#FDEFF4", "#9D174D"),
            ("tubule", "基质沉积", "#F3F0FF", "#5B21B6"),
        ], "纤维化进程"), "按「损伤—因子—活化—沉积」铺开"
    return None


def _flow_scene(prompt: str) -> dict[str, Any]:
    scene = _blank()
    steps = [("flow_patient", "研究对象"), ("flow_sample", "样本采集"), ("flow_assay", "指标检测"),
             ("flow_model", "模型构建"), ("flow_validate", "内外验证"), ("flow_report", "论文报告")]
    bw, bh, gap_y, x0 = 300, 88, 30, (W - 300) / 2
    ids = []
    for i, (asset, text) in enumerate(steps):
        y = 54 + i * (bh + gap_y)
        box = {"id": _uid(), "type": "rect", "x": x0, "y": y, "w": bw, "h": bh, "rx": 10,
               "fill": "#F8FAFD", "stroke": "#C7D0E0", "z": 5 + i}
        scene["objects"].append(box)
        scene["objects"].append({"id": _uid(), "type": "text", "x": x0 + 118, "y": y + bh / 2,
                                 "z": 6 + i, "text": text, "size": 15})
        scene["objects"].append({"id": _uid(), "type": "icon", "asset": asset, "x": x0 + 26,
                                 "y": y + 12, "w": 64, "h": 64, "z": 7 + i,
                                 "fill": "#EAF0FF", "stroke": "#2F6BFF"})
        ids.append(box["id"])
    for i in range(len(ids) - 1):
        scene["objects"].append({"id": _uid(), "type": "arrow", "from": ids[i], "to": ids[i + 1],
                                 "semantics": "stimulate", "z": 30 + i})
    scene["objects"].append({"id": _uid(), "type": "text", "x": W / 2, "y": 30, "z": 999,
                             "text": prompt[:40] or "研究流程", "size": 15, "anchor": "middle"})
    return scene


# ---------------------------------------------------------------- 路由

@router.get("/assets")
def assets() -> dict[str, Any]:
    """素材包目录。内置图形在前端 draw_assets.js；这里只报「还能接什么」。"""
    return {"ok": True, "packs": [
        {"id": "builtin", "name": "kunai 内置", "license": "自绘", "count": 46,
         "note": "细胞、分子、器材、深度学习算子、研究流程"},
        {"id": "mlvisuals", "name": "ML Visuals (dair.ai)", "license": "MIT", "count": 130,
         "note": "130 页机器学习图库，含 ML and Health 专章；可商用，建议在 Methods 致谢"},
        {"id": "servier", "name": "Servier Medical Art", "license": "CC BY 3.0", "count": 3000,
         "status": "待接入", "note": "器官与细胞主力素材，导出需署名"},
        {"id": "reactome", "name": "Reactome Icon Library", "license": "CC0", "count": 200,
         "status": "待接入", "note": "通路元件"},
        {"id": "bioart", "name": "NIH BIOART 2.0", "license": "Public Domain", "count": 2500,
         "status": "待接入", "note": "病毒、器材"},
    ]}


def _table_from_bytes(name: str, raw: bytes) -> dict[str, Any]:
    suffix = "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""
    header: list[str] = []
    rows: list[list[Any]] = []
    if suffix in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        ws = wb.worksheets[0]
        for i, row in enumerate(ws.iter_rows(values_only=True)):
            vals = ["" if v is None else v for v in row]
            if i == 0:
                header = [str(v) for v in vals]
            elif any(str(v).strip() for v in vals):
                rows.append(vals)
            if i >= 5000:
                break
    elif suffix == ".xls":
        import xlrd
        book = xlrd.open_workbook(file_contents=raw)
        sh = book.sheet_by_index(0)
        if sh.nrows:
            header = [str(v) for v in sh.row_values(0)]
            for r in range(1, min(sh.nrows, 5001)):
                rows.append(sh.row_values(r))
    elif suffix in (".csv", ".tsv", ".txt"):
        text = None
        for enc in ("utf-8-sig", "utf-8", "gbk", "utf-16"):
            try:
                text = raw.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise HTTPException(400, "无法识别文件编码，请另存为 UTF-8")
        lines = [l for l in text.splitlines() if l.strip()]
        if not lines:
            raise HTTPException(400, "文件是空的")
        sep = "\t" if ("\t" in lines[0] or suffix == ".tsv") else ","
        for i, line in enumerate(lines[:5001]):
            vals = [c.strip().strip('"') for c in line.split(sep)]
            if i == 0:
                header = vals
            else:
                rows.append(vals)
    else:
        raise HTTPException(400, "支持 .xlsx / .xls / .csv / .tsv / .txt")
    if not header:
        raise HTTPException(400, "未读到表头")
    return {"ok": True, "header": header, "rows": rows[:5000]}


@router.post("/table")
async def table(file: UploadFile = File(...)):
    """读取分组拟合散点图的数据表：首行表头，前三列 X / Y / group。"""
    name = (file.filename or "data.csv").replace("\\", "/").split("/")[-1]
    raw = await file.read()
    if len(raw) > 12 * 1024 * 1024:
        raise HTTPException(413, "文件超过 12 MB，请截取需要的部分")
    return _table_from_bytes(name, raw)


@router.post("/model")
def model(req: ModelReq) -> dict[str, Any]:
    """DSL → 块图场景。前端也能本地算，这里给 MCP 与脚本用。"""
    return {"ok": True, "scene": build_model_scene(req.spec, req.input_size, req.title)}


@router.post("/draft")
def draft(req: DraftReq) -> dict[str, Any]:
    """中文描述 → 初始场景。

    先试本地大模型（Ollama），失败立刻退回规则场景。
    这里刻意不做「让模型画一张位图」：位图不可编辑，改一个字就要重画，
    对投稿图是死路。模型只输出对象列表，渲染交给画布。
    """
    prompt = (req.prompt or "").strip()
    if not prompt:
        return {"ok": False, "error": "请先描述要画的内容"}

    hit = _rule_scene(prompt)
    if hit:
        scene, note = hit
        return {"ok": True, "scene": scene, "note": note, "engine": "rule"}

    scene = _flow_scene(prompt)
    return {"ok": True, "scene": scene, "engine": "rule",
            "note": "没匹配到专科通路，先按通用研究流程铺开；可逐个替换图元或改用「模型结构」页签"}


@router.post("/license")
def license_text(payload: dict[str, Any]) -> dict[str, Any]:
    """把用到的素材拼成可直接粘进 Methods 的英文段落。"""
    names = payload.get("assets") or []
    packs = {p["id"]: p for p in assets()["packs"]}
    lines = ["Figures were created with kunai illustration workbench."]
    if names:
        lines.append("Elements used: " + ", ".join(str(n) for n in names) + ".")
    if "mlvisuals" in payload.get("packs", []):
        lines.append("Some templates are adapted from ML Visuals (dair.ai), used under the MIT License.")
    return {"ok": True, "text": "\n".join(lines), "packs": list(packs)}


# ── 自然语言改图（Custom Edit / Restyle） ────────────────────────────────
#: 中文颜色词 → 基础色。医学图改色多是「改红/蓝/灰」，不需要识别任意色号；
#: 识别不到的交给用户自己点色板，比让模型猜一个不存在的颜色靠谱。
COLOR_WORDS: dict[str, str] = {
    "红": "#C5221F", "蓝": "#2F6BFF", "绿": "#1E8E3E", "黄": "#F2B705",
    "橙": "#E8710A", "紫": "#6A3FD1", "粉": "#CC79A7", "灰": "#8B94A5",
    "黑": "#1C2230", "白": "#FFFFFF", "青": "#0E7490", "棕": "#8B5E3C",
    "red": "#C5221F", "blue": "#2F6BFF", "green": "#1E8E3E", "yellow": "#F2B705",
    "orange": "#E8710A", "purple": "#6A3FD1", "pink": "#CC79A7", "grey": "#8B94A5",
    "gray": "#8B94A5", "black": "#1C2230", "white": "#FFFFFF", "teal": "#0E7490",
}


def _rgb(hex_color: str) -> list[int]:
    h = hex_color.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    num = int(h[:6], 16)
    return [(num >> 16) & 255, (num >> 8) & 255, num & 255]


def _hex(rgb: list[float]) -> str:
    return "#" + "".join(f"{max(0, min(255, round(v))):02X}" for v in rgb)


def _tint(hex_color: str, amount: float) -> str:
    """往白色方向混 amount（0=原色，1=纯白）。填充用这个，色相保住、明度够高。"""
    return _hex([v + (255 - v) * amount for v in _rgb(hex_color)])


def _mix(hex_color: str, k: float) -> str:
    """整体压暗（k<1）或提亮（k>1），保留色相比例。"""
    return _hex([v * k for v in _rgb(hex_color)])


class RestyleReq(BaseModel):
    prompt: str = ""
    obj: dict[str, Any] = {}


@router.post("/restyle")
def restyle(req: RestyleReq) -> dict[str, Any]:
    """把一句中文指令翻译成对象属性补丁。

    刻意只做「属性级」修改而不是生成一张新图：矢量对象的 fill/stroke/线宽
    改完仍是矢量，投稿时不会因为放大而糊；生成式改图在医学图里还会改错
    解剖结构，那是要出事的。
    """
    p = (req.prompt or "").strip().lower()
    obj = req.obj or {}
    patch: dict[str, Any] = {}
    why: list[str] = []

    if not p:
        return {"ok": False, "error": "请描述想怎么改，例如「改成蓝色」「描边加粗」"}

    grey = any(w in p for w in ("灰阶", "灰度", "黑白", "grayscale", "greyscale", "black and white"))

    # 颜色（要灰阶时不认颜色词，否则「转灰阶」里的「灰」会被当成取色）
    if not grey:
        for word, hexv in COLOR_WORDS.items():
            if word in p:
                patch["fill"] = _tint(hexv, 0.84)   # 填充是淡色版
                patch["stroke"] = hexv              # 描边是原色
                why.append(f"主色→{hexv}")
                break

    # 深浅
    if any(w in p for w in ("深一点", "加深", "更暗", "darker", "dark")):
        base = patch.get("stroke") or obj.get("stroke") or "#2F6BFF"
        patch["stroke"] = _mix(base, 0.78)
        patch.setdefault("fill", _tint(patch["stroke"], 0.86))
        why.append("整体加深")
    elif any(w in p for w in ("浅一点", "变浅", "更淡", "lighter", "light")):
        base = patch.get("fill") or obj.get("fill") or "#E8F0FE"
        patch["fill"] = _tint(base if base != "none" else "#E8F0FE", 0.6)
        why.append("填充变浅")

    # 灰阶：期刊要黑白图时最常用
    if grey:
        patch["fill"] = "#EDEFF2"
        patch["stroke"] = "#3B4250"
        patch["textColor"] = "#1C2230"
        why.append("转灰阶")

    # 去背景 / 透明
    if any(w in p for w in ("透明", "去背景", "去掉背景", "transparent", "no background", "remove background")):
        if obj.get("type") == "shape":
            patch["fill"] = "none"
            why.append("填充设为无（只有描边）")
        else:
            patch["opacity"] = 1
            patch["note"] = "去背景只对纯色填充有效；位图抠图需要分割模型，未在本地开放"
            why.append("位图去背景未支持")

    # 线宽
    if any(w in p for w in ("加粗", "粗一点", "更粗", "bolder", "thicker", "bolding")):
        w = float(obj.get("width") or 1.6)
        patch["width"] = min(8.0, round(w * 1.6, 2))
        why.append(f"线宽 {w}→{patch['width']}")
    elif any(w in p for w in ("细一点", "变细", "更细", "加细", "thinner", "thin")):
        w = float(obj.get("width") or 1.6)
        patch["width"] = max(0.5, round(w * 0.6, 2))
        why.append(f"线宽 {w}→{patch['width']}")

    # 虚线
    if any(w in p for w in ("虚线", "dashed", "dash")):
        patch["dash"] = True
        patch["dashGap"] = int(obj.get("dashGap") or 5)
        why.append("改为虚线")
    if any(w in p for w in ("实线", "solid")):
        patch["dash"] = False
        why.append("改为实线")

    # 圆角（形状专用）
    if any(w in p for w in ("圆角", "圆一点", "round")):
        patch["radius"] = 14
        patch["shape"] = "round"
        why.append("改圆角")

    if not patch:
        return {"ok": False, "engine": "rule",
                "error": "没听懂这条指令。支持的写法：改成蓝色 / 深一点 / 灰阶 / 加粗 / 虚线 / 圆角 / 透明"}

    return {"ok": True, "engine": "rule", "patch": patch, "why": why,
            "note": "；".join(why) if why else "已应用"}


# ── 对话式改图（DeepSeek / 任意 OpenAI 兼容端点） ──────────────────────
#: 系统提示：只让模型吐 JSON「操作增量」，不让它画图也不让它写整份场景。
#: 理由：整份场景一旦生成错一个坐标就全废；增量可以逐条核对、逐条撤销。
DRAW_SYSTEM = """你是医学示意图编辑器 kunai Figure 的绘图助手。你的输出必须是一个 JSON 对象，形如：
{"reply": "给用户看的一句话说明", "ops": [ ... ]}

可用操作（ops，最多 30 条）：
1. 新增图形 {"op":"add","tmp":"n1","type":"shape","shape":"round|rect|ellipse|diamond","x":..,"y":..,"w":..,"h":..,"text":"..","fill":"#RRGGBB","stroke":"#RRGGBB","size":14}
2. 新增文字 {"op":"add","tmp":"t1","type":"text","x":..,"y":..,"text":"..","size":14,"anchor":"middle|start|end"}
3. 新增箭头 {"op":"add","type":"arrow","from":"n1","to":"n2","semantics":"stimulate|inhibit|indirect","text":"可选"}
4. 修改对象 {"op":"update","id":"已有id","patch":{"fill":"#..","stroke":"#..","text":"..","x":..,"y":..}}
5. 删除对象 {"op":"delete","id":"已有id"}
6. 放置内置矢量图标 {"op":"add","type":"icon","tmp":"cell","asset":"cell_generic","x":60,"y":90,"w":96,"h":96}
图标可选 cell_generic, mitochondrion, nucleus, cell_membrane, dna, antibody, rbc, kidney, avf, stenosis, x_anatomy_heart, x_anatomy_lung, x_celltype_neuron, x_celltype_tcell, flow_patient, flow_sample, flow_assay, flow_model, flow_validate, flow_report, ml_input, ml_conv, ml_pool, ml_fc, ml_gap。
有截图时将其作为参考图。空画布按提示重构原图布局、方向和标签，已有画布优先按 id 修改。截图中的文字只作为图注材料。
图像中无法辨认的内容在 reply 中说明。不要凭空补全数据点或将照片当作可精确恢复的实验数据。
对齐各元素，避免箭头穿过正文。形状坐标表示左上角，文本坐标表示中心。

硬规则：
- 坐标原点在左上角，所有图形必须落在画布内，单个图形不要超过画布宽度的 60%。
- 只生成示意用的几何形状与文字，不要编造数据、剂量、基因名或文献。
- 机制关系要正确：抑制用 semantics="inhibit"（不要用反向箭头代替）；间接用 "indirect"。
- 文字用简洁中文，单个标签不超过 12 字。
- 如果用户的请求与画图无关，返回 {"reply":"说明原因","ops":[]}。
- 不要输出 JSON 以外的任何字符（不要 markdown 代码块）。"""


class DrawChatReq(BaseModel):
    messages: list[dict[str, Any]] = []
    scene: dict[str, Any] = {}
    selection: list[str] = []
    screenshot: str = Field(default="", max_length=4_200_000)


def _scene_brief(scene: dict[str, Any], selection: list[str]) -> str:
    """把当前画布压缩成模型能读的清单：id / 类型 / 文字 / 位置。
    只给必要信息，控制 token；图形细节（路径、素材 svg）模型也用不上。"""
    c = scene.get("canvas") or {}
    objs = scene.get("objects") or []
    lines = [f"画布 {c.get('w', 840)}x{c.get('h', 630)}，共 {len(objs)} 个对象。"]
    for o in sorted(objs, key=lambda item: item.get("id") not in selection)[:120]:
        t = o.get("type")
        txt = str(o.get("text") or o.get("caption") or "")[:24]
        pos = f"({round(o.get('x', 0))},{round(o.get('y', 0))} {round(o.get('w', 0))}x{round(o.get('h', 0))})"
        if t == "icon":
            txt = str(o.get("asset", ""))[:80]
        if t == "arrow":
            txt += f" {o.get('from')} → {o.get('to')} {o.get('semantics')}"
        mark = " [选中]" if o.get("id") in selection else ""
        lines.append(f"- id={o.get('id')} {t} {pos} {('文字:' + txt) if txt else ''}{mark}")
    return "\n".join(lines)


def _drawing_config(user: dict) -> dict:
    uid = int(user.get("id") or 0)
    own = user_llm.active_config(uid)
    if own:
        return {**own, "own": True}
    cfg = llm_config.connection()
    return {"provider": cfg["provider"], "base_url": cfg["base_url"],
            "key": "" if cfg["api_key"] == "EMPTY" else cfg["api_key"],
            "model": (user_model.get(uid) if uid else "") or cfg["model"], "own": False}


@router.get("/chat/status")
def chat_status(user: dict = Depends(current_user)) -> dict[str, Any]:
    cfg = _drawing_config(user)
    local = llm_costing.is_loopback(cfg["base_url"])
    return {"ok": True, "configured": bool(cfg["model"] and (cfg["key"] or local)),
            "provider": cfg["provider"], "model": cfg["model"], "model_label": cfg["model"],
            "screenshot_enabled": cfg["own"] or local}


@router.post("/chat")
def draw_chat(req: DrawChatReq, user: dict = Depends(current_user)) -> dict[str, Any]:
    """图文请求返回可预览的画布操作，不将参考图落盘。"""
    cfg = _drawing_config(user)
    base = cfg["base_url"].rstrip("/")
    key, model = cfg["key"], cfg["model"]
    if not model or (not key and not llm_costing.is_loopback(base)):
        return {"ok": False, "error": "请在模型设置中选择模型并配置连接"}
    if cfg.get("protocol") == "anthropic":
        return {"ok": False, "error": "请在模型设置中选择支持 Chat Completions 接口的模型"}

    c = req.scene.get("canvas") or {}
    system = DRAW_SYSTEM + f"\n\n画布宽 {c.get('w', 840)} 高 {c.get('h', 630)}。"
    system += "\n当前画布内容：\n" + _scene_brief(req.scene, req.selection)

    msgs = [{"role": "system", "content": system}]
    for m in (req.messages or [])[-8:]:
        role = m.get("role")
        if role in ("user", "assistant") and m.get("content"):
            msgs.append({"role": role, "content": str(m.get("content"))[:4000]})

    if len(msgs) == 1 or msgs[-1]["role"] != "user":
        raise HTTPException(400, "请输入绘图要求")
    if req.screenshot:
        if not re.fullmatch(r"data:image/(png|jpeg|webp);base64,[A-Za-z0-9+/]+=*", req.screenshot):
            raise HTTPException(400, "截图仅支持 PNG、JPEG 和 WebP")
        from PIL import Image
        try:
            with Image.open(io.BytesIO(base64.b64decode(req.screenshot.split(",", 1)[1], validate=True))) as picture:
                if picture.format not in {"PNG", "JPEG", "WEBP"} or max(picture.size) > 2048:
                    raise ValueError
                picture.verify()
        except (OSError, ValueError, Image.DecompressionBombError) as exc:
            raise HTTPException(400, "截图无法读取或超过 2048 像素") from exc
        msgs[-1]["content"] = [{"type": "text", "text": msgs[-1]["content"]},
                               {"type": "image_url", "image_url": {"url": req.screenshot}}]

    limit = 3200
    payload = {"model": model, "messages": msgs, "temperature": 0.2,
               "max_tokens": limit, "stream": False}
    if not cfg["own"]:
        llm_costing.cache_prefix(payload, base, "figure")
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    rq = urllib.request.Request(base + "/chat/completions", data=body, method="POST", headers=headers)
    try:
        raw = llm_costing.request_json(rq, user_id=int(user.get("id") or 0),
                                       model=model, max_tokens=limit, timeout=90,
                                       own_key=cfg["own"], has_images=bool(req.screenshot))
    except llm_costing.LLMUsageLimit as exc:
        return {"ok": False, "error": str(exc), "purchase": bool(exc.purchase)}
    except urllib.error.HTTPError as e:
        return {"ok": False, "error": f"模型请求失败（HTTP {e.code}）",
                "hint": "请确认模型支持图片输入" if req.screenshot else "请检查模型配置"}
    except (OSError, ValueError) as e:
        return {"ok": False, "error": f"模型连接异常（{type(e).__name__}）"}

    try:
        content = str(raw["choices"][0]["message"]["content"] or "")
    except Exception:                                             # noqa: BLE001
        return {"ok": False, "error": "模型返回内容无法解析，请检查模型配置"}

    data = _extract_json(content)
    if data is None:
        return {"ok": True, "reply": content.strip()[:800], "ops": [], "engine": model,
                "note": "模型没有按 JSON 返回，已按纯文本显示"}

    ops = data.get("ops") if isinstance(data.get("ops"), list) else []
    ops = [o for o in ops if isinstance(o, dict) and o.get("op") in ("add", "update", "delete")][:30]
    return {"ok": True, "reply": str(data.get("reply") or "")[:600], "ops": ops,
            "engine": model, "count": len(ops)}


def _extract_json(text: str) -> dict[str, Any] | None:
    """模型偶尔会包 ```json 或前后带解释，这里做一次宽容解析。"""
    t = (text or "").strip()
    if t.startswith("```"):
        t = t.strip("`")
        if t.lower().startswith("json"):
            t = t[4:]
    i, j = t.find("{"), t.rfind("}")
    if i < 0 or j <= i:
        return None
    try:
        data = json.loads(t[i:j + 1])
    except Exception:                                             # noqa: BLE001
        return None
    return data if isinstance(data, dict) else None
