"""一键重生成全部图标：src/cat_*.py → out/{line,tint,bold}/{id}.svg + manifest.json

用法：python webapp/static/icons/tools/build_icons.py
零依赖，只用标准库。每个图标写盘前先过 assert_geometry()。
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
OUT = ROOT / "out"
sys.path.insert(0, str(SRC))

from _base import CATS, SKINS, assert_geometry, render  # noqa: E402

LIMIT = 2048


def load_icons():
    icons = {}
    for f in sorted(SRC.glob("cat_*.py")):
        spec = importlib.util.spec_from_file_location(f.stem, f)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        for iid, ic in mod.ICONS.items():
            if iid in icons:
                raise SystemExit(f"id 重复：{iid}（{f.name}）")
            if ic["cat"] not in CATS:
                raise SystemExit(f"{iid} 的分类 {ic['cat']} 不在 CATS 里")
            icons[iid] = ic
    return icons


def write_preview(icons, cats):
    """把三套 skin 的 SVG 内联进 preview.html：双击即可打开，不依赖服务、不 fetch 文件。
    模板 preview.tpl.html 里的 /*DATA*/ 占位被替换成一段 JSON。"""
    tpl = (ROOT / "tools" / "preview.tpl.html").read_text(encoding="utf-8")
    data = {"categories": cats, "svg": {
        iid: {skin: render(ic, skin).split("\n", 1)[1].strip() for skin in SKINS}
        for iid, ic in icons.items()}}
    html = tpl.replace("/*DATA*/null", json.dumps(data, ensure_ascii=False))
    (ROOT / "tools" / "preview.html").write_text(html, encoding="utf-8", newline="\n")


def main() -> int:
    icons = load_icons()
    for skin in SKINS:
        (OUT / skin).mkdir(parents=True, exist_ok=True)
    sizes, over = {}, []
    for iid, ic in icons.items():
        assert_geometry(iid, ic)
        for skin in SKINS:
            svg = render(ic, skin)
            p = OUT / skin / f"{iid}.svg"
            p.write_text(svg, encoding="utf-8", newline="\n")
            n = len(svg.encode("utf-8"))
            sizes[f"{skin}/{iid}"] = n
            if n > LIMIT:
                over.append((f"{skin}/{iid}", n))

    cats = []
    for cid, (zh, color) in CATS.items():
        items = [{"id": iid, "name": ic["names"]["zh"], "en": ic["names"]["en"], "kw": ic["kw"]}
                 for iid, ic in icons.items() if ic["cat"] == cid]
        if items:
            cats.append({"id": cid, "name": zh, "color": color, "icons": items})
    (ROOT / "manifest.json").write_text(
        json.dumps({"version": 1, "categories": cats}, ensure_ascii=False, indent=1),
        encoding="utf-8", newline="\n")

    write_preview(icons, cats)

    print(f"总数 {len(icons)} 个 × {len(SKINS)} skin")
    for c in cats:
        print(f"  {c['id']:<10}{c['name']:<10}{len(c['icons'])}")
    big = max(sizes.items(), key=lambda kv: kv[1])
    print(f"最大文件 {big[0]} {big[1]} B")
    print("超标：" + (", ".join(f"{k} {v} B" for k, v in over) if over else "无"))
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main())
