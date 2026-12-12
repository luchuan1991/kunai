from __future__ import annotations

from copy import deepcopy
from datetime import datetime
from typing import Dict, List, Optional


DEFAULT_PROFILE = {
    "fontFamily": "Arial",
    "fallbackFonts": ["Microsoft YaHei", "DejaVu Sans"],
    "baseFontSize": 9.0,
    "titleSize": 11.0,
    "labelSize": 9.0,
    "legendSize": 8.0,
    "lineWidth": 1.9,
    "markerSize": 5.5,
    "gridAxis": "y",
    "gridColor": "#D9DEDB",
    "gridAlpha": 0.58,
    "background": "#FFFFFF",
    "axesBackground": "#FFFFFF",
    "ink": "#202728",
    "muted": "#6D7574",
    "spineColor": "#9EA6A3",
    "dpi": 300,
    "exportFormats": ["png", "svg", "pdf"],
    "heatmapCmap": "RdBu_r",
    "compositionChart": "donut_bar",
    "singleColumnMm": 89,
    "doubleColumnMm": 183,
    "maxHeightMm": 170,
    "riskTable": False,
    "legendFrame": False,
    "journalAligned": True,
}


def _profile(**overrides):
    profile = deepcopy(DEFAULT_PROFILE)
    profile.update(overrides)
    return profile


FIGURE_STYLE_OPTIONS = [
    {
        "id": "radiology_series",
        "label": "Radiology 系列",
        "code": "RAD",
        "caption": "影像诊断 · ROC / KM / 热图",
        "tone": "Imaging Diagnostics",
        "guidance": "RSNA 投稿规范取向：影像与统计图分层表达，强调色盲可辨和高分辨率输出。",
        "profile": _profile(
            fontFamily="Arial",
            baseFontSize=9.0,
            titleSize=11.0,
            lineWidth=2.0,
            gridAxis="both",
            heatmapCmap="RdBu_r",
        ),
    },
    {
        "id": "nature_series",
        "label": "Nature 系列",
        "code": "NTR",
        "caption": "极简版式 · 多面板 / 机制图",
        "tone": "Nature Portfolio",
        "guidance": "Nature Portfolio 版式取向：紧凑留白、5-7 pt 成稿字号、无障碍高区分配色。",
        "profile": _profile(
            fontFamily="Arial",
            baseFontSize=7.0,
            titleSize=8.5,
            labelSize=7.0,
            legendSize=6.5,
            lineWidth=1.5,
            markerSize=4.5,
            gridAxis="none",
            singleColumnMm=89,
            doubleColumnMm=183,
            maxHeightMm=170,
        ),
    },
    {
        "id": "npj_series",
        "label": "npj 系列",
        "code": "NPJ",
        "caption": "数字医学 · AI / 模型比较",
        "tone": "Digital Medicine",
        "guidance": "Nature Portfolio 数字医学取向：模型比较清晰、色盲安全、适合多面板 AI 结果。",
        "profile": _profile(
            fontFamily="Arial",
            baseFontSize=7.5,
            titleSize=9.0,
            labelSize=7.5,
            legendSize=6.8,
            lineWidth=1.7,
            gridAxis="y",
            heatmapCmap="viridis",
        ),
    },
    {
        "id": "lancet_series",
        "label": "The Lancet 系列",
        "code": "LCT",
        "caption": "临床结局 · KM / 森林图",
        "tone": "Clinical Evidence",
        "guidance": "临床证据表达取向：结局优先、风险人数表、效应量与置信区间突出。",
        "profile": _profile(
            fontFamily="Arial",
            baseFontSize=9.0,
            titleSize=10.5,
            lineWidth=2.1,
            gridAxis="y",
            riskTable=True,
        ),
    },
    {
        "id": "clinical_report",
        "label": "临床报告",
        "code": "RPT",
        "caption": "大字清晰 · 汇报 / 屏幕",
        "tone": "Clinical Report",
        "guidance": "面向院内汇报和报告阅读：字号更大、标签直观、屏幕与打印兼顾。",
        "profile": _profile(
            fontFamily="Microsoft YaHei",
            fallbackFonts=["Arial", "DejaVu Sans"],
            baseFontSize=10.5,
            titleSize=13.0,
            labelSize=10.5,
            legendSize=9.5,
            lineWidth=2.4,
            markerSize=6.5,
            gridAxis="both",
            dpi=240,
            exportFormats=["png", "pdf"],
            riskTable=True,
            journalAligned=False,
        ),
    },
    {
        "id": "jama_series",
        "label": "JAMA 系列",
        "code": "JMA",
        "caption": "医学统计 · 校准 / DCA",
        "tone": "Medical Statistics",
        "guidance": "JAMA 技术规范取向：Arial 10 pt、完整坐标与单位、避免饼图和 3D 图，KM 附风险人数。",
        "profile": _profile(
            fontFamily="Arial",
            baseFontSize=10.0,
            titleSize=11.0,
            labelSize=10.0,
            legendSize=9.0,
            lineWidth=1.8,
            markerSize=5.0,
            gridAxis="none",
            compositionChart="bar",
            riskTable=True,
        ),
    },
]


STYLE_PALETTE_OPTIONS = {
    "radiology_series": [
        {"id": "rad_morandi_vivid", "label": "饱和莫兰迪", "code": "RVM", "colors": ["#285A6B", "#4F8C9D", "#89A889", "#D0A34D", "#B85D6B"]},
        {"id": "rad_morandi_stable", "label": "稳重莫兰迪", "code": "RSM", "colors": ["#304B57", "#60777D", "#87968A", "#B1A06E", "#87676B"]},
        {"id": "rad_diagnostic", "label": "诊断蓝橙", "code": "DIA", "colors": ["#1F5A7A", "#4A90A4", "#E69F00", "#7C8B73", "#B04A5A"]},
        {"id": "rad_mri_coolwarm", "label": "MRI 冷暖", "code": "MRI", "colors": ["#283747", "#3F72A2", "#79BCD0", "#DEA04B", "#A94260"]},
        {"id": "rad_gray_mask", "label": "灰阶标注", "code": "CT", "colors": ["#17191B", "#4D5960", "#AEB9BD", "#E9EEEC", "#C13B4D"]},
        {"id": "rad_reader_roc", "label": "读片 ROC", "code": "ROC", "colors": ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#3F4448"]},
    ],
    "nature_series": [
        {"id": "ntr_morandi_vivid", "label": "饱和莫兰迪", "code": "NVM", "colors": ["#26363B", "#3F7785", "#B34E55", "#C8A34D", "#819972"]},
        {"id": "ntr_morandi_stable", "label": "稳重莫兰迪", "code": "NSM", "colors": ["#25292A", "#586260", "#858C84", "#AEA173", "#906B70"]},
        {"id": "ntr_accessible", "label": "无障碍多面板", "code": "ACC", "colors": ["#0072B2", "#E69F00", "#009E73", "#CC79A7", "#4D4D4D"]},
        {"id": "ntr_earth", "label": "机制土蓝", "code": "ERT", "colors": ["#2B506E", "#6C91A3", "#C57A44", "#A9A45B", "#6E6575"]},
        {"id": "ntr_cool", "label": "冷色组图", "code": "CLD", "colors": ["#264653", "#2A9D8F", "#457B9D", "#8D7AAE", "#D18B6B"]},
        {"id": "ntr_clean_axis", "label": "极简黑彩", "code": "AXS", "colors": ["#111111", "#5B5B5B", "#0072B2", "#D55E00", "#BDBDBD"]},
    ],
    "npj_series": [
        {"id": "npj_morandi_vivid", "label": "饱和莫兰迪", "code": "PVM", "colors": ["#294A72", "#2F819A", "#4E9B91", "#9BAF63", "#C86679"]},
        {"id": "npj_morandi_stable", "label": "稳重莫兰迪", "code": "PSM", "colors": ["#2E4058", "#587186", "#769087", "#A1A778", "#916D77"]},
        {"id": "npj_digital_cyan", "label": "数字青蓝", "code": "DCY", "colors": ["#123B59", "#168AAD", "#2A9D8F", "#88A95B", "#E9A23B"]},
        {"id": "npj_ai_compare", "label": "AI 模型比较", "code": "AIC", "colors": ["#3B4CC0", "#269DB4", "#60A862", "#D39B33", "#B6537B"]},
        {"id": "npj_attention", "label": "注意力热区", "code": "ATT", "colors": ["#26254F", "#6650A8", "#2F91B1", "#C9A43E", "#C65055"]},
        {"id": "npj_model_fusion", "label": "多模态融合", "code": "FUS", "colors": ["#264653", "#2A9D8F", "#457B9D", "#E9C46A", "#C46C62"]},
    ],
    "lancet_series": [
        {"id": "lct_morandi_vivid", "label": "饱和莫兰迪", "code": "LVM", "colors": ["#7B3040", "#B0525C", "#D09A58", "#7E9477", "#365D69"]},
        {"id": "lct_morandi_stable", "label": "稳重莫兰迪", "code": "LSM", "colors": ["#5B3038", "#875A5C", "#A68066", "#858B76", "#43585C"]},
        {"id": "lct_km", "label": "结局红蓝", "code": "KM", "colors": ["#A62E3D", "#356F9A", "#2B2F33", "#A1A7A6", "#D49A42"]},
        {"id": "lct_trial", "label": "临床试验", "code": "TRI", "colors": ["#8C2434", "#D47736", "#3479A3", "#738B69", "#333333"]},
        {"id": "lct_forest", "label": "森林图", "code": "FOR", "colors": ["#242424", "#8C3544", "#4476A0", "#A7ADAB", "#D4A44A"]},
        {"id": "lct_evidence", "label": "证据分层", "code": "EVD", "colors": ["#652A38", "#B65E4D", "#D0A344", "#5F7D70", "#3E5C73"]},
    ],
    "clinical_report": [
        {"id": "rpt_morandi_vivid", "label": "饱和莫兰迪", "code": "CVM", "colors": ["#356D82", "#679AA8", "#8FAB77", "#C7A64F", "#BD7078"]},
        {"id": "rpt_morandi_stable", "label": "稳重莫兰迪", "code": "CSM", "colors": ["#3E525A", "#708081", "#929B83", "#B8A66F", "#916D70"]},
        {"id": "rpt_clinical_blue", "label": "临床蓝白", "code": "CLB", "colors": ["#174F78", "#4F8FB4", "#8DB7C9", "#D7E3E6", "#B95861"]},
        {"id": "rpt_print_clear", "label": "打印黑灰", "code": "PRT", "colors": ["#161616", "#4D5357", "#8B9497", "#D2D8D7", "#A9414E"]},
        {"id": "rpt_word_report", "label": "报告蓝金", "code": "WRD", "colors": ["#274E70", "#5F8FAF", "#72946A", "#C7A247", "#A8545B"]},
        {"id": "rpt_meeting", "label": "汇报高亮", "code": "MTG", "colors": ["#235C82", "#278B89", "#D2A53A", "#C75A76", "#3D4345"]},
    ],
    "jama_series": [
        {"id": "jma_morandi_vivid", "label": "饱和莫兰迪", "code": "JVM", "colors": ["#294E68", "#5B8799", "#B65059", "#C6A14B", "#879E78"]},
        {"id": "jma_morandi_stable", "label": "稳重莫兰迪", "code": "JSM", "colors": ["#2E3E46", "#66777D", "#8D978F", "#B4A570", "#916C71"]},
        {"id": "jma_black_curve", "label": "黑线彩点", "code": "BLC", "colors": ["#111111", "#2C7FB8", "#E38B2C", "#6B9865", "#C6535B"]},
        {"id": "jma_statistics", "label": "统计蓝橙", "code": "STB", "colors": ["#1F6F9E", "#D97721", "#7A6AA6", "#71797D", "#B94C58"]},
        {"id": "jma_calibration", "label": "校准曲线", "code": "CAL", "colors": ["#005EA8", "#E07000", "#333333", "#9EA5A8", "#A83D4B"]},
        {"id": "jma_table_clean", "label": "表图清晰", "code": "TBL", "colors": ["#222222", "#5F6F7A", "#8F9CA2", "#CDD3D5", "#B54855"]},
    ],
}


FIGURE_PALETTE_OPTIONS = STYLE_PALETTE_OPTIONS["radiology_series"]


def style_by_id(style_id: str) -> Dict[str, object]:
    for style in FIGURE_STYLE_OPTIONS:
        if style["id"] == style_id:
            return deepcopy(style)
    return deepcopy(FIGURE_STYLE_OPTIONS[0])


def palettes_for_style(style_id: str) -> List[Dict[str, object]]:
    return deepcopy(STYLE_PALETTE_OPTIONS.get(style_id, FIGURE_PALETTE_OPTIONS))


def palette_by_id(style_id: str, palette_id: Optional[str] = None) -> Dict[str, object]:
    palettes = palettes_for_style(style_id)
    for palette in palettes:
        if palette["id"] == palette_id:
            return deepcopy(palette)
    return deepcopy(palettes[0])


def build_style_manifest(
    task_id: str,
    experiment_id: str,
    experiment_code: str,
    style_id: str,
    palette_id: str,
    applied_at: Optional[str] = None,
) -> Dict[str, object]:
    style = style_by_id(style_id)
    palette = palette_by_id(str(style["id"]), palette_id)
    timestamp = applied_at or datetime.now().isoformat(timespec="seconds")
    return {
        "schema": "huangsir.radiomics.figure_style.v2",
        "taskId": task_id,
        "experimentId": experiment_id,
        "experimentCode": experiment_code,
        "appliedAt": timestamp,
        "styleId": style["id"],
        "styleLabel": style["label"],
        "styleCode": style["code"],
        "styleGuidance": style.get("guidance", ""),
        "paletteId": palette["id"],
        "paletteLabel": palette["label"],
        "paletteCode": palette["code"],
        "colors": list(palette.get("colors", [])),
        "profile": deepcopy(style.get("profile", DEFAULT_PROFILE)),
        "scientificImagePolicy": "preserve_source_pixels",
    }
