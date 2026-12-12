"""功能盘点器：扫描原平台目录，生成"有哪些功能、各自去了哪"的账本（只读）。

为什么需要它
------------
一份"全部迁移"的承诺，必须能回答两个问题：**一份清单里到底有多少条**、**每条去了哪里**。
没有清单就只能凭印象说"都迁了"，这在家里做科研没问题，在医院交付会被当场问穿。

本脚本只做三件只读的事：

1. 组件库全部 ipynb → 功能名、调用的组件符号、符号出现频次（频次即迁移优先级）
2. 方案目录 → 每个方案的步骤序列、配置键、模态/任务类型推断
3. Web 控制台 → 前端契约里的接口路径、后端模块清单、加密覆盖比例

用法::

    python kunai_std/tools/feature_scan.py            # 扫描并写 docs/feature_inventory.json
    python kunai_std/tools/feature_scan.py --quiet    # 只写文件，不打印摘要
"""
from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

COMP_ROOT = Path(r"D:/OnekeyPlatform/onekey_comp")
WEB_ROOT = Path(r"D:/OnekeyPlatform/onekey_web")
OUT_JSON = Path(__file__).resolve().parent.parent / "docs" / "feature_inventory.json"

#: ``from onekey_algo.a.b import X, Y`` / ``import onekey_algo``
RE_FROM = re.compile(r"^\s*from\s+(onekey_algo[\w.]*)\s+import\s+([^\n#(]+)", re.M)
RE_IMPORT = re.compile(r"^\s*import\s+(onekey_algo[\w.]*)", re.M)
#: ``from utils.xxx import yyy``（开源版 zkey_algo 的别名）
RE_FROM_UTILS = re.compile(r"^\s*from\s+(utils[\w.]*)\s+import\s+([^\n#(]+)", re.M)
#: ``okds.ct`` / ``OnekeyDS.xxx``
RE_OKDS = re.compile(r"\b(?:okds|OnekeyDS)\.(\w+)")
#: ``onekey_show('传统组学任务')`` 里的字符串就是平台给用户看的功能名
RE_SHOW = re.compile(r"onekey_show\(\s*[rbu]*['\"]([^'\"]+)['\"]")
#: ``anyplot.cm.xxx`` 这类组件调用，用于识别绘图/建模族
RE_COMPONENT = re.compile(r"\bcomponents\.(\w+)\s+import\s+([^\n#(]+)")

#: 目录名关键词 → 任务类型（用于把 41 个方案归类，不靠人工逐个读）
TASK_KEYWORDS = (
    ("生存", "survival"), ("Survival", "survival"), ("Cox", "survival"),
    ("多分类", "multiclass"), ("回归", "regression"),
    ("融合", "fusion"), ("多模态", "fusion"),
    ("病理", "pathology"), ("生境", "habitat"),
    ("勾画", "segmentation"), ("配准", "registration"),
    ("文本", "nlp"), ("结构化", "tabular"),
    ("调参", "tune"), ("无监督", "unsupervised"),
    ("机制", "mechanism"), ("深度", "deep"),
    ("组学", "radiomics"),
)


def normalize_symbol(symbol: str) -> str:
    """把同一符号的长短两种写法并成一条。

    notebook 里 ``from onekey_algo.custom.components.comp1 import draw_matrix`` 与
    ``from components.comp1 import draw_matrix`` 指的是同一个函数，逐字统计会让账本虚高
    一倍。规则：``onekey_algo.custom.`` 前缀剥掉，``components.X`` 统一成 ``components.X``。
    """
    mod, _, name = symbol.partition(":")
    mod = mod.replace("onekey_algo.custom.", "").replace("onekey_algo.", "")
    if mod == "components" or mod.startswith("components."):
        pass
    elif mod.startswith("utils"):
        mod = mod
    return f"{mod}:{name}" if name else mod


def _read_text(path: Path) -> str:
    """统一按 utf-8 读；个别 ipynb 是 gbk 存出来的，退一步再试。"""
    for enc in ("utf-8", "utf-8-sig", "gbk"):
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def notebook_info(path: Path) -> dict:
    """一个 notebook 的功能画像：标题、代码单元数、onekey 符号、教程名。"""
    raw = _read_text(path)
    try:
        nb = json.loads(raw)
    except json.JSONDecodeError:
        return {"file": path.name, "broken": True}

    code_cells, title, marks = [], "", []
    for cell in nb.get("cells", []):
        src = "".join(cell.get("source", []))
        if cell.get("cell_type") == "code":
            code_cells.append(src)
        elif not title:
            for line in src.splitlines():
                if line.startswith("#"):
                    title = line.lstrip("# ").strip()
                    break
    code = "\n".join(code_cells)

    symbols: list[str] = []
    for mod, names in RE_FROM.findall(code):
        for name in names.split(","):
            name = name.split(" as ")[0].strip()
            if name:
                symbols.append(f"{mod}:{name}")
    for mod in RE_IMPORT.findall(code):
        symbols.append(f"{mod}:*")
    for mod, names in RE_FROM_UTILS.findall(code):
        for name in names.split(","):
            name = name.split(" as ")[0].strip()
            if name:
                symbols.append(f"{mod.replace('utils', 'utils', 1)}:{name}")
    for ds in RE_OKDS.findall(code):
        symbols.append(f"OnekeyDS.{ds}")
    for comp, names in RE_COMPONENT.findall(code):
        for name in names.split(","):
            name = name.split(" as ")[0].strip()
            if name:
                symbols.append(f"components.{comp}:{name}")
    marks = [m.strip() for m in RE_SHOW.findall(code) if m.strip()]

    return {
        "file": path.name,
        "title": title,
        "code_cells": len(code_cells),
        "show": marks,
        "symbols": sorted({normalize_symbol(s) for s in symbols}),
    }


def parse_yaml_flat(path: Path) -> dict:
    """只取顶层 ``key: value``，够用来读 onekey 的 config.yaml（不引 pyyaml）。"""
    out: dict[str, str] = {}
    for line in _read_text(path).splitlines():
        if not line or line.lstrip().startswith("#") or line.startswith((" ", "\t", "-")):
            continue
        if ":" in line:
            key, _, val = line.partition(":")
            out[key.strip()] = val.strip().strip("'\"")
    return out


def _step_key(name: str) -> tuple:
    """Step1.2 排在 Step1.1 后面、Step10 排在 Step9 后面。"""
    nums = re.findall(r"\d+", name)
    return tuple(int(n) for n in nums[:3]) if nums else (99,)


def scan_components() -> dict:
    """comp0–comp10：组件笔记本 + 配置。"""
    comps: dict[str, dict] = {}
    for sub in sorted(p for p in COMP_ROOT.iterdir() if p.is_dir()):
        if sub.name.startswith("comp9"):
            continue
        books = [notebook_info(p) for p in sorted(sub.rglob("*.ipynb"))]
        configs = [p.name for p in sub.glob("*.yaml")]
        comps[sub.name] = {
            "notebooks": [b for b in books if not b.get("broken")],
            "broken": [b["file"] for b in books if b.get("broken")],
            "configs": configs,
            "bat": [p.name for p in sub.glob("*.bat")],
        }
    return comps


def scan_solutions() -> list[dict]:
    """comp9-Solutions：每个 sol 目录 = 一条论文流水线。"""
    root = next(p for p in COMP_ROOT.iterdir() if p.name.startswith("comp9"))
    out = []
    for sol in sorted(p for p in root.iterdir() if p.is_dir()):
        steps = [
            notebook_info(p) for p in sorted(sol.rglob("*.ipynb"), key=lambda x: _step_key(x.name))
        ]
        steps = [s for s in steps if not s.get("broken") and "视频教程" not in s["file"]]
        cfg = parse_yaml_flat(sol / "config.yaml") if (sol / "config.yaml").exists() else {}
        ext = parse_yaml_flat(sol / "config_ext.yaml") if (sol / "config_ext.yaml").exists() else {}
        keywords = [tag for kw, tag in TASK_KEYWORDS if kw in sol.name]
        out.append({
            "sol": sol.name,
            "task_tags": sorted(set(keywords)),
            "step_count": len(steps),
            "steps": [{"file": s["file"], "title": s["title"], "cells": s["code_cells"]}
                      for s in steps],
            "config_keys": sorted(cfg),
            "config_ext_keys": sorted(ext),
            "custom_settings": [p.name for p in (sol / "custom_settings").glob("*.yaml")]
            if (sol / "custom_settings").exists() else [],
            "has_web_entry": "OnekeyWeb" in sol.name or "Web" in sol.name,
        })
    return out


def scan_web() -> dict:
    """onekey_web：加密现状 + 前端契约里的端点。"""
    py_files = sorted(WEB_ROOT.rglob("*.py"))
    encrypted = []
    plain = []
    for f in py_files:
        head = _read_text(f)[:200]
        (encrypted if "Pyarmor" in head else plain).append(str(f.relative_to(WEB_ROOT)).replace("\\", "/"))

    endpoints: set[str] = set()
    for js in (WEB_ROOT / "static" / "assets").glob("*.js"):
        text = _read_text(js)
        for m in re.findall(r'["\'](/(?:api|solutions?|tools?|tune|config|solution)[\w/]*?)["\']', text):
            endpoints.add(m)
        endpoints.update(re.findall(r'url:\s*"([^"]+)"', text))
    endpoints = {e for e in endpoints if e.startswith("/") and " " not in e}

    return {
        "python_files": len(py_files),
        "encrypted": encrypted,
        "plain": plain,
        "endpoints": sorted(endpoints),
        "controllers": [p.name for p in WEB_ROOT.glob("*Controller.py")],
        "dao": [p.name for p in (WEB_ROOT / "web" / "dao").glob("*.py")]
        if (WEB_ROOT / "web" / "dao").exists() else [],
        "enums": [p.stem for p in (WEB_ROOT / "web" / "enums").glob("*.py")]
        if (WEB_ROOT / "web" / "enums").exists() else [],
        "frontend_pages": sorted({
            m for js in (WEB_ROOT / "static" / "assets").glob("*.js")
            for m in re.findall(r'path:\s*"([\w\-/]{3,30})"', _read_text(js))
        }),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="原平台功能盘点：组件、方案、接口")
    ap.add_argument("--quiet", action="store_true", help="不打印摘要")
    args = ap.parse_args()

    comps = scan_components()
    sols = scan_solutions()
    web = scan_web()

    freq: Counter = Counter()
    where: dict[str, set] = defaultdict(set)
    for name, info in comps.items():
        for b in info["notebooks"]:
            for s in b["symbols"]:
                freq[s] += 1
                where[s].add(name)
    for sol in sols:
        for st in sol["steps"]:
            for s in st.get("symbols", []):
                freq[s] += 1
                where[s].add(sol["sol"])

    nb_total = sum(len(i["notebooks"]) for i in comps.values())
    payload = {
        "generated_from": {"comp": str(COMP_ROOT), "web": str(WEB_ROOT)},
        "summary": {
            "component_notebooks": nb_total,
            "component_groups": len(comps),
            "solutions": len(sols),
            "solution_steps": sum(s["step_count"] for s in sols),
            "symbols": len(freq),
            "web_endpoints": len(web["endpoints"]),
            "web_encrypted_py": len(web["encrypted"]),
            "web_plain_py": len(web["plain"]),
        },
        "components": comps,
        "solutions": sols,
        "web": web,
        "symbol_frequency": [
            {"symbol": s, "count": c, "in": sorted(where[s])} for s, c in freq.most_common()
        ],
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")

    if not args.quiet:
        s = payload["summary"]
        print(f"组件笔记本 {s['component_notebooks']} 个 / {s['component_groups']} 组")
        print(f"方案 {s['solutions']} 个，步骤 {s['solution_steps']} 个")
        print(f"组件符号 {s['symbols']} 个（去重后）")
        print(f"Web 端点 {s['web_endpoints']} 个；加密 py {s['web_encrypted_py']} / 明文 {s['web_plain_py']}")
        print(f"→ {OUT_JSON}")
        print("\n调用频次前 25：")
        for item in payload["symbol_frequency"][:25]:
            print(f"  {item['count']:4d}  {item['symbol']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
