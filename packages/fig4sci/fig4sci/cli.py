"""fig4sci 命令行入口。

子命令：

    fig4sci doctor            环境自检（依赖 / 字体 / 输出目录 / 示例完整性）
    fig4sci list              列出内置示例与脚本
    fig4sci run <demo>        运行示例脚本并把成图收进输出目录
    fig4sci roadmap --demo imn    画 IMN 基金技术路线图（内置复刻）
    fig4sci roadmap --spec s.json 按声明式 spec 画任意技术路线图\n    fig4sci scheme --demo imn    画卡片看板式技术路线图（彩色分区 + 内嵌小图）
    fig4sci check plot.py     源码预检（字号/字体/DPI/导出/尺寸）
    fig4sci audit-figure fig.png 成图像素级验收（配色/留白/白边）
    fig4sci audit-pdf fig.pdf 审计导出 PDF 的实际字号下限
    fig4sci path              打印路径解析结果
    fig4sci --version         版本号

设计原则：脚本零改动。示例脚本内的 ``./figures/`` 相对路径靠「工作目录 =
脚本目录」满足，默认把示例复制到临时工作区运行，不污染安装目录。
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import __version__
from .demos import catalog, list_scripts, resolve_demo
from .paths import demos_dir, describe, output_root, package_dir, repo_root

OK, WARN, FAIL = "OK  ", "WARN", "FAIL"

#: doctor 检查的核心依赖及最低版本要求
CORE_DEPS = {
    "numpy": "1.24",
    "scipy": "1.10",
    "matplotlib": "3.9",
    "seaborn": "0.12",
    "python-dateutil": "2.8",
}


def _row(status: str, name: str, detail: str = "") -> str:
    return f"[{status}] {name:<22} {detail}"


# --------------------------------------------------------------------------- #
# doctor
# --------------------------------------------------------------------------- #
def _version_tuple(text: str) -> tuple[int, ...]:
    parts: list[int] = []
    for chunk in text.split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts)


def cmd_doctor(_args: argparse.Namespace) -> int:
    """环境自检，全通过退出码 0，有 FAIL 退出码 1。"""
    from importlib import metadata

    problems = 0
    print("fig4sci 环境自检")
    print("-" * 62)

    v = sys.version_info
    if (v.major, v.minor) >= (3, 10):
        print(_row(OK, "python", f"{v.major}.{v.minor}.{v.micro}"))
    else:
        problems += 1
        print(_row(FAIL, "python", f"需要 >=3.10，当前 {v.major}.{v.minor}"))

    for dep, minimum in CORE_DEPS.items():
        try:
            installed = metadata.version(dep)
        except metadata.PackageNotFoundError:
            problems += 1
            print(_row(FAIL, dep, "未安装"))
            continue
        if _version_tuple(installed) >= _version_tuple(minimum):
            print(_row(OK, dep, f"{installed}（要求 >={minimum}）"))
        else:
            problems += 1
            print(_row(FAIL, dep, f"{installed} 低于要求 {minimum}"))

    try:
        from .style import installed_fonts  # noqa: PLC0415

        fonts = installed_fonts()
        missing = [name for name, ok in fonts.items() if not ok]
        detail = "全部就绪" if not missing else f"缺失 {', '.join(missing)}（会回退到 DejaVu Sans）"
        status = OK if not missing else WARN
        print(_row(status, "fonts", detail))
    except Exception as exc:  # pragma: no cover —— 字体表异常不影响出图
        problems += 1
        print(_row(FAIL, "fonts", f"{type(exc).__name__}: {exc}"))

    demo_names = sorted(p.name for p in demos_dir().glob("figure_*") if p.is_dir())
    script_total = sum(len(list_scripts(d)) for d in demo_names)
    if script_total:
        print(_row(OK, "demos", f"{len(demo_names)} 个示例 / {script_total} 个脚本"))
    else:
        problems += 1
        print(_row(FAIL, "demos", f"{demos_dir()} 下没有可用脚本"))

    target = output_root(create=True)
    probe = target / ".fig4sci_write_probe"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        print(_row(OK, "output_dir", str(target)))
    except OSError as exc:
        problems += 1
        print(_row(FAIL, "output_dir", f"{target} 不可写：{exc}"))

    root = repo_root()
    mode = "kunai 仓库内（editable）" if root else "独立运行"
    print(_row(OK, "install", f"{package_dir()} · {mode}"))

    print("-" * 62)
    print("通过" if problems == 0 else f"{problems} 项未通过")
    return 0 if problems == 0 else 1


# --------------------------------------------------------------------------- #
# list / path
# --------------------------------------------------------------------------- #
def cmd_list(args: argparse.Namespace) -> int:
    data = catalog()
    if args.json:
        import json  # noqa: PLC0415

        print(json.dumps(data, ensure_ascii=False, indent=2))
        return 0

    if not data:
        print(f"未找到示例：{demos_dir()}")
        return 1
    total = sum(len(v) for v in data.values())
    print(f"内置示例：{len(data)} 个 / 脚本 {total} 个（{demos_dir()}）\n")
    for demo, scripts in data.items():
        print(f"{demo}")
        for script in scripts:
            print(f"    {script}")
    return 0


def cmd_path(_args: argparse.Namespace) -> int:
    for key, value in describe().items():
        print(f"{key:<12} {value}")
    return 0


# --------------------------------------------------------------------------- #
# check（源码预检）/ audit-pdf（导出件字号审计）
# --------------------------------------------------------------------------- #
def cmd_check(args: argparse.Namespace) -> int:
    """转发给 validate 模块：源码级出版规范预检。"""
    from . import validate  # noqa: PLC0415 —— 只有用到时才加载 700+ 行校验器

    return int(validate.main(list(args.args)))


def cmd_audit_figure(args: argparse.Namespace) -> int:
    """转发给 audit_figure 模块：成图像素级验收（饱和度/色族/留白/白边/字号）。"""
    from .audit_figure import main as audit_figure_main  # noqa: PLC0415

    return int(audit_figure_main(list(args.args)))


def cmd_audit_pdf(args: argparse.Namespace) -> int:
    """转发给 pdf_audit 模块：审计导出 PDF 的实际字号下限。"""
    from . import pdf_audit  # noqa: PLC0415

    return int(pdf_audit.main(list(args.args)))


def cmd_template(args: argparse.Namespace) -> int:
    """转发给 templates 模块：五类已验证模板出图（需真实 CSV，或 --demo）。"""
    from . import templates  # noqa: PLC0415

    return int(templates.main(list(args.args)))


# --------------------------------------------------------------------------- #
# roadmap（基金技术路线图）
# --------------------------------------------------------------------------- #
def cmd_roadmap(args: argparse.Namespace) -> int:
    """画技术路线图：内置 IMN 复刻，或读用户声明式 JSON spec。"""
    from .roadmap import draw_roadmap, imn_roadmap  # noqa: PLC0415

    formats = [f.strip() for f in args.formats.split(",") if f.strip()]
    out_dir = Path(args.out).expanduser().resolve() if args.out else output_root(True) / "roadmap"
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.spec:
        spec_path = Path(args.spec).expanduser().resolve()
        if not spec_path.is_file():
            print(f"错误：找不到 spec 文件 {spec_path}", file=sys.stderr)
            return 2
        name = args.name or spec_path.stem
        builder_spec: dict | Path = spec_path
        print(f"从 spec 出图：{spec_path}")
    elif args.demo:
        if args.demo.lower() not in ("imn", "imn_roadmap"):
            print(f"错误：未知内置路线图 {args.demo!r}，可选 imn", file=sys.stderr)
            return 2
        name = args.name or "imn_technical_roadmap"
        builder_spec = imn_roadmap().to_spec()
        print("内置示例：IMN 技术路线图（周武广东省自然科学基金 V5 图1 复刻）")
    else:
        print("错误：需指定 --demo imn 或 --spec <file.json>", file=sys.stderr)
        return 2

    target = out_dir / name
    paths = draw_roadmap(builder_spec, target, formats=formats, dpi=args.dpi)
    print("-" * 62)
    print(f"输出目录：{out_dir}")
    for p in paths:
        print(f"  {p.name}  ({p.stat().st_size / 1024:.0f} KB)")
    return 0


def cmd_scheme(args: argparse.Namespace) -> int:
    """画彩色分区 / 卡片看板式技术路线图。"""
    from .scheme import imn_board  # noqa: PLC0415

    formats = [f.strip() for f in args.formats.split(",") if f.strip()]
    out_dir = Path(args.out).expanduser().resolve() if args.out else output_root(True) / "scheme"
    out_dir.mkdir(parents=True, exist_ok=True)

    if args.demo.lower() not in ("imn", "imn_board"):
        print(f"错误：未知内置版式 {args.demo!r}，可选 imn", file=sys.stderr)
        return 2
    name = args.name or "imn_roadmap_board"
    print("内置示例：IMN 技术路线图（卡片看板版）")

    paths = imn_board().save(out_dir / name, formats=formats, dpi=args.dpi)
    print("-" * 62)
    print(f"输出目录：{out_dir}")
    for p in paths:
        print(f"  {p.name}  ({p.stat().st_size / 1024:.0f} KB)")
    return 0


# --------------------------------------------------------------------------- #
# run
# --------------------------------------------------------------------------- #
def _stage_copy(source: Path) -> Path:
    """把示例目录复制到临时工作区，避免向安装目录写 figures/。"""
    workspace = Path(tempfile.mkdtemp(prefix="fig4sci_"))
    shutil.copytree(source, workspace / source.name)
    return workspace / source.name


def _pick_scripts(demo_path: Path, wanted: list[str] | None) -> list[Path]:
    scripts = list_scripts(demo_path)
    if not wanted:
        return scripts
    wanted_set = {w.lower().removesuffix(".py") for w in wanted}
    picked = [s for s in scripts if s.stem.lower() in wanted_set or s.name.lower() in wanted_set]
    missing = wanted_set - {s.stem.lower() for s in picked}
    if missing:
        raise FileNotFoundError(
            f"{demo_path.name} 下没有脚本 {sorted(missing)}；可选：{[s.name for s in scripts]}"
        )
    return picked


def _collect_outputs(figures_dir: Path, out_dir: Path) -> list[Path]:
    """把示例产出的图片收进 kunai 输出目录。"""
    if not figures_dir.is_dir():
        return []
    out_dir.mkdir(parents=True, exist_ok=True)
    moved: list[Path] = []
    for src in sorted(figures_dir.rglob("*")):
        if not src.is_file():
            continue
        dst = out_dir / src.name
        if src.resolve() != dst.resolve():
            shutil.copy2(src, dst)
        moved.append(dst)
    return moved


def cmd_run(args: argparse.Namespace) -> int:
    """运行示例脚本。返回 0 表示全部脚本成功。"""
    demo_path = resolve_demo(args.demo)
    scripts = _pick_scripts(demo_path, args.script)
    if not scripts:
        print(f"{demo_path.name} 下没有可运行脚本")
        return 1

    out_dir = (
        Path(args.out).expanduser().resolve() if args.out else output_root(True) / demo_path.name
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    env = os.environ.copy()
    env.setdefault("MPLBACKEND", "Agg")  # 无显示环境也要能出图
    if args.strict_tex:
        env["FIG4SCI_STRICT_TEX"] = "1"
    failures = 0
    produced: list[Path] = []

    for script in scripts:
        workdir = demo_path if args.in_place else _stage_copy(demo_path)
        script_path = workdir / script.name
        run_env = env | {
            "PYTHONPATH": os.pathsep.join(filter(None, [str(workdir), env.get("PYTHONPATH")]))
        }
        print(f"\n>>> {demo_path.name}/{script.name}")
        # 走 _runner：补建 figures/、检测不到 LaTeX 时降级 usetex，脚本本身零改动
        result = subprocess.run(
            [sys.executable, "-m", "fig4sci._runner", script_path.name],
            cwd=workdir,
            env=run_env,
            capture_output=True,
            text=True,
            timeout=args.timeout,
        )
        if result.returncode != 0:
            failures += 1
            print(f"    失败（退出码 {result.returncode}）")
            tail = (result.stderr or "").strip().splitlines()[-8:]
            for line in tail:
                print(f"    {line}")
        else:
            staged_figures = workdir / "figures"
            saved = _collect_outputs(staged_figures, out_dir)
            produced.extend(saved)
            print(f"    完成，产出 {len(saved)} 个文件")

        if args.verbose and result.stdout.strip():
            print(result.stdout.strip())
        if not args.in_place and not args.keep_workdir:
            shutil.rmtree(workdir.parent, ignore_errors=True)

    print("\n" + "-" * 62)
    print(f"输出目录：{out_dir}")
    for path in dict.fromkeys(produced):  # 多脚本可能写同名文件，去重后列出
        print(f"  {path.name}  ({path.stat().st_size / 1024:.0f} KB)")
    if failures:
        print(f"{failures}/{len(scripts)} 个脚本失败")
        return 1
    print(f"{len(scripts)} 个脚本全部成功")
    return 0


# --------------------------------------------------------------------------- #
# 入口
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fig4sci",
        description="fig4sci —— SCI 级出版配图工具（figures4papers 家族样式 + kunai 集成）",
    )
    parser.add_argument("--version", action="version", version=f"fig4sci {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="命令")

    sub.add_parser("doctor", help="环境自检").set_defaults(func=cmd_doctor)
    sub.add_parser("path", help="打印路径解析结果").set_defaults(func=cmd_path)

    p_check = sub.add_parser("check", help="成图源码预检（字号/字体/DPI/可编辑文字/尺寸…）")
    p_check.add_argument(
        "args",
        nargs=argparse.REMAINDER,
        help="透传参数，用法同: fig4sci check <source.py> [--backend r] [--json] [--strict]",
    )
    p_check.set_defaults(func=cmd_check)

    p_fig = sub.add_parser(
        "audit-figure", help="成图像素级验收（饱和度/色族/留白/白边/字号）"
    )
    p_fig.add_argument(
        "args",
        nargs=argparse.REMAINDER,
        help="透传参数，用法同: fig4sci audit-figure <fig.png> [--pdf fig.pdf] "
        "[--width-mm 183] [--min-pt 5] [--json] [--strict]",
    )
    p_fig.set_defaults(func=cmd_audit_figure)

    p_pdf = sub.add_parser("audit-pdf", help="审计导出 PDF 的实际字号下限")
    p_pdf.add_argument(
        "args",
        nargs=argparse.REMAINDER,
        help="透传参数，用法同: fig4sci audit-pdf <fig.pdf> [--min-pt 5] [--json]",
    )
    p_pdf.set_defaults(func=cmd_audit_pdf)

    p_template = sub.add_parser(
        "template", help="五类已验证模板出图（volcano/roc/dotplot/marginal/paired）"
    )
    p_template.add_argument(
        "args",
        nargs=argparse.REMAINDER,
        help="透传参数，用法同: fig4sci template volcano --input d.csv --output out/fig1",
    )
    p_template.set_defaults(func=cmd_template)

    p_rm = sub.add_parser("roadmap", help="基金技术路线图（方框/箭头/泳道/中文）")
    p_rm.add_argument("--demo", help="内置示例：imn（周武广东省自然科学基金 V5 图1）")
    p_rm.add_argument("--spec", help="自定义声明式 JSON spec 文件路径")
    p_rm.add_argument("--name", help="输出文件名（不含扩展名）")
    p_rm.add_argument("--out", help="输出目录，默认 <kunai>/data/_outputs/fig4sci/roadmap")
    p_rm.add_argument("--formats", default="png,pdf", help="导出格式，逗号分隔，默认 png,pdf")
    p_rm.add_argument("--dpi", type=int, default=600, help="位图分辨率，默认 600")
    p_rm.set_defaults(func=cmd_roadmap)

    p_sc = sub.add_parser("scheme", help="彩色分区/卡片看板式技术路线图")
    p_sc.add_argument("--demo", default="imn", help="内置版式：imn（卡片看板版）")
    p_sc.add_argument("--name", help="输出文件名（不含扩展名）")
    p_sc.add_argument("--out", help="输出目录，默认 <kunai>/data/_outputs/fig4sci/scheme")
    p_sc.add_argument("--formats", default="png,pdf", help="导出格式，逗号分隔，默认 png,pdf")
    p_sc.add_argument("--dpi", type=int, default=600, help="位图分辨率，默认 600")
    p_sc.set_defaults(func=cmd_scheme)

    p_list = sub.add_parser("list", help="列出内置示例与脚本")
    p_list.add_argument("--json", action="store_true", help="输出 JSON")
    p_list.set_defaults(func=cmd_list)

    p_run = sub.add_parser("run", help="运行示例脚本并收集成图")
    p_run.add_argument("demo", help="示例名，可省略 figure_ 前缀，如 VIGIL 或 figure_VIGIL")
    p_run.add_argument("--script", action="append", help="只跑指定脚本，可重复")
    p_run.add_argument("--out", help="输出目录，默认 <kunai>/data/_outputs/fig4sci/<示例名>")
    p_run.add_argument("--in-place", action="store_true", help="直接在安装目录运行（开发调试用）")
    p_run.add_argument("--keep-workdir", action="store_true", help="保留临时工作区便于排查")
    p_run.add_argument("--timeout", type=int, default=600, help="单脚本超时秒数，默认 600")
    p_run.add_argument(
        "--strict-tex",
        action="store_true",
        help="严格保留 text.usetex=True（要求本机装有 LaTeX，否则脚本会失败）",
    )
    p_run.add_argument("--verbose", action="store_true", help="打印脚本标准输出")
    p_run.set_defaults(func=cmd_run)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    # parse_known_args：check / audit-pdf 用 REMAINDER 透传参数，
    # 但 argparse 会把紧跟子命令、形如 --self-test 的选项当成本层未知选项吞掉，
    # 这里把被吞的部分补回透传列表。
    args, extras = parser.parse_known_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    if extras:
        if isinstance(getattr(args, "args", None), list):
            args.args = list(args.args) + extras
        else:
            print(f"错误：无法识别的参数 {extras}", file=sys.stderr)
            return 2
    try:
        return int(args.func(args))
    except (FileNotFoundError, ValueError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2
    except subprocess.TimeoutExpired:
        print("错误：脚本执行超时，可用 --timeout 放宽", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
