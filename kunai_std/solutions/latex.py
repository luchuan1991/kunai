"""Local compilation and versioned storage of individual study manuscripts."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import zipfile
from pathlib import Path

from . import manuscript, study, workspace

_save = threading.Lock()
_compile = threading.Semaphore(2)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def load(pid, run, user_id):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", pid) or not re.fullmatch(r"[0-9]{1,25}", run):
        raise FileNotFoundError
    folder = workspace.STATE / pid / "study" / run
    report = json.loads((folder / "result.json").read_text(encoding="utf-8"))
    if report["pid"] != pid or report["run"] != run:
        raise FileNotFoundError
    return folder, report, folder / "manuscripts" / str(int(user_id))


def current(folder, report):
    path = folder / "draft.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    source = manuscript.generate(report)
    return dict(source=source, revision=digest(source))


def save(folder, report, source, previous):
    with _save:
        before = current(folder, report)
        revision = digest(source)
        if before["revision"] == revision:
            return before
        if before["revision"] != previous:
            raise ValueError("其他窗口已修改此稿。请先下载当前源码，再重新打开最新稿。")
        folder.mkdir(parents=True, exist_ok=True)
        draft = dict(source=source, revision=revision)
        workspace._write_json(folder / "draft.json", draft)
        return draft


def _program(name):
    found = shutil.which(name)
    if found:
        return found
    if name == "xelatex":
        if os.environ.get("KUNAI_XELATEX"):
            return os.environ["KUNAI_XELATEX"]
        drives = [Path(workspace.ROOT.anchor), Path("C:/")]
        for drive in drives:
            engines = sorted((drive / "texlive").glob("*/bin/windows/xelatex.exe"))
            if engines:
                return str(engines[-1])
    return None


# Browser compilation accepts the article template and a limited set of document commands.
_COMMANDS = set("""
begin end section subsection subsubsection paragraph textbf textit texttt emph footnote raggedright
underline textsc normalfont small footnotesize large Large LARGE huge tiny normalsize
rmfamily sffamily itshape bfseries color textcolor par pending label ref pageref cite bibitem
item centering caption resizebox linewidth textwidth textheight toprule midrule bottomrule hline
multicolumn textbackslash textasciitilde textasciicircum quad qquad noindent newline clearpage
newpage pagebreak medskip bigskip smallskip vspace hspace hfill vfill LaTeX TeX today
frac sqrt sum prod exp log ln sin cos max min lim int partial mathrm mathbf mathcal mathit
mathbb text operatorname left right big Big cdot times div pm mp leq geq le ge neq approx
sim propto infty in notin mid hat bar overline tilde dot vec alpha beta gamma delta epsilon
varepsilon theta kappa lambda mu nu xi pi rho sigma tau phi chi psi omega Delta Gamma
Theta Lambda Pi Sigma Phi Omega to rightarrow leftarrow ldots dots boxed nonumber
""".split())
_ENVS = set("""document abstract itemize enumerate description center quote quotation
figure table tabular thebibliography equation equation* align align* aligned displaymath
math cases matrix pmatrix bmatrix flushleft flushright""".split())


def _check(source):
    if not source.startswith(manuscript.PREAMBLE) or "^^" in source:
        raise ValueError("在线预览需要保留原模板导言区。自定义宏包可下载工程后在本地编译。")
    body = source[len(manuscript.PREAMBLE):]
    for i, line in enumerate(body.splitlines(), 1 + manuscript.PREAMBLE.count("\n")):
        stripped = re.sub(r"\\includegraphics(?:\[(?:width|height|keepaspectratio|[0-9.,=]|\\linewidth|\\textheight)*\])?"
                          r"\{(?:figure|validation)\.png\}", "", line)
        for cmd in re.findall(r"\\([A-Za-z]+|.)", stripped):
            if cmd not in _COMMANDS and cmd not in "\\%{}_$&#,;:! ()[]|":
                raise ValueError(f"第 {i} 行：在线预览不支持命令 \\{cmd}，可下载源码在本地编译。")
        for m in re.finditer(r"\\(?:begin|end)\b", stripped):
            env = re.match(r"\{([a-zA-Z*]+)\}", stripped[m.end():])
            if not env or env[1] not in _ENVS:
                raise ValueError(f"第 {i} 行：请检查 LaTeX 环境。")


def _run(args, folder):
    env = dict(os.environ, openin_any="p", openout_any="p", shell_escape="f")
    try:
        proc = subprocess.run(args, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=45,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired as exc:
        raise ValueError("编译超时，请检查 LaTeX 语法及图片。") from exc
    output = proc.stdout.decode("utf-8", errors="replace")
    if proc.returncode:
        lines = output.splitlines()
        error = next((i for i, line in enumerate(lines) if re.search(r"main\.tex:\d+:|^! ", line)), max(0, len(lines)-6))
        raise ValueError("\n".join(lines[error:error+5])[:600])
    return output


def build(run, report, folder, draft, render=True):
    source = draft["source"]
    revision = draft["revision"]
    _check(source)
    target = folder / revision[:24]
    engine = _program("xelatex")
    if not engine:
        raise ValueError("本机缺少 XeLaTeX。可通过 KUNAI_XELATEX 指定程序，或下载源码。")
    with _compile:
        if (target / "info.json").is_file():
            return json.loads((target / "info.json").read_text(encoding="utf-8"))
        folder.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            stage = Path(tmp) / "build"
            stage.mkdir()
            (stage / "main.tex").write_text(source, encoding="utf-8")
            original = digest(manuscript.generate(report))
            figure = folder.parent / "generated" / original[:24] / "figure.png"
            if figure.is_file():
                shutil.copyfile(figure, stage / "figure.png")
            else:
                table = manuscript.translated(report)
                # The plot interval switch uses the original column labels.
                if "Lower 95%" in table["columns"]:
                    table["columns"][2:4] = report["columns"][2:4]
                study._figure(table, stage / "figure.png")
            files = ["main.tex", "figure.png", "main.pdf"]
            if report.get("diagnostics"):
                shutil.copyfile(run / "validation.png", stage / "validation.png")
                files.append("validation.png")
            command = [engine, "-no-shell-escape", "-interaction=nonstopmode", "-file-line-error",
                       "-halt-on-error", "main.tex"]
            _run(command, stage)
            log = _run(command, stage)
            warnings = [line for line in log.splitlines() if "undefined" in line or "Overfull" in line
                        or "Missing character:" in line]
            converter = _program("pdftoppm") if render else None
            if converter:
                _run([converter, "-scale-to", "1450", "-png", "main.pdf", "page"], stage)
            pages = sorted(p.name for p in stage.glob("page-*.png"))
            pending = re.findall(r"\\pending\{([^{}]*)\}", source)
            checklist = ["# 投稿核对", report["title"], "本地示例 · 运行编号 " + report["run"], report["gap"],
                         *["- [ ] " + s for s in pending],
                         "- [ ] 核对期刊格式、字数、图片和补充材料",
                         "- [ ] 核对每条引用与原文，补足研究背景文献",
                         "- [ ] 核对作者批准、伦理与数据使用权限，确认所有示例已替换为正式研究结果"]
            (stage / "checklist.md").write_text("\n\n".join(checklist), encoding="utf-8")
            with zipfile.ZipFile(stage / "submission.zip", "w", zipfile.ZIP_DEFLATED) as bundle:
                for name in [*files, "checklist.md"]:
                    bundle.write(stage / name, name)
                for name in ("metrics.csv", "result.json"):
                    bundle.write(run / name, name)
            info = dict(revision=revision, pages=pages, warnings=warnings[:6])
            workspace._write_json(stage / "info.json", info)
            for name in ("main.aux", "main.log"):
                (stage / name).unlink(missing_ok=True)
            with _save:
                if not target.exists():
                    stage.rename(target)
                return json.loads((target / "info.json").read_text(encoding="utf-8"))

