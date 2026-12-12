#!/usr/bin/env python3
"""
paper-reviewer — 学术论文六关模拟审稿编排器
管理六关审稿流程：串行执行、评分汇总、报告生成。
"""

import argparse
import os
import sys
from datetime import datetime

# ═══════════════════════════════════════════════════════
# 配置
# ═══════════════════════════════════════════════════════

GATE_NAMES = {
    1: "主编 Desk Reject",
    2: "理论审稿人",
    3: "方法学专家",
    4: "文献专家",
    5: "逻辑编辑",
    6: "统计审查",
}

GATE_WEIGHTS = {
    1: 0.10,  # Editor
    2: 0.15,  # Theory
    3: 0.25,  # Methodology
    4: 0.15,  # Literature
    5: 0.15,  # Logic
    6: 0.20,  # Statistics
}

# 快速扫描模式：只跑 1 + 3 + 6 关
QUICK_SCAN_GATES = [1, 3, 6]

GATE_PROMPT_FILES = {
    1: "gate1_editor.md",
    2: "gate2_theory.md",
    3: "gate3_methodology.md",
    4: "gate4_literature.md",
    5: "gate5_logic.md",
    6: "gate6_statistics.md",
}

SKILL_DIR = os.path.dirname(os.path.dirname(__file__))
REFERENCES_DIR = os.path.join(SKILL_DIR, "references")
ASSETS_DIR = os.path.join(SKILL_DIR, "assets")


def load_prompt(gate_num: int) -> str:
    """加载指定关卡的审稿人 Prompt"""
    fname = GATE_PROMPT_FILES.get(gate_num)
    if not fname:
        return ""
    path = os.path.join(REFERENCES_DIR, fname)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    return ""


def load_template(template_name: str) -> str:
    """加载报告模板"""
    path = os.path.join(ASSETS_DIR, template_name)
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            return f.read()
    return ""


def grade_from_score(score: float) -> str:
    if score >= 85:
        return "A"
    elif score >= 70:
        return "B"
    elif score >= 50:
        return "C"
    else:
        return "D"


def recommendation_from_total(score: float) -> str:
    if score >= 80:
        return "Accept（接收）"
    elif score >= 65:
        return "Minor Revision（小修）"
    elif score >= 50:
        return "Major Revision（大修）"
    else:
        return "Reject（拒稿）"


def compute_total(gate_results: dict, gate_list: list) -> float:
    """计算加权总分"""
    if not gate_list:
        return 0.0
    weighted_sum = sum(GATE_WEIGHTS[g] * gate_results[g]["score"] for g in gate_list)
    weight_sum = sum(GATE_WEIGHTS[g] for g in gate_list)
    return round(weighted_sum / weight_sum, 1) if weight_sum > 0 else 0.0


def cmd_list_gates():
    """列出所有关卡信息"""
    print("=" * 60)
    print("  paper-reviewer — 六关审稿系统")
    print("=" * 60)
    print()
    for g in range(1, 7):
        print(f"  第{g}关 │ {GATE_NAMES[g]}（权重：{GATE_WEIGHTS[g]*100:.0f}%）")
        path = os.path.join(REFERENCES_DIR, GATE_PROMPT_FILES[g])
        status = "✓ Prompt 就绪" if os.path.exists(path) else "✗ Prompt 缺失"
        print(f"         {status} — references/{GATE_PROMPT_FILES[g]}")
        print()
    print("  模式：")
    print("    all   — 全面审稿（6关串联）")
    print("    quick — 快速扫描（1+3+6）")
    print("    1-6   — 单关诊断")
    print("    x,y,z — 跳关审稿（如 1,3,6）")


def cmd_prepare(gate_list: list, output_dir: str):
    """导出指定关卡的 Prompt 为独立文件"""
    os.makedirs(output_dir, exist_ok=True)
    for g in gate_list:
        prompt = load_prompt(g)
        if not prompt:
            print(f"⚠ 第{g}关 Prompt 文件缺失")
            continue
        out_path = os.path.join(output_dir, f"gate{g}_{GATE_PROMPT_FILES[g]}")
        # 确保目录存在
        with open(out_path, "w", encoding="utf-8") as f:
            f.write(prompt)
        print(f"✓ 第{g}关 [{GATE_NAMES[g]}] → {out_path}")
    print(f"\n已导出 {len(gate_list)} 个关口 Prompt 至 {output_dir}")


def cmd_build_report(gate_results: dict, gate_list: list, output_path: str):
    """根据评分构建综合报告"""
    total = compute_total(gate_results, gate_list)
    grade = grade_from_score(total)
    rec = recommendation_from_total(total)

    template = load_template("report_template.md")
    if not template:
        template = "# 审稿报告\n\n总评分: {total_score}\n等级: {total_grade}\n建议: {final_recommendation}\n"
        print("⚠ 报告模板缺失，使用简化输出")
        print(template.format(
            total_score=total,
            total_grade=grade,
            final_recommendation=rec,
        ))
        return

    # 基本填充
    report = template
    report = report.replace("{paper_title}", gate_results.get("paper_title", "未提供"))
    report = report.replace("{review_date}", datetime.now().strftime("%Y-%m-%d"))
    report = report.replace("{review_mode}",
                            "全面审稿" if len(gate_list) == 6 else
                            "快速扫描" if gate_list == QUICK_SCAN_GATES else
                            f"自定义审稿（第{','.join(str(g) for g in gate_list)}关）")
    report = report.replace("{target_journal}", gate_results.get("target_journal", "未指定"))
    report = report.replace("{total_score}", str(total))
    report = report.replace("{total_grade}", grade)
    report = report.replace("{final_recommendation}", rec)

    # 分关评分表
    for g in gate_list:
        r = gate_results.get(g, {})
        report = report.replace(f"{{g{g}_score}}", str(r.get("score", "-")))
        report = report.replace(f"{{g{g}_grade}}", grade_from_score(r.get("score", 0)))
        report = report.replace(f"{{g{g}_key}}", r.get("key_finding", "-"))

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"✓ 审稿报告已生成：{output_path}")


def main():
    parser = argparse.ArgumentParser(
        description="paper-reviewer — 学术论文六关模拟审稿编排器"
    )
    subparsers = parser.add_subparsers(dest="command", help="子命令")

    # list — 列出所有关卡
    subparsers.add_parser("list", help="列出所有关卡信息")

    # prepare — 导出 Prompt
    prep = subparsers.add_parser("prepare", help="导出指定关卡的审稿人 Prompt")
    prep.add_argument("--gates", type=str, default="all",
                      help="关卡选择：all / quick / 1,3,6")
    prep.add_argument("--output", type=str, default="./review_prompts",
                      help="输出目录（默认 ./review_prompts）")

    # score — 计算总分
    score_p = subparsers.add_parser("score", help="根据各关分数计算加权总分")
    score_p.add_argument("--scores", type=str, required=True,
                         help="各关分数，格式：1:80,2:75,3:60,4:70,5:65,6:55")

    # report — 生成报告
    report_p = subparsers.add_parser("report", help="生成审稿报告（模板填充）")
    report_p.add_argument("--scores", type=str, required=True,
                          help="各关分数，格式：1:80,2:75,3:60,4:70,5:65,6:55")
    report_p.add_argument("--output", type=str, default="./review_report.md",
                          help="输出文件路径")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        return

    if args.command == "list":
        cmd_list_gates()

    elif args.command == "prepare":
        gates = parse_gates(args.gates)
        cmd_prepare(gates, args.output)

    elif args.command == "score":
        gate_results = parse_scores(args.scores)
        gate_list = list(gate_results.keys())
        total = compute_total(gate_results, gate_list)
        grade = grade_from_score(total)
        rec = recommendation_from_total(total)
        print(f"加权总分: {total}/100 ({grade})")
        print(f"建议: {rec}")
        for g in sorted(gate_list):
            r = gate_results[g]
            gl = grade_from_score(r["score"])
            print(f"  第{g}关 [{GATE_NAMES[g]}]: {r['score']}/100 ({gl})")

    elif args.command == "report":
        gate_results = parse_scores(args.scores)
        gate_list = list(gate_results.keys())
        cmd_build_report(gate_results, gate_list, args.output)


def parse_gates(gate_str: str) -> list:
    """解析关卡选择字符串"""
    s = gate_str.strip().lower()
    if s in ("all", "全部", "全面"):
        return list(range(1, 7))
    if s in ("quick", "快速", "scan"):
        return QUICK_SCAN_GATES[:]
    try:
        parts = [x.strip() for x in s.split(",")]
        gates = []
        for p in parts:
            if p.isdigit():
                g = int(p)
                if 1 <= g <= 6:
                    gates.append(g)
        return sorted(gates)
    except ValueError:
        print(f"无效的关卡选择: {gate_str}", file=sys.stderr)
        return []


def parse_scores(score_str: str) -> dict:
    """解析分数字符串

    格式: "1:80,2:75,3:60,4:70,5:65,6:55" 或
           "1:80/key,2:75/key" 含 key_finding
    """
    results = {"paper_title": "未提供"}
    for part in score_str.split(","):
        part = part.strip()
        try:
            # 格式: gate_id:score[/key_finding]
            sub = part.split(":", 1)
            if len(sub) != 2:
                continue
            gate_id = int(sub[0])
            rest = sub[1]
            if "/" in rest:
                score_str_g, key = rest.split("/", 1)
                score = float(score_str_g)
                results[gate_id] = {"score": score, "key_finding": key}
            else:
                score = float(rest)
                results[gate_id] = {"score": score, "key_finding": ""}
        except (ValueError, IndexError):
            continue
    return results


if __name__ == "__main__":
    main()
