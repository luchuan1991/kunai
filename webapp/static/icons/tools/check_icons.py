"""图标自检：读 out/ 与 manifest.json，按规范 §9 逐项检查，任一 FAIL 退出码 1。

用法：python webapp/static/icons/tools/check_icons.py
"""
from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out"
sys.path.insert(0, str(ROOT / "src"))

from _base import SAFE, SKINS, path_points, shape_points  # noqa: E402

NS = "{http://www.w3.org/2000/svg}"
NAME = re.compile(r"^[a-z][a-z0-9_]*\.svg$")


def el_points(e):
    tag = e.tag.replace(NS, "")
    a = e.attrib
    f = lambda k: float(a.get(k, 0))
    if tag == "circle":
        return shape_points({"k": "circle", "cx": f("cx"), "cy": f("cy"), "r": f("r")})
    if tag == "rect":
        return [(f("x"), f("y")), (f("x") + f("width"), f("y") + f("height"))]
    if tag == "line":
        return [(f("x1"), f("y1")), (f("x2"), f("y2"))]
    if tag == "path":
        return path_points(a["d"])
    return []


def check_file(p: Path, skin: str):
    fails = []
    raw = p.read_text(encoding="utf-8")
    if not NAME.match(p.name):
        fails.append("命名")
    if len(raw.encode("utf-8")) > 2048:
        fails.append("体积")
    if "<text" in raw:
        fails.append("文字")
    if re.search(r"linearGradient|radialGradient|filter|shadow", raw):
        fails.append("渐变/滤镜")
    hexes = re.findall(r"#[0-9A-Fa-f]{3,6}", raw)
    if hexes and skin != "tint":
        fails.append("颜色")
    root = ET.fromstring(raw)
    if root.get("viewBox") != "0 0 24 24":
        fails.append("viewBox")
    widths = set(re.findall(r'stroke-width="([\d.]+)"', raw))
    if not widths <= {"1.5", "2", "2.0"}:
        fails.append("线宽")
    pts = [q for e in root.iter() for q in el_points(e)]
    if pts:
        xs, ys = [q[0] for q in pts], [q[1] for q in pts]
        if min(xs) < SAFE[0] - 1e-6 or min(ys) < SAFE[0] - 1e-6 or max(xs) > SAFE[1] + 1e-6 or max(ys) > SAFE[1] + 1e-6:
            fails.append("安全区")
    n_el = sum(1 for e in root.iter() if e is not root)
    return fails, n_el


def main() -> int:
    man = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    ids = [ic["id"] for c in man["categories"] for ic in c["icons"]]
    bad, dens, total = [], {}, 0
    disk = {skin: {p.stem for p in (OUT / skin).glob("*.svg")} for skin in SKINS}
    for iid in ids:
        for skin in SKINS:
            p = OUT / skin / f"{iid}.svg"
            if not p.exists():
                bad.append((f"{skin}/{iid}", ["三 skin 齐套"]))
                continue
            total += 1
            fails, n = check_file(p, skin)
            if skin == "line":
                dens[iid] = n
            if fails:
                bad.append((f"{skin}/{iid}", fails))
    for skin in SKINS:
        extra = disk[skin] - set(ids)
        for x in sorted(extra):
            bad.append((f"{skin}/{x}", ["manifest 一致"]))

    print(f"检查 {total} 个文件（{len(ids)} 个 id × {len(SKINS)} skin）")
    if bad:
        for k, v in bad:
            print(f"  FAIL {k}: {', '.join(v)}")
    else:
        print("  全部 PASS")
    order = sorted(dens.items(), key=lambda kv: kv[1])
    print("最密：" + ", ".join(f"{k}({v})" for k, v in order[::-1][:5]))
    print("最疏：" + ", ".join(f"{k}({v})" for k, v in order[:5]))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
