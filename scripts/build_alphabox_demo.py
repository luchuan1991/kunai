"""α 多样性展示图：把用户那份 xlsx 收成示例数据。

原始列：group / S.obs / S.chao1 / se.chao1 / S.ACE / se.ACE / Shannon / Simpson / Pielou / goods_coverage

只保留画图要用的列（se.* 两列丢掉——面板里没有它们，留着只会让预览挤）；
分组列改名为 Period，与平台原图的图例标题一致。Heip 不写进来，交给前端从
Shannon + S.obs 现算（(e^H − 1)/(S − 1)），这样示例也能走到「派生指标」这条分支。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "microbiome" / "α多样性展示图.xlsx"
OUT = ROOT / "webapp" / "static" / "tools" / "alphabox" / "demo_data.json"

KEEP = ["S.obs", "S.chao1", "S.ACE", "Shannon", "Simpson", "Pielou", "goods_coverage"]


def num(v):
    if v is None or v == "":
        return None
    try:
        return round(float(v), 6)
    except (TypeError, ValueError):
        return None


def main() -> int:
    if not SRC.exists():
        print("缺文件：" + str(SRC))
        return 1
    ws = openpyxl.load_workbook(SRC, data_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    head = [str(c).strip() if c is not None else "" for c in rows[0]]
    idx = {h: i for i, h in enumerate(head)}
    missing = [k for k in KEEP if k not in idx]
    if missing:
        print("缺列：" + "、".join(missing))
        return 1

    header = ["Period"] + KEEP
    body = []
    for r in rows[1:]:
        if r[0] is None or str(r[0]).strip() == "":
            continue
        body.append([str(r[0]).strip()] + [num(r[idx[k]]) for k in KEEP])

    payload = {"source": "data/microbiome/α多样性展示图.xlsx", "header": header, "rows": body}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    groups = {}
    for r in body:
        groups[r[0]] = groups.get(r[0], 0) + 1
    print("%d 行 / %d 组 %s / %d KB" % (len(body), len(groups), groups,
                                      round(OUT.stat().st_size / 1024)))
    print("列：", header)
    # 重复组提醒：逐列完全相同的组，检验 p 会恰好等于 1
    keys = []
    for g in groups:
        vals = [[r[i] for i, h in enumerate(header) if h != "Period"] for r in body if r[0] == g]
        keys.append((g, tuple(map(tuple, vals))))
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            if keys[i][1] == keys[j][1]:
                print("注意：%s 与 %s 的 %d 个指标逐值完全相同" % (keys[i][0], keys[j][0], len(header) - 1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
