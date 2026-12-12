#!/usr/bin/env python3
"""
Compile a LaTeX project locally with latexmk (LuaLaTeX by default).
Usage: python3 compile.py <work_dir> <main_tex> <output_pdf_path>

Modified by ClawsGO Science (2026-10-09): compiles locally with latexmk instead of
posting the whole project to a remote compile service; the preflight fixes are unchanged,
except that the "already defined" fix now also matches the braced newcommand form.

main_tex: path relative to work_dir (e.g. ms.tex), or absolute path to the main file.
output_pdf_path: full path for the output PDF; if an existing directory is passed, write <main_basename>.pdf there.
"""
import os
import re
import shutil
import subprocess
import sys


_BIBLATEX_RE = re.compile(r"\\(?:usepackage(?:\[[^\]]*\])?\{biblatex\}|addbibresource\{)")
_BIBTEX_CMD_RE = re.compile(r"(?P<indent>^[ \t]*)\\bibliography\s*\{(?P<names>[^}]+)\}", re.MULTILINE)
_THEBIB_RE = re.compile(r"\\begin\{thebibliography\}")
_BBL_INPUT_RE = re.compile(r"\\(?:input|include)\s*\{[^}]+\.bbl\}")
_CMD_ALREADY_DEFINED_RE = re.compile(r"LaTeX Error: Command \\([A-Za-z@]+) already defined")
_CMD_ALREADY_DEFINED_WITH_PATH_RE = re.compile(
    r"^\./(?P<path>[^:\n]+):(?P<lineno>\d+):\s+LaTeX Error: Command \\(?P<cmd>[A-Za-z@]+) already defined",
    re.MULTILINE,
)
_BEGIN_DOCUMENT_RE = re.compile(r"\\begin\{document\}")
_CJK_RE = re.compile(r"[\u3400-\u9fff]")
_UNRESOLVED_CITE_MARKERS = ("[?", "?]")
_UNRESOLVED_REF_MARKERS = ("??",)
_SOURCE_TEXT_EXTS = {
    ".tex",
    ".sty",
    ".cls",
    ".bst",
    ".bib",
    ".bbx",
    ".cbx",
    ".cfg",
}
_INLINED_BBL_MARKER = "% arxiv-translator: inlined prebuilt .bbl"
_AUTO_CJK_PREAMBLE = "\n".join(
    (
        r"\usepackage{fontspec}",
        r"\usepackage{luatexja}",
        r"\usepackage{luatexja-fontspec}",
        r"\setmainjfont{Noto Serif CJK SC}[%"
        "\n"
        r"  BoldFont=Noto Serif CJK SC,AutoFakeBold=2,%"
        "\n"
        r"  ItalicFont=Noto Serif CJK SC,ItalicFeatures={FakeSlant=0.2},%"
        "\n"
        r"  BoldItalicFont=Noto Serif CJK SC,BoldItalicFeatures={FakeSlant=0.2}%"
        "\n"
        r"]",
        r"\setsansjfont{Noto Sans CJK SC}[%"
        "\n"
        r"  BoldFont=Noto Sans CJK SC,AutoFakeBold=2,%"
        "\n"
        r"  ItalicFont=Noto Sans CJK SC,ItalicFeatures={FakeSlant=0.2},%"
        "\n"
        r"  BoldItalicFont=Noto Sans CJK SC,BoldItalicFeatures={FakeSlant=0.2}%"
        "\n"
        r"]",
        r"\IfFontExistsTF{Iosevka}{\setmonofont{Iosevka}}{}",
        r"\setmonojfont{Noto Sans Mono CJK SC}[%"
        "\n"
        r"  BoldFont=Noto Sans Mono CJK SC,AutoFakeBold=2%"
        "\n"
        r"]",
        "",
    )
)


def _read_text(path):
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read()


def _norm_relpath(path, root):
    rel = os.path.relpath(path, root)
    rel = os.path.normpath(rel)
    if os.name == "nt":
        rel = rel.replace("\\", "/")
    return rel


def _iter_project_files(work_dir):
    for root, _, files in os.walk(work_dir):
        for fname in files:
            abs_path = os.path.join(root, fname)
            yield abs_path, _norm_relpath(abs_path, work_dir)


def _collect_source_texts(work_dir):
    texts = {}
    for abs_path, rel in _iter_project_files(work_dir):
        if os.path.splitext(rel)[1].lower() not in _SOURCE_TEXT_EXTS:
            continue
        try:
            texts[rel] = _read_text(abs_path)
        except OSError:
            continue
    return texts


def _main_tex_relative(work_dir, main_tex):
    work_dir = os.path.abspath(work_dir)
    if os.path.isabs(main_tex):
        main_abs = os.path.abspath(main_tex)
    else:
        main_abs = os.path.abspath(os.path.join(work_dir, main_tex))
    try:
        rel = os.path.relpath(main_abs, work_dir)
    except ValueError:
        rel = main_tex
    if rel.startswith("..") or os.path.isabs(rel):
        print(
            "Error: main file must be inside work_dir.\n"
            f"  work_dir={work_dir}\n"
            f"  main_tex={main_tex} -> {main_abs}",
            file=sys.stderr,
        )
        sys.exit(1)
    rel = os.path.normpath(rel)
    if os.name == "nt":
        rel = rel.replace("\\", "/")
    return work_dir, rel


def _resolve_output_pdf(output_path, main_tex_rel):
    output_path = os.path.expanduser(output_path)
    if output_path.endswith(os.sep) or (os.path.exists(output_path) and os.path.isdir(output_path)):
        base = os.path.splitext(os.path.basename(main_tex_rel))[0] + ".pdf"
        return os.path.join(output_path.rstrip(os.sep), base)
    parent = os.path.dirname(os.path.abspath(output_path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    return output_path


def _find_prebuilt_bbl(work_dir, main_rel, bibliography_names=None):
    bibliography_names = bibliography_names or []
    wanted_stems = []
    for raw in bibliography_names:
        stem = os.path.splitext(os.path.basename(raw.strip()))[0].lower()
        if stem:
            wanted_stems.append(stem)
    main_stem = os.path.splitext(os.path.basename(main_rel))[0].lower()
    bbl_files = []
    for _, rel in _iter_project_files(work_dir):
        if rel.lower().endswith(".bbl"):
            bbl_files.append(rel)
    if not bbl_files:
        return None
    for wanted in wanted_stems:
        for rel in bbl_files:
            if os.path.splitext(os.path.basename(rel))[0].lower() == wanted:
                return rel
    for rel in bbl_files:
        if os.path.splitext(os.path.basename(rel))[0].lower() == main_stem:
            return rel
    if len(bbl_files) == 1:
        return bbl_files[0]
    return None


def _split_bibliography_names(raw):
    return [name.strip() for name in raw.split(",") if name.strip()]


def _inline_prebuilt_bbl(work_dir, main_rel):
    """Inline a shipped .bbl at \bibliography{...} so the build does not depend on BibTeX."""
    source_texts = _collect_source_texts(work_dir)
    tex_blob = "\n".join(text for rel, text in source_texts.items() if rel.lower().endswith(".tex"))

    if _BIBLATEX_RE.search(tex_blob):
        return False
    if _THEBIB_RE.search(tex_blob) or _BBL_INPUT_RE.search(tex_blob) or _INLINED_BBL_MARKER in tex_blob:
        return False

    changed = False
    for rel, text in source_texts.items():
        if not rel.lower().endswith(".tex"):
            continue

        def _replace(match):
            nonlocal changed
            names = _split_bibliography_names(match.group("names"))
            bbl_rel = _find_prebuilt_bbl(work_dir, main_rel, names)
            if not bbl_rel:
                return match.group(0)
            try:
                bbl_text = _read_text(os.path.join(work_dir, bbl_rel)).strip()
            except OSError:
                return match.group(0)
            changed = True
            indent = match.group("indent") or ""
            return (
                f"{indent}{_INLINED_BBL_MARKER}: {bbl_rel}\n"
                f"{indent}% {match.group(0).lstrip()}\n"
                f"{bbl_text}\n"
                f"{indent}% arxiv-translator: end inlined prebuilt .bbl"
            )

        new_text, n = _BIBTEX_CMD_RE.subn(_replace, text, count=1)
        if n and new_text != text:
            with open(os.path.join(work_dir, rel), "w", encoding="utf-8") as f:
                f.write(new_text)
            return True

    return changed


def _detect_compiler(work_dir, main_rel):
    main_text = _read_text(os.path.join(work_dir, main_rel))

    # Prefer a compiler that matches the CJK stack used in the document.
    # This avoids subtle incompatibilities and also reduces macro conflicts.
    if "\\usepackage{xeCJK}" in main_text or "\\setCJKmainfont" in main_text:
        return "xelatex"
    if "\\usepackage{luatexja}" in main_text or "\\usepackage{luatexja-fontspec}" in main_text or "\\setmainjfont" in main_text:
        return "lualatex"

    # Default for this skill: lualatex (works well with fontspec and many arXiv sources).
    return "lualatex"


def _map_log_path_to_local(log_path, main_rel):
    # latexmk -cd compiles from the main file's directory; -file-line-error paths are relative to it
    return os.path.normpath(os.path.join(os.path.dirname(main_rel), log_path))


def _patch_file_replace(path, pattern, repl, count=1):
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()
    except OSError:
        return False
    new_text, n = re.subn(pattern, repl, text, count=count, flags=re.MULTILINE)
    if n <= 0:
        return False
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new_text)
    except OSError:
        return False
    return True


def _project_contains_cjk(work_dir):
    for rel, text in _collect_source_texts(work_dir).items():
        if rel.lower().endswith(".tex") and _CJK_RE.search(text):
            return True
    return False


def _ensure_cjk_support(work_dir, main_rel):
    path = os.path.join(work_dir, main_rel)
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()
    except OSError:
        return False

    if not _project_contains_cjk(work_dir):
        return False

    # Respect an existing CJK/Unicode stack if the paper already has one.
    if any(
        tok in text
        for tok in (
            "\\usepackage{luatexja}",
            "\\usepackage{luatexja-fontspec}",
            "\\usepackage{xeCJK}",
            "\\usepackage{ctex}",
            "\\setmainjfont{",
            "\\setCJKmainfont{",
        )
    ):
        return False

    if not _BEGIN_DOCUMENT_RE.search(text):
        return False

    preamble = _AUTO_CJK_PREAMBLE
    if "\\usepackage{fontspec}" in text:
        preamble = preamble.replace("\\usepackage{fontspec}\n", "", 1)

    new_text, n = _BEGIN_DOCUMENT_RE.subn(lambda _: preamble + r"\begin{document}", text, count=1)
    if n <= 0:
        return False

    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new_text)
    except OSError:
        return False

    return True


def _preflight_comment_inputenc_fontenc(work_dir, main_rel):
    # When using XeLaTeX/LuaLaTeX stacks (fontspec / xeCJK / luatexja),
    # inputenc/fontenc frequently cause compilation issues.
    path = os.path.join(work_dir, main_rel)
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            text = f.read()
    except OSError:
        return False

    uses_unicode_stack = any(
        tok in text
        for tok in (
            "\\usepackage{fontspec}",
            "\\usepackage{xeCJK}",
            "\\usepackage{luatexja}",
            "\\usepackage{ctex}",
        )
    )
    if not uses_unicode_stack:
        return False

    changed = False
    # Comment only if the line is not already commented out.
    def _comment_line(m):
        indent = m.group("indent") or ""
        line = m.group(0)
        # Keep indentation, comment the rest of the line.
        return indent + "% " + line[len(indent) :]

    for pat in (
        r"^(?P<indent>\s*)\\usepackage\[[^\]]*\]\{inputenc\}.*$",
        r"^(?P<indent>\s*)\\usepackage\[[^\]]*\]\{fontenc\}.*$",
    ):
        if re.search(pat, text, flags=re.MULTILINE):
            text = re.sub(pat, _comment_line, text, count=1, flags=re.MULTILINE)
            changed = True

    if changed:
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        except OSError:
            return False
    return changed


def _fix_command_already_defined(work_dir, rel_path, cmd):
    # Prefer \renewcommand so the paper's intended macro definition wins.
    # This is safer than \providecommand for math macros commonly redefined in arXiv sources.
    abs_path = os.path.join(work_dir, rel_path)
    try:
        with open(abs_path, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
    except OSError:
        return False

    cmd_esc = re.escape(cmd)
    pat1 = re.compile(rf"^\s*\\newcommand\*?\s*\\{cmd_esc}\b")
    pat2 = re.compile(rf"^\s*\\newcommand\*?\s*\{{\\{cmd_esc}\}}")

    changed = False
    for i, line in enumerate(lines):
        if pat1.search(line) or pat2.search(line):
            # Replace only the defining primitive; keep the rest (args/body) intact.
            lines[i] = re.sub(r"\\newcommand\*?", r"\\renewcommand", line, count=1)
            changed = True
            break

    if not changed:
        return False

    try:
        with open(abs_path, "w", encoding="utf-8") as f:
            f.writelines(lines)
    except OSError:
        return False

    return True


def _extract_pdf_text(pdf_path):
    # Best-effort; used only for unresolved markers detection.
    try:
        import pypdf  # type: ignore
    except Exception:
        return None

    try:
        reader = pypdf.PdfReader(pdf_path)
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except Exception:
        return None


def _has_unresolved_markers(pdf_path):
    text = _extract_pdf_text(pdf_path)
    if not text:
        return False
    return any(m in text for m in _UNRESOLVED_CITE_MARKERS) or any(m in text for m in _UNRESOLVED_REF_MARKERS)


def _try_fix_from_logs(work_dir, main_rel, logs_text):
    # Returns True if any fix was applied.
    applied = False

    # Fix common macro redefinition errors (e.g. luatexja defines \mc).
    m = _CMD_ALREADY_DEFINED_WITH_PATH_RE.search(logs_text)
    if m:
        rel = _map_log_path_to_local(m.group("path"), main_rel)
        cmd = m.group("cmd")
        if _fix_command_already_defined(work_dir, rel, cmd):
            applied = True

    # Fallback: if we didn't get a path, try to extract command name and patch main.
    if not applied:
        m2 = _CMD_ALREADY_DEFINED_RE.search(logs_text)
        if m2:
            cmd = m2.group(1)
            if _fix_command_already_defined(work_dir, main_rel, cmd):
                applied = True

    return applied


def _run_latexmk(work_dir, main_rel, compiler):
    """Compile locally with latexmk from the main file's directory. Returns (ok, pdf_path, log_text)."""
    main_dir = os.path.join(work_dir, os.path.dirname(main_rel))
    main_base = os.path.basename(main_rel)
    stem = os.path.splitext(main_base)[0]
    cmd = ["latexmk", "-" + compiler, "-interaction=nonstopmode", "-halt-on-error", "-file-line-error", main_base]
    try:
        proc = subprocess.run(cmd, cwd=main_dir, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=540)
    except subprocess.TimeoutExpired:
        return False, None, "latexmk timed out after 540 s"
    try:
        log_text = _read_text(os.path.join(main_dir, stem + ".log"))
    except OSError:
        log_text = proc.stdout.decode("utf-8", errors="replace")
    pdf_path = os.path.join(main_dir, stem + ".pdf")
    return proc.returncode == 0 and os.path.exists(pdf_path), pdf_path, log_text


def compile_local(work_dir, main_tex, output_path):
    if not shutil.which("latexmk"):
        print(
            "Error: latexmk not found. Install a TeX distribution with LuaLaTeX and latexmk "
            "(TeX Live or MacTeX), or run on a ClawsGO cloud host, where both are installed.",
            file=sys.stderr,
        )
        sys.exit(1)
    work_dir, main_rel = _main_tex_relative(work_dir, main_tex)
    output_path = _resolve_output_pdf(output_path, main_rel)
    compiler = _detect_compiler(work_dir, main_rel)

    max_attempts = 3  # 1 initial + up to 2 auto-fix retries
    for attempt in range(1, max_attempts + 1):
        _inline_prebuilt_bbl(work_dir, main_rel)
        _ensure_cjk_support(work_dir, main_rel)
        # Preflight source tweaks that are almost always needed for Unicode stacks.
        _preflight_comment_inputenc_fontenc(work_dir, main_rel)
        ok, pdf_path, logs_text = _run_latexmk(work_dir, main_rel, compiler)

        if ok:
            shutil.copyfile(pdf_path, output_path)
            # latexmk already reran to convergence, so another pass will not resolve these.
            if _has_unresolved_markers(output_path):
                print("Compilation failed: PDF contains unresolved markers (e.g. '??' or '[?]').", file=sys.stderr)
                print(f"PDF kept for inspection: {os.path.abspath(output_path)}", file=sys.stderr)
                sys.exit(1)
            print(f"✅ Wrote PDF: {os.path.abspath(output_path)}")
            return True

        if attempt < max_attempts and logs_text and _try_fix_from_logs(work_dir, main_rel, logs_text):
            # retry after applying fix
            continue

        print("Compilation failed (attempt %d/%d)." % (attempt, max_attempts), file=sys.stderr)
        if logs_text:
            print("\n--- compiler log (truncated) ---", file=sys.stderr)
            print(logs_text[-8000:], file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print(
            "Usage: python3 compile.py <work_dir> <main_tex> <output_pdf_path>",
            file=sys.stderr,
        )
        sys.exit(2)
    compile_local(sys.argv[1], sys.argv[2], sys.argv[3])
