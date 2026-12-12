"""SVG 示意图生成 —— 纯逻辑，不依赖 Streamlit。

从 frontend/streamlit_app.py 抽出（见 docs/REFACTOR_STREAMLIT_APP.md 第2期）。
这些函数只吐 SVG 字符串，既不碰页面也不碰 session state，
因此可以脱离 Streamlit 独立运行与单元测试。

关于 esc()：这里自带一份，而不是从 frontend.utils 导入。
科研/可视化层不得反向依赖前端层（依赖方向见 docs/PRODUCT_MODULE_OWNERSHIP.md），
为此复制一个两行的转义函数是划算的。
"""

# 主环境 radiomics_lab 是 Python 3.7：`dict | None` 这类注解必须延迟求值，
# 否则 import 本模块即抛 TypeError（streamlit_app 在模块级导入，等于启动即崩）。
from __future__ import annotations

import html
import math

# 特征家族的唯一事实来源。visualization 与 pipeline 同属科研内核层，
# 这个方向的导入是允许的（被禁止的是：产品层导入科研层、科研层导入 Streamlit）。
from medradiomics.pipeline.core.feature_registry import public_feature_families


def esc(value: object) -> str:
    return html.escape(str(value), quote=True)


FEATURE_TYPE_LABELS = {
    str(item["key"]): str(item["labelZh"])
    for item in public_feature_families()
    if str(item["key"]) in {
        "firstorder", "shape", "glcm", "glrlm", "glszm", "gldm", "ngtdm", "other"
    }
}

DEFAULT_FEATURE_TYPE_COUNTS = {
    "firstorder": 18,
    "shape": 14,
    "glcm": 24,
    "glrlm": 16,
    "glszm": 16,
    "gldm": 14,
    "ngtdm": 5,
}

def donut_segment_path(cx: float, cy: float, radius: float, start_angle: float, end_angle: float) -> str:
    start = math.radians(start_angle)
    end = math.radians(end_angle)
    x1 = cx + radius * math.cos(start)
    y1 = cy + radius * math.sin(start)
    x2 = cx + radius * math.cos(end)
    y2 = cy + radius * math.sin(end)
    large_arc = 1 if end_angle - start_angle > 180 else 0
    return f"M {x1:.2f} {y1:.2f} A {radius:.2f} {radius:.2f} 0 {large_arc} 1 {x2:.2f} {y2:.2f}"

def apply_svg_theme(svg: str, theme: dict) -> str:
    colors = theme["colors"]
    replacements = {
        "#4f7486": colors[0],
        "#7fa6ad": colors[1],
        "#91aa84": colors[2],
        "#c3a453": colors[3],
        "#b86f78": colors[4],
        "#d8d0bf": colors[1],
        "#b9a589": colors[3],
        "#fbfaf5": theme["paper"],
        "#fffdf8": theme["panel"],
        "#fdf8ec": theme["paper"],
        "#fffdf6": theme["panel"],
        "#f2efe7": theme["paper"],
        "#f0ede5": theme["grid"],
        "#efe8dc": theme["grid"],
        "#f6f1e7": theme["paper"],
        "#f5efe5": theme["paper"],
        "#e0dacb": theme["grid"],
        "#e3d9c4": theme["grid"],
        "#70766e": theme["text"],
        "#737971": theme["text"],
        "#343832": theme["ink"],
        "#2e3431": theme["ink"],
    }
    themed = svg
    for source, target in replacements.items():
        themed = themed.replace(source, target)
    return themed

def svg_lasso_path() -> str:
    return """
<svg viewBox="0 0 320 160" role="img" aria-label="LASSO coefficient path preview">
  <rect width="320" height="160" rx="10" fill="#fbfaf5"/>
  <g stroke="#e0dacb" stroke-width="1">
    <path d="M36 20V132M92 20V132M148 20V132M204 20V132M260 20V132"/>
    <path d="M28 38H292M28 68H292M28 98H292M28 128H292"/>
  </g>
  <g fill="none" stroke-width="3" stroke-linecap="round">
    <path d="M32 126 C70 96, 100 78, 138 72 S218 58, 288 42" stroke="#4f7486"/>
    <path d="M32 36 C74 58, 104 70, 142 76 S214 92, 288 120" stroke="#b86f78"/>
    <path d="M32 92 C82 88, 128 84, 170 78 S238 68, 288 62" stroke="#91aa84"/>
    <path d="M32 118 C86 110, 116 102, 154 90 S224 76, 288 72" stroke="#c3a453"/>
  </g>
  <line x1="214" y1="20" x2="214" y2="132" stroke="#343832" stroke-width="1.5" stroke-dasharray="4 4"/>
  <text x="30" y="150" fill="#70766e" font-size="12">log(lambda)</text>
  <text x="210" y="18" fill="#343832" font-size="11">lambda.1se</text>
</svg>
"""

def svg_lasso_cv() -> str:
    return """
<svg viewBox="0 0 320 160" role="img" aria-label="LASSO cross validation preview">
  <rect width="320" height="160" rx="10" fill="#fbfaf5"/>
  <g stroke="#e0dacb" stroke-width="1">
    <path d="M36 24V132M92 24V132M148 24V132M204 24V132M260 24V132"/>
    <path d="M28 38H292M28 68H292M28 98H292M28 128H292"/>
  </g>
  <g stroke="#b9a589" stroke-width="1.4">
    <line x1="48" y1="66" x2="48" y2="96"/><line x1="80" y1="52" x2="80" y2="80"/>
    <line x1="112" y1="44" x2="112" y2="74"/><line x1="144" y1="42" x2="144" y2="70"/>
    <line x1="176" y1="50" x2="176" y2="82"/><line x1="208" y1="62" x2="208" y2="96"/>
    <line x1="240" y1="78" x2="240" y2="112"/>
  </g>
  <path d="M48 82 C80 66, 110 57, 144 56 S206 74, 240 95" fill="none" stroke="#4f7486" stroke-width="4" stroke-linecap="round"/>
  <g fill="#b86f78">
    <circle cx="48" cy="82" r="4"/><circle cx="80" cy="66" r="4"/><circle cx="112" cy="58" r="4"/>
    <circle cx="144" cy="56" r="4"/><circle cx="176" cy="66" r="4"/><circle cx="208" cy="80" r="4"/><circle cx="240" cy="95" r="4"/>
  </g>
  <line x1="144" y1="24" x2="144" y2="132" stroke="#343832" stroke-width="1.5" stroke-dasharray="4 4"/>
  <text x="30" y="150" fill="#70766e" font-size="12">CV error</text>
</svg>
"""

def svg_feature_type_distribution(counts: dict | None = None) -> str:
    counts = counts or DEFAULT_FEATURE_TYPE_COUNTS
    ordered = [(key, int(counts.get(key, 0) or 0)) for key in FEATURE_TYPE_LABELS if int(counts.get(key, 0) or 0) > 0]
    if not ordered:
        ordered = list(DEFAULT_FEATURE_TYPE_COUNTS.items())
    total = max(1, sum(value for _, value in ordered))
    colors = ["#4f7486", "#7fa6ad", "#91aa84", "#c3a453", "#b86f78", "#d8d0bf", "#b9a589", "#343832"]

    angle = -90.0
    segments = []
    chips = []
    stack_segments = []
    stack_x = 158.0
    stack_width = 120.0
    for index, (name, value) in enumerate(ordered):
        sweep = 360.0 * value / total
        end_angle = angle + sweep
        color = colors[index % len(colors)]
        segments.append(
            f'<path d="{donut_segment_path(74, 74, 36, angle, end_angle)}" fill="none" stroke="{color}" stroke-width="13" stroke-linecap="round"/>'
        )
        label = FEATURE_TYPE_LABELS.get(name, name)
        chip_x = 154 + (index % 2) * 65
        chip_y = 34 + (index // 2) * 20
        chips.append(
            f"""
<g transform="translate({chip_x} {chip_y})">
  <rect x="0" y="0" width="59" height="15.5" rx="5" fill="#fffdf8" stroke="#e0dacb" opacity="0.94"/>
  <circle cx="7.2" cy="7.8" r="3" fill="{color}"/>
  <text x="13.4" y="10.2" fill="#343832" font-size="7.1" font-weight="760">{esc(label)}</text>
  <text x="53.2" y="10.2" fill="#70766e" font-size="6.7" font-weight="760" text-anchor="end">{value}</text>
</g>
            """
        )
        segment_width = stack_width * value / total
        stack_segments.append(
            f'<rect x="{stack_x:.2f}" y="132" width="{max(1.6, segment_width):.2f}" height="8" rx="4" fill="{color}" opacity="0.92"/>'
        )
        stack_x += segment_width
        angle = end_angle

    return f"""
<svg viewBox="0 0 320 160" role="img" aria-label="Radiomics feature type distribution">
  <rect width="320" height="160" rx="10" fill="#fbfaf5"/>
  <path d="M139 25V140" stroke="#e0dacb" stroke-width="1" opacity="0.52"/>
  <text x="30" y="24" fill="#343832" font-size="10" font-weight="820">特征类型</text>
  <text x="154" y="24" fill="#343832" font-size="10" font-weight="820">维度构成</text>
  <text x="278" y="24" fill="#70766e" font-size="7.5" text-anchor="end">类型 / 数量</text>
  <g>{"".join(segments)}</g>
  <circle cx="74" cy="74" r="24" fill="#fffdf8" stroke="#e0dacb"/>
  <text x="74" y="70" fill="#343832" font-size="18" font-weight="840" text-anchor="middle">{total}</text>
  <text x="74" y="87" fill="#70766e" font-size="8.5" text-anchor="middle">特征</text>
  <text x="74" y="127" fill="#70766e" font-size="8.4" text-anchor="middle">类型</text>
  <g>{"".join(chips)}</g>
  <rect x="158" y="132" width="120" height="8" rx="4" fill="#e0dacb" opacity="0.64"/>
  <g>{"".join(stack_segments)}</g>
  <text x="158" y="151" fill="#70766e" font-size="7.8">占比条</text>
</svg>
"""

def svg_feature_matrix(feature_profile: dict | None = None) -> str:
    cells = []
    palette = ["#4f7486", "#7fa6ad", "#91aa84", "#c3a453", "#b86f78", "#d8d0bf"]
    counts = (feature_profile or {}).get("typeCounts", DEFAULT_FEATURE_TYPE_COUNTS)
    total = max(1, sum(int(value) for value in counts.values()))
    for row in range(6):
        for col in range(12):
            index = row * 12 + col
            color = palette[index % len(palette)]
            opacity = 0.26 + ((index * 7 + total) % 6) * 0.10
            cells.append(f'<rect x="{28 + col * 21}" y="{28 + row * 17}" width="16" height="12" rx="3" fill="{color}" opacity="{opacity:.2f}"/>')
    feature_text = str((feature_profile or {}).get("features") or total)
    return f"""
<svg viewBox="0 0 320 160" role="img" aria-label="Radiomics feature matrix preview">
  <rect width="320" height="160" rx="10" fill="#fbfaf5"/>
  <g stroke="#e0dacb" stroke-width="1">
    <path d="M28 22H284M28 132H284M28 22V132M284 22V132"/>
  </g>
  {"".join(cells)}
  <path d="M28 136H284" stroke="#4f7486" stroke-width="4" stroke-linecap="round"/>
  <text x="284" y="18" fill="#343832" font-size="11" font-weight="700" text-anchor="end">{esc(feature_text)} dims</text>
  <text x="30" y="152" fill="#70766e" font-size="12">Patients x Features</text>
</svg>
"""

def svg_deep_backbone(model: dict) -> str:
    family = str(model.get("family", "cnn"))
    colors = {
        "cnn": ["#4f7486", "#7fa6ad", "#91aa84"],
        "transformer": ["#b86f78", "#c3a453", "#7fa6ad"],
        "medical3d": ["#91aa84", "#4f7486", "#c3a453"],
    }.get(family, ["#4f7486", "#7fa6ad", "#91aa84"])
    blocks = []
    labels = ["Input", "Stem", "Blocks", "Pool", "Embed"]
    widths = [42, 42, 62, 42, 46]
    x = 28
    for index, (label, width) in enumerate(zip(labels, widths)):
        color = colors[index % len(colors)]
        blocks.append(
            f"""
<g>
  <rect x="{x}" y="{48 + (index % 2) * 6}" width="{width}" height="44" rx="8" fill="{color}" opacity="{0.72 + index * 0.04:.2f}"/>
  <text x="{x + width / 2:.1f}" y="{75 + (index % 2) * 6}" fill="#fffdf8" font-size="10" font-weight="800" text-anchor="middle">{label}</text>
</g>
            """
        )
        if index < len(labels) - 1:
            blocks.append(f'<path d="M{x + width + 4} {72 + (index % 2) * 6} H{x + width + 18}" stroke="#343832" stroke-width="2" stroke-linecap="round"/>')
        x += width + 22
    return f"""
<svg viewBox="0 0 320 160" role="img" aria-label="Deep learning backbone preview">
  <rect width="320" height="160" rx="10" fill="#fbfaf5"/>
  <text x="28" y="24" fill="#343832" font-size="13" font-weight="800">{esc(model.get("label", "Backbone"))}</text>
  <text x="292" y="24" fill="#70766e" font-size="10" text-anchor="end">{esc(model.get("code", "DL"))}</text>
  <g>{"".join(blocks)}</g>
  <text x="28" y="142" fill="#70766e" font-size="11">{esc(model.get("input", "image"))} · {esc(model.get("embedding", "feature"))}</text>
</svg>
"""

def svg_deep_embedding(model: dict) -> str:
    family = str(model.get("family", "cnn"))
    palette = ["#4f7486", "#7fa6ad", "#91aa84", "#c3a453", "#b86f78", "#d8d0bf"]
    if family == "transformer":
        palette = ["#b86f78", "#c3a453", "#7fa6ad", "#91aa84", "#4f7486", "#d8d0bf"]
    elif family == "medical3d":
        palette = ["#91aa84", "#4f7486", "#7fa6ad", "#c3a453", "#b86f78", "#d8d0bf"]
    nodes = []
    for row in range(4):
        for col in range(12):
            color = palette[(row + col * 2) % len(palette)]
            opacity = 0.36 + ((row * 5 + col) % 5) * 0.1
            nodes.append(f'<circle cx="{36 + col * 20}" cy="{44 + row * 20}" r="5" fill="{color}" opacity="{opacity:.2f}"/>')
    lines = []
    for col in range(11):
        lines.append(f'<path d="M{36 + col * 20} 104 C{45 + col * 20} 122, {48 + col * 20} 122, {56 + col * 20} 104" fill="none" stroke="#e0dacb" stroke-width="1"/>')
    return f"""
<svg viewBox="0 0 320 160" role="img" aria-label="Deep feature embedding preview">
  <rect width="320" height="160" rx="10" fill="#fbfaf5"/>
  <g>{''.join(lines)}</g>
  <g>{''.join(nodes)}</g>
  <rect x="36" y="118" width="232" height="10" rx="5" fill="#e0dacb" opacity=".75"/>
  <rect x="36" y="118" width="156" height="10" rx="5" fill="#4f7486" opacity=".92"/>
  <text x="36" y="148" fill="#70766e" font-size="11">Deep embedding · {esc(model.get("embedding", "feature vector"))}</text>
</svg>
"""

def svg_habitat_partition() -> str:
    return """
<svg viewBox="0 0 320 160" role="img" aria-label="Habitat partition preview">
  <rect width="320" height="160" rx="10" fill="#fbfaf5"/>
  <text x="28" y="25" fill="#343832" font-size="11" font-weight="820">生境分区</text>
  <text x="288" y="25" fill="#70766e" font-size="9" text-anchor="end">Habitat Map</text>
  <rect x="32" y="42" width="116" height="88" rx="14" fill="#27343b" opacity="0.92"/>
  <path d="M64 56 C102 40, 132 65, 121 96 C111 124, 68 124, 54 96 C43 75, 48 64, 64 56Z" fill="#d8d0bf"/>
  <path d="M73 65 C95 55, 113 71, 106 91 C100 108, 76 110, 66 93 C58 80, 62 69, 73 65Z" fill="#7fa6ad"/>
  <path d="M84 74 C97 68, 105 77, 101 89 C97 100, 84 101, 77 91 C71 82, 76 77, 84 74Z" fill="#c3a453"/>
  <path d="M94 83 C101 82, 107 88, 102 96 C96 103, 86 99, 86 91 C86 86, 89 84, 94 83Z" fill="#b86f78"/>
  <g transform="translate(178 48)">
    <rect x="0" y="0" width="104" height="16" rx="8" fill="#fffdf8" stroke="#e0dacb"/>
    <circle cx="10" cy="8" r="4" fill="#7fa6ad"/><text x="20" y="11" fill="#343832" font-size="9" font-weight="760">Habitat 1</text>
    <rect x="0" y="26" width="104" height="16" rx="8" fill="#fffdf8" stroke="#e0dacb"/>
    <circle cx="10" cy="34" r="4" fill="#c3a453"/><text x="20" y="37" fill="#343832" font-size="9" font-weight="760">Habitat 2</text>
    <rect x="0" y="52" width="104" height="16" rx="8" fill="#fffdf8" stroke="#e0dacb"/>
    <circle cx="10" cy="60" r="4" fill="#b86f78"/><text x="20" y="63" fill="#343832" font-size="9" font-weight="760">Habitat 3</text>
  </g>
  <text x="32" y="148" fill="#70766e" font-size="10">Image / Mask -> Habitat regions</text>
</svg>
"""

def svg_habitat_feature_matrix() -> str:
    rows = []
    colors = ["#7fa6ad", "#c3a453", "#b86f78", "#91aa84"]
    for row in range(4):
        y = 42 + row * 23
        rows.append(f'<text x="30" y="{y + 10}" fill="#343832" font-size="8" font-weight="760">H{row + 1}</text>')
        for col in range(10):
            opacity = 0.32 + ((row * 4 + col) % 5) * 0.12
            rows.append(
                f'<rect x="{58 + col * 22}" y="{y}" width="16" height="14" rx="4" fill="{colors[(row + col) % len(colors)]}" opacity="{opacity:.2f}"/>'
            )
    return f"""
<svg viewBox="0 0 320 160" role="img" aria-label="Habitat feature matrix preview">
  <rect width="320" height="160" rx="10" fill="#fbfaf5"/>
  <text x="28" y="24" fill="#343832" font-size="11" font-weight="820">区域特征矩阵</text>
  <text x="288" y="24" fill="#70766e" font-size="9" text-anchor="end">Region Features</text>
  <g>{"".join(rows)}</g>
  <path d="M58 136H278" stroke="#e0dacb" stroke-width="5" stroke-linecap="round"/>
  <path d="M58 136H214" stroke="#4f7486" stroke-width="5" stroke-linecap="round"/>
  <text x="30" y="148" fill="#70766e" font-size="10">volume / intensity / entropy / boundary</text>
</svg>
"""

def svg_cox_forest() -> str:
    rows = [(42, 92, 132, "#4f7486"), (66, 120, 178, "#91aa84"), (90, 72, 156, "#b86f78"), (114, 104, 212, "#c3a453")]
    marks = []
    labels = []
    for index, (y, x1, x2, color) in enumerate(rows, start=1):
        cx = int((x1 + x2) / 2)
        marks.append(f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="{color}" stroke-width="4" stroke-linecap="round"/><circle cx="{cx}" cy="{y}" r="6" fill="{color}"/>')
        labels.append(f'<text x="28" y="{y + 4}" fill="#70766e" font-size="11">F{index}</text>')
    return f"""
<svg viewBox="0 0 320 160" role="img" aria-label="Cox forest plot preview">
  <rect width="320" height="160" rx="10" fill="#fbfaf5"/>
  <line x1="156" y1="24" x2="156" y2="128" stroke="#343832" stroke-width="1.4" stroke-dasharray="4 4"/>
  {"".join(labels)}
  <g>{"".join(marks)}</g>
  <text x="128" y="148" fill="#70766e" font-size="12">Hazard Ratio</text>
</svg>
"""

def svg_model_curve() -> str:
    return """
<svg viewBox="0 0 320 160" role="img" aria-label="Model curve preview">
  <rect width="320" height="160" rx="10" fill="#fbfaf5"/>
  <g stroke="#e0dacb" stroke-width="1">
    <path d="M36 24V128M88 24V128M140 24V128M192 24V128M244 24V128"/>
    <path d="M32 42H288M32 74H288M32 106H288"/>
  </g>
  <path d="M36 122 C78 112, 108 92, 138 74 S208 42, 282 36" fill="none" stroke="#4f7486" stroke-width="4" stroke-linecap="round"/>
  <path d="M36 126 C82 122, 132 102, 178 76 S240 52, 282 48" fill="none" stroke="#b86f78" stroke-width="3" stroke-dasharray="6 6" stroke-linecap="round"/>
  <text x="36" y="150" fill="#70766e" font-size="12">Calibration / Prediction</text>
</svg>
"""

def svg_km_curve() -> str:
    return """
<svg viewBox="0 0 320 160" role="img" aria-label="Kaplan Meier curve preview">
  <rect width="320" height="160" rx="10" fill="#fbfaf5"/>
  <g stroke="#e0dacb" stroke-width="1">
    <path d="M38 24V128M38 128H292"/>
    <path d="M38 52H292M38 82H292M38 112H292"/>
  </g>
  <path d="M42 38 H86 V52 H128 V68 H176 V86 H220 V104 H278 V118" fill="none" stroke="#4f7486" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M42 40 H72 V64 H104 V88 H146 V106 H184 V122 H248 V132" fill="none" stroke="#b86f78" stroke-width="4" stroke-linecap="round" stroke-linejoin="round"/>
  <text x="52" y="150" fill="#4f7486" font-size="12">Low risk</text>
  <text x="130" y="150" fill="#b86f78" font-size="12">High risk</text>
</svg>
"""

def svg_risk_distribution() -> str:
    bars = []
    colors = ["#91aa84", "#91aa84", "#7fa6ad", "#c3a453", "#b86f78", "#b86f78"]
    heights = [34, 48, 58, 72, 90, 108]
    for index, height in enumerate(heights):
        bars.append(f'<rect x="{44 + index * 36}" y="{126 - height}" width="20" height="{height}" rx="5" fill="{colors[index]}" opacity="0.82"/>')
    return f"""
<svg viewBox="0 0 320 160" role="img" aria-label="Risk distribution preview">
  <rect width="320" height="160" rx="10" fill="#fbfaf5"/>
  <line x1="32" y1="128" x2="286" y2="128" stroke="#e0dacb" stroke-width="1.5"/>
  {"".join(bars)}
  <path d="M42 98 C84 86, 128 84, 170 78 S238 66, 278 54" fill="none" stroke="#4f7486" stroke-width="3"/>
  <text x="42" y="150" fill="#70766e" font-size="12">Risk score distribution</text>
</svg>
"""

def svg_roc_dca() -> str:
    return """
<svg viewBox="0 0 320 160" role="img" aria-label="ROC DCA preview">
  <rect width="320" height="160" rx="10" fill="#fbfaf5"/>
  <path d="M40 128V28H286" fill="none" stroke="#e0dacb" stroke-width="2"/>
  <path d="M40 128 C70 88, 110 60, 156 44 S232 30, 286 26" fill="none" stroke="#4f7486" stroke-width="4" stroke-linecap="round"/>
  <path d="M40 128 L286 28" stroke="#b86f78" stroke-width="2" stroke-dasharray="6 6"/>
  <text x="48" y="150" fill="#70766e" font-size="12">AUC / ROC / DCA</text>
</svg>
"""

def svg_report_preview() -> str:
    return """
<svg viewBox="0 0 320 160" role="img" aria-label="Report preview">
  <rect width="320" height="160" rx="10" fill="#fbfaf5"/>
  <rect x="56" y="22" width="90" height="116" rx="8" fill="#fffdf8" stroke="#e0dacb"/>
  <rect x="174" y="22" width="90" height="116" rx="8" fill="#fffdf8" stroke="#e0dacb"/>
  <rect x="70" y="42" width="52" height="6" rx="3" fill="#4f7486" opacity=".7"/>
  <rect x="70" y="58" width="62" height="6" rx="3" fill="#91aa84" opacity=".7"/>
  <rect x="70" y="74" width="44" height="6" rx="3" fill="#c3a453" opacity=".7"/>
  <path d="M188 112 C206 88, 224 74, 250 56" fill="none" stroke="#b86f78" stroke-width="4" stroke-linecap="round"/>
  <text x="76" y="152" fill="#70766e" font-size="12">Report package</text>
</svg>
"""
