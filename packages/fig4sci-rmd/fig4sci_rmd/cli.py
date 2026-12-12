"""fig4sci-rmd 命令行入口。

fig4sci-rmd doctor               环境自检（R / 依赖包 / 模板语法）
fig4sci-rmd templates            列出内置 R 模板
fig4sci-rmd new <family>         把一个模板落地到当前目录（含 scaffold.R）
fig4sci-rmd run <script.R>       用 Rscript 渲染并收集成图
fig4sci-rmd check <script.R>     R 源码预检（复用 fig4sci 的 20 项规则）
fig4sci-rmd backend [python|r]   读写出图后端偏好
"""

from __future__ import annotations

import argparse
import sys
import unicodedata
from pathlib import Path

from . import __version__
from .backend import config_path, read_backend, write_backend
from .runner import run_script
from .runtime import (
    MINIMAL_PACKAGES,
    PACKAGES_BY_TASK,
    check_script_syntax,
    install_hint,
    probe,
)
from .templates import SCAFFOLD, list_templates, materialize, missing_assets, resolve

OK, WARN, FAIL = "OK  ", "WARN", "FAIL"


def _width(text: str) -> int:
    """按终端显示宽度算长度：中文/全角占 2 格。"""
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)


def _row(status: str, name: str, detail: str = "", width: int = 20) -> str:
    return f"[{status}] {name}{' ' * max(width - _width(name), 1)}{detail}"


# --------------------------------------------------------------------------- #
# doctor
# --------------------------------------------------------------------------- #
def cmd_doctor(args: argparse.Namespace) -> int:
    """环境自检：R 可用性、依赖包、模板资产与语法。"""
    problems = 0
    print("fig4sci-rmd 环境自检")
    print("-" * 64)

    saved = read_backend()
    if saved:
        print(_row(OK, "backend", f"{saved['backend']}（{saved.get('source', '')}）"))
    else:
        print(
            _row(WARN, "backend", f"未设置；用 fig4sci-rmd backend r 记住选择（{config_path()}）")
        )

    task_packages = {name for pkgs in PACKAGES_BY_TASK.values() for name in pkgs}
    probe_names = tuple(
        dict.fromkeys([*MINIMAL_PACKAGES, "svglite", "ragg", *sorted(task_packages)])
    )
    env = probe(package_names=probe_names)
    if not env.available:
        problems += 1
        print(_row(FAIL, "Rscript", env.error or "未找到"))
        print("       装 R 后重试：Windows https://cran.r-project.org/bin/windows/base/")
        print("       或设 FIG4SCI_RSCRIPT 指向已安装的 Rscript")
    else:
        print(_row(OK, "Rscript", env.rscript or ""))
        print(_row(OK, "R 版本", env.version or "(未取到)"))

        for name in MINIMAL_PACKAGES:
            if env.packages.get(name):
                print(_row(OK, f"包 {name}", "已安装"))
            else:
                problems += 1
                print(_row(FAIL, f"包 {name}", "缺失（模板必需）"))

        for name in ("svglite", "ragg"):
            if env.packages.get(name):
                print(_row(OK, f"包 {name}", "已安装（矢量/高分辨率导出）"))
            else:
                print(_row(WARN, f"包 {name}", "缺失，将降级到 grDevices 设备（PDF/PNG 质量下降）"))

        # 按任务体检：只在有缺口时提示，避免正常环境下刷屏
        gaps_by_task = {
            task: [name for name in pkgs if not env.packages.get(name)]
            for task, pkgs in PACKAGES_BY_TASK.items()
        }
        gaps_by_task = {task: missing for task, missing in gaps_by_task.items() if missing}
        if not gaps_by_task:
            print(_row(OK, "任务依赖", f"{len(PACKAGES_BY_TASK)} 类任务所需 R 包齐全"))
        for task, missing in gaps_by_task.items():
            print(_row(WARN, f"任务 {task}", f"缺 {', '.join(missing)}（用到再装）"))

    gaps = missing_assets()
    if gaps:
        problems += 1
        print(_row(FAIL, "模板资产", f"缺失 {', '.join(gaps)}"))
    else:
        print(_row(OK, "模板资产", f"{len(list_templates())} 个模板 + scaffold.R"))

    if env.available:
        print("-" * 64)
        print("模板语法自检（Rscript parse，不执行）")
        targets = [SCAFFOLD, *(asset for asset in _all_assets())]
        syntax_fail = 0
        for target in targets:
            passed, detail = check_script_syntax(env.rscript or "", target)
            if passed:
                print(_row(OK, target.name, detail))
            else:
                syntax_fail += 1
                problems += 1
                print(_row(FAIL, target.name, detail))
        if not syntax_fail:
            print(_row(OK, "语法", f"{len(targets)} 个文件全部通过"))

    print("-" * 64)
    if problems:
        print(f"{problems} 项未通过")
        if env.available:
            hint = install_hint([n for n in MINIMAL_PACKAGES if not env.packages.get(n)])
            if hint:
                print(f"补装依赖：{hint}")
        else:
            print(
                "补装依赖（装好 R 之后）："
                'Rscript -e \'install.packages(c("ggplot2","patchwork"), '
                'repos="https://cloud.r-project.org")\''
            )
        return 1
    print("通过：R 侧已就绪")
    return 0


def _all_assets() -> list[Path]:
    from .templates import ASSET_DIR

    return sorted(ASSET_DIR.glob("*.R"))


# --------------------------------------------------------------------------- #
# templates / new
# --------------------------------------------------------------------------- #
def cmd_templates(args: argparse.Namespace) -> int:
    templates = list_templates()
    print(f"内置 R 模板：{len(templates)} 个（{SCAFFOLD.parent}）\n")
    for tpl in templates:
        print(f"{tpl.family:<12} {tpl.title}")
        print(f"{'':<12} CSV: {tpl.csv_columns}   建议尺寸: {tpl.width_mm}×{tpl.height_mm} mm")
        if tpl.note:
            print(f"{'':<12} 注: {tpl.note}")
    return 0


def cmd_new(args: argparse.Namespace) -> int:
    template = resolve(args.family)
    written = materialize(template.family, args.out)
    print(f"已生成（{template.title}）：")
    for path in written:
        print(f"  {path}")
    script = next(path for path in written if path.name == template.filename)
    print("\n下一步：")
    print(f"  1) 改数据：把 CSV 放到脚本旁，列名需含 {template.csv_columns}")
    print(f"  2) 渲染：fig4sci-rmd run {script.as_posix()}")
    print("  3) 自检：fig4sci-rmd check " + script.as_posix())
    return 0


# --------------------------------------------------------------------------- #
# run / check
# --------------------------------------------------------------------------- #
def cmd_run(args: argparse.Namespace) -> int:
    try:
        result = run_script(
            args.script,
            out_dir=args.out,
            timeout=args.timeout,
            dry_run=args.dry_run,
        )
    except FileNotFoundError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    except RuntimeError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2

    if result.dry_run:
        print("dry-run：将执行")
        print("  cwd:", result.script.parent)
        print("  cmd:", " ".join(result.command))
        print("  FIG4SCI_OUT:", result.out_dir)
        print("  FIG4SCI_SCAFFOLD:", SCAFFOLD)
        return 0

    print(f">>> {result.script.name}（{result.duration:.1f}s）")
    if not result.ok:
        print(f"    失败（退出码 {result.returncode}）")
        for line in (result.stderr or "").strip().splitlines()[-10:]:
            print(f"    {line}")
        return 1

    print(f"输出目录：{result.out_dir}")
    for path in result.produced:
        print(f"  {path.name}  ({path.stat().st_size / 1024:.0f} KB)")
    if not result.produced and args.verbose:
        print(result.stdout)
    return 0


def _scaffold_for(script: Path) -> Path | None:
    """找到脚本实际会 source 的脚手架：同目录 scaffold.R 优先，否则包内资产。"""
    sibling = script.parent / "scaffold.R"
    if sibling.is_file():
        return sibling
    return SCAFFOLD if SCAFFOLD.is_file() else None


def cmd_check(args: argparse.Namespace) -> int:
    """R 源码预检。

    R 项目的出图设置（字体/导出设备/字号）通常在 ``scaffold.R`` 里，入口脚本只是调用。
    只检查入口脚本会把一切判成 FAIL，所以这里把脚手架一并合入再跑规则。
    """
    script = Path(args.script).expanduser().resolve()
    if not script.is_file():
        print(f"错误：找不到 {script}", file=sys.stderr)
        return 2

    try:
        from fig4sci import validate  # noqa: PLC0415 —— 可选依赖
    except ImportError:
        env = probe()
        if not env.available:
            print("未安装 fig4sci，且本机没有 Rscript，无法预检。先 pip install fig4sci 或装 R。")
            return 2
        passed, detail = check_script_syntax(env.rscript or "", script)
        print(f"[{'OK  ' if passed else 'FAIL'}] R 语法检查：{detail}")
        print("提示：装了 fig4sci 后可用完整 20 项规则：pip install fig4sci")
        return 0 if passed else 1

    source = script.read_text(encoding="utf-8-sig")
    scaffold = _scaffold_for(script)
    if scaffold is not None:
        source += f"\n\n# ---- 合并检查：{scaffold.name} ----\n"
        source += scaffold.read_text(encoding="utf-8-sig")

    findings = validate.validate_source(source, "r")
    summary = validate.summarize(findings)
    print(validate.render_text(script, "r", findings, False))
    if scaffold is not None:
        print(f"\n注：已把 {scaffold.name} 一并纳入检查（R 的字体/导出设置通常放在脚手架里）")

    # 静态规则只能查分隔符；有 R 时补一次真正的 parse()，把 SOURCE-SYNTAX 的 WARN 补实
    env = probe()
    if env.available:
        passed, detail = check_script_syntax(env.rscript or "", script)
        print(f"[{'OK  ' if passed else 'FAIL'}] Rscript parse：{detail}")
        if not passed:
            return 1
    return 0 if summary["ready"] else 1


# --------------------------------------------------------------------------- #
# backend
# --------------------------------------------------------------------------- #
def cmd_backend(args: argparse.Namespace) -> int:
    if not args.value:
        saved = read_backend()
        if saved:
            print(f"当前后端：{saved['backend']}（{saved.get('source', '')}）")
        else:
            print(f"未设置。配置文件：{config_path()}")
        return 0
    try:
        path = write_backend(args.value)
    except ValueError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    print(f"已记住后端：{args.value} → {path}")
    return 0


# --------------------------------------------------------------------------- #
# 入口
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fig4sci-rmd",
        description="fig4sci 的 R 后端：Rscript 探测 + ggplot2/patchwork 模板 + 渲染 + R 源码预检",
    )
    parser.add_argument("--version", action="version", version=f"fig4sci-rmd {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="命令")

    sub.add_parser("doctor", help="环境自检（R/依赖包/模板语法）").set_defaults(func=cmd_doctor)
    sub.add_parser("templates", help="列出内置 R 模板").set_defaults(func=cmd_templates)

    p_new = sub.add_parser("new", help="把模板落地到目标目录（含 scaffold.R）")
    p_new.add_argument("family", help="模板名，如 grouped_bar / forest / 森林图")
    p_new.add_argument("--out", default=".", help="目标目录，默认当前目录")
    p_new.set_defaults(func=cmd_new)

    p_run = sub.add_parser("run", help="用 Rscript 渲染脚本并收集成图")
    p_run.add_argument("script", help=".R / .Rmd 绘图脚本")
    p_run.add_argument("--out", help="输出目录，默认脚本旁 figures/")
    p_run.add_argument("--timeout", type=int, default=600, help="超时秒数，默认 600")
    p_run.add_argument("--dry-run", action="store_true", help="只打印将执行的命令")
    p_run.add_argument("--verbose", action="store_true", help="失败或空产出时打印脚本标准输出")
    p_run.set_defaults(func=cmd_run)

    p_check = sub.add_parser("check", help="R 源码预检（复用 fig4sci 规则）")
    p_check.add_argument("script", help=".R / .Rmd 脚本")
    p_check.set_defaults(func=cmd_check)

    p_backend = sub.add_parser("backend", help="读写出图后端偏好")
    p_backend.add_argument("value", nargs="?", choices=("python", "r"), help="留空则只读")
    p_backend.set_defaults(func=cmd_backend)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    try:
        return int(args.func(args))
    except KeyError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
