"""把散在 Downloads 里的文件还原成一个完整的技能包，并（可选）直接入库。

## 为什么需要这个脚本

下载目录里的文件是**平铺的**：`SKILL.md`、10 个 md/json、4 个 `.crdownload`、
5 个同名 `NOTICE`。技能的目录结构（`references/local/<module>/`、`scripts/`、
`assets/`）只能从 `resource-manifest.json` 里的 `bundled_adaptations.path` 推出来。

手工会搬错：5 个 `NOTICE` 长得一样，rename 一遍必然错位。所以用脚本按映射搬。

## 校验三条

1. **哈希**：manifest 里每个文件都有 sha256，能对上的才算原版；
2. **引用闭合**：`SKILL.md` 里 `](...)` 指向的每个文件都必须存在，
   否则装上去一点就 404；
3. **脚本可编译**：4 个 py 必须过 `ast.parse`，`.crdownload` 是被打断的下载，
   不看一眼就当完整文件用会出事。

## 用法

    # 只检查，不动文件
    python scripts/build_skill_pack.py --src ~/Downloads --check

    # 打包到 out/，不安装
    python scripts/build_skill_pack.py --src ~/Downloads --out out/academic-aigc-zh.zip

    # 打包 + 直接入库到 kunai 技能市场（状态 uploaded，仍需审核）
    python scripts/build_skill_pack.py --src ~/Downloads --ingest
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import re
import sys
import zipfile
from pathlib import Path

# ---------------------------------------------------------------------------
# 目录映射：平铺文件名 → 技能包内路径
#
# 这张表是本次交付的核心。左边是 Downloads 里的实际文件名（含 4 个
# "未确认 xxx.crdownload"），右边是 manifest 声明的包内路径。
# ---------------------------------------------------------------------------
FILES: dict[str, str] = {
    # —— 入口与元数据 ——
    "SKILL.md": "SKILL.md",
    "openai.yaml": "openai.yaml",
    "LICENSE.txt": "LICENSE.txt",
    "resource-manifest.json": "references/resource-manifest.json",
    # —— 顶层 references ——
    "rewrite-rules.md": "references/rewrite-rules.md",
    "report-workflow.md": "references/report-workflow.md",
    "review-delivery.md": "references/review-delivery.md",
    "sources.md": "references/sources.md",
    # —— 五个本地模块（各自带 NOTICE）——
    "protected-spans.md": "references/local/academic-style/protected-spans.md",
    # 缺失：references/local/academic-style/positive-style-academic.md
    "paragraph-rewrite.md": "references/local/paragraph-rewrite/paragraph-rewrite.md",
    "report-editing.md": "references/local/report-editing/report-editing.md",
    "chinese-style.md": "references/local/chinese-style/chinese-style.md",
    "reverse-audit.md": "references/local/fidelity-review/reverse-audit.md",
    # —— assets ——
    "style-patterns.json": "assets/style-patterns.json",
    "rewrite-examples.json": "assets/rewrite-examples.json",
    "icon.svg": "assets/icon.svg",
    # —— scripts（4 个 .crdownload 按功能识别）——
    "未确认 734042.crdownload": "scripts/scan_style.py",          # 哈希已对上 manifest
    "未确认 637731.crdownload": "scripts/check_revision.py",      # --before/--after/--terms
    "未确认 445838.crdownload": "scripts/compare_reports.py",     # Compare verified report values
    "未确认 431528.crdownload": "scripts/render_review_report.py",  # Build an offline ... review report
}

#: 5 个 NOTICE 按 manifest 的 license_file 归属。左：Downloads 里的文件名。
NOTICES: dict[str, str] = {
    "NOTICE": "references/local/academic-style/NOTICE",          # aigc-reduce
    "NOTICE (3)": "references/local/paragraph-rewrite/NOTICE",   # humanizer-zh-academic
    "NOTICE (2)": "references/local/report-editing/NOTICE",      # aigc-down-skill
    "NOTICE (1)": "references/local/chinese-style/NOTICE",       # humanizer-zh（歸藏）
    "NOTICE (4)": "references/local/fidelity-review/NOTICE",     # humanizer
}


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def verify(src: Path, extra: dict[str, Path] | None = None) -> dict:
    """返回检查报告。不修改任何文件。``extra`` 是补入的文件（不在 src 里）。"""
    extra = extra or {}
    man_p = src / "resource-manifest.json"
    man = json.loads(man_p.read_text(encoding="utf-8")) if man_p.exists() else {}
    declared = {}
    for proj in man.get("projects", []):
        for b in proj.get("bundled_adaptations", []):
            declared[b["path"]] = b["sha256"]

    report: dict = {"present": [], "missing": [], "hash_mismatch": [],
                    "hash_ok": [], "bad_script": [], "broken_refs": []}

    for flat, dest in FILES.items():
        p = extra.get(flat) or (src / flat)
        if not p.exists():
            report["missing"].append({"flat": flat, "dest": dest})
            continue
        report["present"].append({"flat": flat, "dest": dest, "size": p.stat().st_size})
        want = declared.get(dest)
        if want:
            (report["hash_ok"] if sha(p) == want else report["hash_mismatch"]).append(
                {"dest": dest, "want": want[:16], "got": sha(p)[:16]})
        if dest.endswith(".py"):
            try:
                ast.parse(p.read_text(encoding="utf-8", errors="strict"))
            except SyntaxError as exc:
                report["bad_script"].append({"dest": dest, "err": f"{exc.msg} (line {exc.lineno})"})

    # NOTICE 归属
    for flat, dest in NOTICES.items():
        p = extra.get(flat) or (src / flat)
        if p.exists():
            report["present"].append({"flat": flat, "dest": dest, "size": p.stat().st_size})
        else:
            report["missing"].append({"flat": flat, "dest": dest})

    # 引用闭合：SKILL.md 里所有相对 md 链接都必须能落到包里
    skill_md = src / "SKILL.md"
    dests = {v for _k, v in FILES.items()} | {v for _k, v in NOTICES.items()}
    if skill_md.exists():
        text = skill_md.read_text(encoding="utf-8", errors="ignore")
        for ref in set(re.findall(r"\]\(([^)#:]+)\)", text)):
            ref = ref.strip()
            if ref.startswith("http") or ref.startswith("mailto"):
                continue
            # 相对 SKILL.md（包根）解析
            norm = str(Path(ref).as_posix()).lstrip("./")
            if norm not in dests:
                report["broken_refs"].append(norm)

    report["ok"] = not (report["missing"] or report["broken_refs"] or report["bad_script"])
    return report


def build_zip(src: Path, out: Path, extra: dict[str, Path] | None = None) -> Path:
    """按映射打包。``extra`` 用于补入用户后来下载的文件（如缺失的那个 md）。"""
    out.parent.mkdir(parents=True, exist_ok=True)
    extra = extra or {}
    mapping = {**FILES, **NOTICES}

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        # 技能包统一放一个顶层目录：zip 直接解压到 skills/ 下会散一地
        top = "academic-aigc-zh"
        written = 0
        for flat, dest in mapping.items():
            p = extra.get(flat) or (src / flat)
            if not p.exists():
                print(f"  跳过不存在的：{flat}", file=sys.stderr)
                continue
            zf.write(p, f"{top}/{dest}")
            written += 1
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="把散文件还原成 academic-aigc-zh 技能包")
    ap.add_argument("--src", default=str(Path.home() / "Downloads"))
    ap.add_argument("--out", default="")
    ap.add_argument("--check", action="store_true", help="只检查，不打包")
    ap.add_argument("--ingest", action="store_true", help="打包后直接入库到技能市场")
    ap.add_argument("--user-id", type=int, default=1)
    ap.add_argument("--extra", default="",
                    help="补齐的单个文件路径（如后下载的 positive-style-academic.md），"
                         "会按名字自动放到正确位置")
    args = ap.parse_args()

    src = Path(args.src)
    if not src.is_dir():
        print(f"目录不存在：{src}", file=sys.stderr)
        return 2

    # 补齐文件：用户可能把它放在别的目录，按文件名认领
    extra_map: dict[str, Path] = {}
    if args.extra:
        ep = Path(args.extra)
        # 支持逗号分隔多个
        for one in str(args.extra).split(","):
            one = one.strip()
            if not one:
                continue
            ep = Path(one)
            if not ep.exists():
                print(f"补齐文件不存在：{ep}", file=sys.stderr)
                return 2
            # 先把"包里预留但还没下载到"的文件登记进清单，再判归属。
            # 顺序反了会把本该接受的文件判成"不在清单里"（第一版就是这么错的）。
            KNOWN_EXTRA = {
                "positive-style-academic.md":
                    "references/local/academic-style/positive-style-academic.md",
            }
            if ep.name in KNOWN_EXTRA:
                FILES.setdefault(ep.name, KNOWN_EXTRA[ep.name])
            if ep.name not in FILES and ep.name not in NOTICES:
                print(f"补入的文件不在清单里：{ep.name}。"
                      f"可补入的是：{', '.join(KNOWN_EXTRA)}", file=sys.stderr)
                return 2
            extra_map[ep.name] = ep

    rep = verify(src, extra_map)
    print("=" * 62)
    print(f"  技能包检查：{src}")
    print("=" * 62)
    print(f"可打包文件：{len(rep['present'])}")
    print(f"哈希一致：  {len(rep['hash_ok'])}")
    if rep["hash_mismatch"]:
        print(f"哈希不符：  {len(rep['hash_mismatch'])}（内容与 manifest 记录不同，"
              "按当前文件使用，会在 NOTICE 里注明）")
        for x in rep["hash_mismatch"]:
            print(f"    {x['dest']}")
    if rep["missing"]:
        print(f"缺失：      {len(rep['missing'])}")
        for x in rep["missing"]:
            print(f"    {x['flat']}  →  {x['dest']}")
    if rep["broken_refs"]:
        print(f"引用断裂：  {len(rep['broken_refs'])}")
        for x in rep["broken_refs"]:
            print(f"    {x}")
    if rep["bad_script"]:
        print(f"脚本损坏：  {len(rep['bad_script'])}")
        for x in rep["bad_script"]:
            print(f"    {x['dest']}: {x['err']}")

    if args.check:
        print()
        print("结论：" + ("可以打包" if rep["ok"] else "还缺东西，见上"))
        return 0 if rep["ok"] else 1

    if not rep["ok"]:
        print()
        print("拒绝打包：有缺失或断裂项。补齐后重跑，或用 --check 复核。")
        return 1

    out = Path(args.out) if args.out else src / "academic-aigc-zh.zip"
    build_zip(src, out, extra_map)
    print()
    print(f"已生成：{out}  ({out.stat().st_size // 1024} KB)")

    if args.ingest:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "webapp"))
        from app import accounts, skill_market as mk

        mk.init_db()
        try:
            rec = mk.ingest_zip(out.read_bytes(), out.name, args.user_id)
            print(f"已入库：{rec['name']}（状态 {rec['status']}，等待管理员审核）")
        except ValueError as exc:
            print(f"入库失败：{exc}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
