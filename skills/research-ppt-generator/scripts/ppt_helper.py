#!/usr/bin/env python3
"""
research-ppt-generator — PPT生成辅助脚本
功能：时间计算、备注生成、大纲验证
"""

import argparse
import json
import math
import sys
from datetime import datetime

# ═══════════════════════════════════════════════════════
# 时间分配计算
# ═══════════════════════════════════════════════════════

def calculate_time_allocation(
    total_minutes: float,
    num_slides: int,
    slide_types: list = None,
) -> list:
    """
    根据汇报时长自动计算每页建议时间。
    
    slide_types: 每页类型列表，影响时间权重
      - "title": 标题页（0.5x）
      - "background": 背景（0.7x）
      - "methods": 方法（0.8x）
      - "results": 结果（1.5x）
      - "discussion": 讨论（1.2x）
      - "conclusion": 结论（0.8x）
      - "normal": 普通（1.0x）
    """
    if slide_types is None:
        slide_types = ["normal"] * num_slides

    # 权重映射
    weights = {
        "title": 0.5,
        "background": 0.7,
        "objective": 0.7,
        "methods": 0.8,
        "results": 1.5,
        "discussion": 1.2,
        "limitation": 0.8,
        "conclusion": 0.8,
        "acknowledgment": 0.4,
        "reference": 0.4,
        "normal": 1.0,
    }

    # 计算加权总权重
    type_weights = [weights.get(t, 1.0) for t in slide_types]
    total_weight = sum(type_weights)

    # 分配时间（秒）
    base_seconds = total_minutes * 60 / total_weight
    allocation = []
    for i, w in enumerate(type_weights):
        seconds = round(base_seconds * w)
        m, s = divmod(seconds, 60)
        allocation.append({
            "slide": i + 1,
            "type": slide_types[i],
            "minutes": m,
            "seconds": s,
            "display": f"{m}:{s:02d}",
        })

    return allocation


def format_time_table(allocation: list, slide_titles: list = None) -> str:
    """格式化为时间分配表"""
    lines = []
    lines.append("═" * 60)
    lines.append("  学术汇报时间分配表")
    lines.append("═" * 60)
    lines.append(f"  {'页码':<6} {'页面类型':<16} {'建议时间':<10} {'备注'}")
    lines.append("  " + "─" * 56)

    total_seconds = 0
    for item in allocation:
        title = (slide_titles[item["slide"] - 1] if slide_titles else "")
        note = "重点！" if item["type"] == "results" else ""
        lines.append(
            f"  {item['slide']:<6} {item['type']:<16} "
            f"{item['display']:<10} {note}"
        )
        total_seconds += item["minutes"] * 60 + item["seconds"]

    total_m = total_seconds // 60
    total_s = total_seconds % 60
    lines.append("  " + "─" * 56)
    lines.append(f"  合计时间：{total_m}:{total_s:02d} / {total_m} 分钟")
    lines.append("═" * 60)

    return "\n".join(lines)


# ═══════════════════════════════════════════════════════
# 演讲者备注生成
# ═══════════════════════════════════════════════════════

NOTE_LEVELS = {
    "brief": "简要（1-2句关键点）",
    "medium": "中等（3-5句完整段落）",
    "detailed": "详细（8-12句逐字稿）",
}


def generate_notes(
    slide_content: dict,
    level: str = "medium",
    key_findings: list = None,
) -> str:
    """
    根据页面内容生成演讲者备注。
    
    slide_content 结构：
    {
        "slide_num": 1,
        "type": "results",
        "title": "主要研究结果",
        "bullets": ["要点1", "要点2", ...],
        "data": {...},  # 可选，关键数据
    }
    """
    level = level.lower()
    bullets = slide_content.get("bullets", [])
    slide_type = slide_content.get("type", "normal")
    title = slide_content.get("title", "")

    notes_parts = []

    if level == "brief":
        # 简要：只写核心信息
        if slide_type == "title":
            notes_parts.append(f"大家好，今天汇报我们的研究：{title}。")
        elif slide_type == "results":
            for b in bullets[:2]:
                notes_parts.append(f"这里显示{b}")
        else:
            notes_parts.append("。".join(bullets[:2]))

    elif level == "medium":
        # 中等：完整段落
        if slide_type == "title":
            notes_parts.append(
                f"各位老师、同学，大家好。今天非常荣幸向大家汇报我们的研究："
                f"《{title}》。这项研究由{slide_content.get('authors', '我们团队')}完成。"
            )
        elif slide_type == "background":
            notes_parts.append(
                "首先介绍研究背景。" + " ".join(bullets)
            )
            notes_parts.append("这正是我们开展本研究的原因。")
        elif slide_type == "methods":
            notes_parts.append(
                "接下来介绍研究方法。" + " ".join(bullets)
            )
            notes_parts.append("这一设计使我们能够可靠地回答研究问题。")
        elif slide_type == "results":
            notes_parts.append("下面是我们的主要研究结果。")
            for i, b in enumerate(bullets):
                notes_parts.append(f"第{i+1}个发现：{b}")
            if key_findings:
                notes_parts.append(f"最关键的是：{key_findings[0]}")
        elif slide_type == "conclusion":
            notes_parts.append("总结一下。")
            notes_parts.append(" ".join(bullets))
            notes_parts.append("感谢大家的聆听，欢迎提问。")
        else:
            notes_parts.append("。".join(bullets))

    elif level == "detailed":
        # 详细：接近逐字稿
        notes_parts.append(f"[第{slide_content['slide_num']}页：{title}]")
        notes_parts.append("")
        if slide_type == "title":
            notes_parts.append(
                "（微笑，与听众进行眼神交流）"
                f"各位老师、各位同学，大家下午好。我是来自[单位]的[姓名]。"
                f"今天非常荣幸能够向大家汇报我们最近完成的一项研究，"
                f"题目是《{title}》。"
                "这项研究旨在探讨[核心问题]，希望我们的发现能够为[领域]提供新的证据。"
            )
        elif slide_type == "background":
            notes_parts.append(
                "首先，让我简要介绍一下本研究的问题提出的背景。"
            )
            for b in bullets:
                notes_parts.append(f"{b}。具体来说，[展开解释...]")
            notes_parts.append(
                "因此，基于以上背景，我们提出了本研究的核心问题：[问题]。"
            )
        elif slide_type == "methods":
            notes_parts.append("接下来，我将详细介绍本研究采用的方法学设计。")
            for b in bullets:
                notes_parts.append(f"{b}。[补充说明...]")
            notes_parts.append(
                "综上所述，这一研究设计在方法学上是严谨的，能够有效回答我们的研究问题。"
            )
        elif slide_type == "results":
            notes_parts.append(
                "好，接下来进入本研究的核心部分——研究结果。"
                "请大家看这张图/表。"
            )
            for i, b in enumerate(bullets):
                notes_parts.append(
                    f"第{i+1}个发现，[指向图表对应位置]：{b}。"
                    f"请注意这里的[关键数字]，这说明[解释]。"
                )
            notes_parts.append(
                f"综上所述，我们的研究结果显示[核心结论]。"
                f"特别需要强调的是，[key_findings[0] if key_findings else '核心发现']。"
            )
        elif slide_type == "discussion":
            notes_parts.append("接下来，我对研究结果进行简要讨论。")
            for b in bullets:
                notes_parts.append(f"{b}。这意味着[解释临床/理论意义]。")
        elif slide_type == "limitation":
            notes_parts.append(
                "当然，任何研究都有其局限性，我们也不例外。"
                "在此，我主动说明本研究存在的几点局限。"
            )
            for b in bullets:
                notes_parts.append(f"首先，{b}。这对结果解读的影响是[说明]。")
        elif slide_type == "conclusion":
            notes_parts.append("最后，总结一下本研究的主要结论。")
            for b in bullets:
                notes_parts.append(f"第一，{b}。")
            notes_parts.append(
                "以上就是我们研究的主要发现。我们相信这些发现对[领域/实践]具有重要意义。"
                "感谢各位的聆听，欢迎大家提问，谢谢！"
            )
        else:
            for b in bullets:
                notes_parts.append(f"{b}。[补充说明...]")

        # 添加时间提醒
        notes_parts.append("")
        notes_parts.append(f"[⏱ 本页建议用时约 X 分钟，注意控制语速]")

    return "\n".join(notes_parts)


# ═══════════════════════════════════════════════════════
# 大纲验证
# ═══════════════════════════════════════════════════════

REQUIRED_SLIDE_TYPES = {
    "title", "background", "objective",
    "methods", "results", "conclusion",
}


def validate_outline(slide_types: list) -> dict:
    """
    验证大纲是否包含必要页面类型。
    返回：{"valid": bool, "missing": set, "warnings": list}
    """
    actual_types = set(slide_types)
    missing = REQUIRED_SLIDE_TYPES - actual_types

    warnings = []
    # 检查页数
    if len(slide_types) < 8:
        warnings.append(f"页数偏少（{len(slide_types)}页），建议至少10页")
    elif len(slide_types) > 20:
        warnings.append(f"页数偏多（{len(slide_types)}页），建议压缩至16页以内")

    # 检查方法页
    methods_count = slide_types.count("methods")
    if methods_count > 2:
        warnings.append(f"方法页过多（{methods_count}页），建议合并")

    # 检查结果页
    results_count = slide_types.count("results")
    if results_count < 2:
        warnings.append("结果页偏少，难以充分展示研究发现")

    return {
        "valid": len(missing) == 0,
        "missing": missing,
        "warnings": warnings,
        "total_slides": len(slide_types),
    }


# ═══════════════════════════════════════════════════════
# CLI
# ═══════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="research-ppt-generator — PPT生成辅助脚本"
    )
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # time — 时间分配计算
    time_p = subparsers.add_parser("time", help="计算时间分配")
    time_p.add_argument("--minutes", "-m", type=float, required=True,
                        help="总汇报时长（分钟）")
    time_p.add_argument("--slides", "-s", type=str, required=True,
                        help="每页类型，逗号分隔，如：title,background,methods,results,results,conclusion")
    time_p.add_argument("--titles", "-t", type=str, default="",
                        help="每页标题，逗号分隔（可选）")

    # notes — 生成备注
    notes_p = subparsers.add_parser("notes", help="生成演讲者备注")
    notes_p.add_argument("--input", "-i", required=True,
                         help="页面内容 JSON 文件路径")
    notes_p.add_argument("--level", "-l", required=True,
                         choices=["brief", "medium", "detailed"],
                         help="详细程度")
    notes_p.add_argument("--output", "-o", default="",
                         help="输出文件路径（可选）")

    # validate — 大纲验证
    val_p = subparsers.add_parser("validate", help="验证大纲完整性")
    val_p.add_argument("--slides", "-s", type=str, required=True,
                        help="每页类型，逗号分隔")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    if args.command == "time":
        slide_types = [s.strip() for s in args.slides.split(",")]
        allocation = calculate_time_allocation(args.minutes, len(slide_types), slide_types)
        titles = [t.strip() for t in args.titles.split(",")] if args.titles else None
        print(format_time_table(allocation, titles))

    elif args.command == "notes":
        with open(args.input, "r", encoding="utf-8") as f:
            slide_content = json.load(f)
        notes = generate_notes(slide_content, args.level)
        print(notes)
        if args.output:
            with open(args.output, "w", encoding="utf-8") as f:
                f.write(notes)
            print(f"\n已保存至: {args.output}")

    elif args.command == "validate":
        slide_types = [s.strip() for s in args.slides.split(",")]
        result = validate_outline(slide_types)
        print(f"大纲验证结果：")
        print(f"  总页数：{result['total_slides']}")
        print(f"  必要页面缺失：{result['missing'] if result['missing'] else '无'}")
        if result["warnings"]:
            print(f"  警告：")
            for w in result["warnings"]:
                print(f"    - {w}")
        print(f"  验证结果：{'✓ 通过' if result['valid'] else '✗ 不通过'}")


if __name__ == "__main__":
    main()
