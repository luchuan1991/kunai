"""把 ``scripts/stats_smoke.py`` 的结果拼成可翻阅的 HTML 画廊。

读 ``report.json`` + 每个 run 的 ``metrics.json``，输出 ``index.html``：
一条命令一张卡（状态 / 耗时 / 指标 / 表 / 图），图可点开放大。
"""
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

DEFAULT_OUT = Path(__file__).resolve().parents[1] / "_data" / "stats_smoke"

CSS = """
:root{--bg:#f6f8fb;--card:#fff;--line:#e4e9f2;--text:#1f2937;--muted:#6b7280;
--ok:#0f9d58;--fail:#d93025;--skip:#b26a00;--accent:#2563eb}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--text);
font:14px/1.6 -apple-system,"Segoe UI","Microsoft YaHei",sans-serif}
header{position:sticky;top:0;z-index:9;background:#fff;border-bottom:1px solid var(--line);
padding:14px 22px;display:flex;gap:18px;align-items:center;flex-wrap:wrap}
h1{font-size:17px;margin:0}
.stat{font-size:13px;color:var(--muted)}
.stat b{color:var(--text);font-size:15px}
.tabs{display:flex;gap:6px;margin-left:auto}
.tabs button{border:1px solid var(--line);background:#fff;border-radius:7px;padding:5px 11px;
font-size:13px;cursor:pointer;color:var(--muted)}
.tabs button.on{background:var(--accent);border-color:var(--accent);color:#fff}
main{padding:18px 22px 60px;display:grid;gap:16px;
grid-template-columns:repeat(auto-fill,minmax(430px,1fr))}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;
display:flex;flex-direction:column;gap:9px}
.head{display:flex;align-items:baseline;gap:9px;flex-wrap:wrap}
.head h2{font-size:15px;margin:0;font-family:ui-monospace,Consolas,monospace}
.badge{font-size:11.5px;padding:1px 7px;border-radius:99px;font-weight:600}
.b-ok{background:#e7f6ee;color:var(--ok)}
.b-fail{background:#fdecea;color:var(--fail)}
.b-skip{background:#fff4e5;color:var(--skip)}
.meta{font-size:12px;color:var(--muted)}
.entry{font-size:11.5px;color:#8b96a8;font-family:ui-monospace,Consolas,monospace;
word-break:break-all}
.metrics{display:grid;grid-template-columns:repeat(auto-fill,minmax(120px,1fr));gap:6px}
.kv{background:#f8fafc;border:1px solid #eef2f8;border-radius:7px;padding:5px 8px;font-size:12px}
.kv span{display:block;color:var(--muted);font-size:11px}
.kv b{font-weight:600}
.figs{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:8px}
.figs a{display:block;border:1px solid var(--line);border-radius:8px;overflow:hidden;background:#fff}
.figs img{width:100%;height:120px;object-fit:contain;display:block;background:#fff}
.tables{font-size:12px;color:var(--muted)}
.err{background:#fff5f5;border:1px solid #ffd7d7;border-radius:8px;padding:8px 10px;
font-size:12px;color:#8c2f2f;font-family:ui-monospace,Consolas,monospace;
white-space:pre-wrap;max-height:120px;overflow:auto}
.hidden{display:none}
"""

JS = """
const btns=document.querySelectorAll('.tabs button');
const cards=document.querySelectorAll('.card');
btns.forEach(b=>b.onclick=()=>{
  btns.forEach(x=>x.classList.remove('on')); b.classList.add('on');
  const f=b.dataset.f;
  cards.forEach(c=>{
    const s=c.dataset.s;
    const show = f==='all' || (f==='fig' && +c.dataset.n>0) || s===f;
    c.classList.toggle('hidden', !show);
  });
});
"""


def _load_metrics(run_dir: str) -> dict:
    if not run_dir:
        return {}
    p = Path(run_dir) / "metrics.json"
    try:
        blob = json.loads(p.read_text(encoding="utf-8"))
        return blob.get("metrics", {}) or {}
    except (OSError, json.JSONDecodeError):
        return {}


def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:.4g}"
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False)[:40]
    return str(v)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(DEFAULT_OUT), help="results 目录（含 report.json）")
    args = ap.parse_args()
    out = Path(args.out)

    rows = json.loads((out / "report.json").read_text(encoding="utf-8"))
    ok = sum(1 for r in rows if r["status"] == "OK")
    fail = sum(1 for r in rows if r["status"] == "FAIL")
    skip = sum(1 for r in rows if r["status"] == "SKIP")
    figs = sum(int(r.get("figures") or 0) for r in rows)
    tables = sum(int(r.get("tables") or 0) for r in rows)

    parts = [
        "<!DOCTYPE html><html lang='zh-CN'><head><meta charset='utf-8'>",
        "<title>临床统计全量验收</title>",
        f"<style>{CSS}</style></head><body>",
        "<header><h1>临床统计 · 全量验收</h1>",
        f"<div class='stat'>命令 <b>{len(rows)}</b></div>",
        f"<div class='stat'>通过 <b style='color:var(--ok)'>{ok}</b></div>",
        f"<div class='stat'>失败 <b style='color:var(--fail)'>{fail}</b></div>",
        f"<div class='stat'>跳过 <b style='color:var(--skip)'>{skip}</b></div>",
        f"<div class='stat'>图 <b>{figs}</b> · 表 <b>{tables}</b></div>",
        "<div class='tabs'><button class='on' data-f='all'>全部</button>"
        "<button data-f='fig'>有图</button>"
        "<button data-f='FAIL'>失败</button>"
        "<button data-f='SKIP'>跳过</button></div></header><main>",
    ]

    for r in rows:
        st = r["status"]
        cls = {"OK": "b-ok", "FAIL": "b-fail", "SKIP": "b-skip"}.get(st, "b-ok")
        label = {"OK": "通过", "FAIL": "失败", "SKIP": "跳过"}.get(st, st)
        met = _load_metrics(r.get("run_dir") or "")
        show = list(met.items())[:8]
        parts.append(f"<section class='card' data-s='{st}' data-n='{r.get('figures') or 0}'>")
        parts.append("<div class='head'>")
        parts.append(f"<h2>{html.escape(r['id'])}</h2>")
        parts.append(f"<span class='badge {cls}'>{label}</span>")
        parts.append(f"<span class='meta'>{r.get('sec') or 0:.1f}s · "
                     f"表 {r.get('tables') or 0} · 图 {r.get('figures') or 0} · "
                     f"指标 {r.get('metrics') or 0}</span>")
        parts.append("</div>")
        parts.append(f"<div class='entry'>{html.escape(r['entry'])}</div>")
        if show:
            parts.append("<div class='metrics'>")
            for k, v in show:
                parts.append(f"<div class='kv'><span>{html.escape(str(k))}</span>"
                             f"<b>{html.escape(_fmt(v))}</b></div>")
            parts.append("</div>")
        figs_list = r.get("fig_files") or []
        if figs_list:
            parts.append("<div class='figs'>")
            for f in figs_list:
                parts.append(f"<a href='figures/{html.escape(f)}' target='_blank'>"
                             f"<img src='figures/{html.escape(f)}' loading='lazy' "
                             f"alt='{html.escape(f)}'></a>")
            parts.append("</div>")
        if r.get("note"):
            parts.append(f"<div class='tables'>备注：{html.escape(str(r['note']))}</div>")
        if r.get("warn"):
            parts.append(f"<div class='tables'>告警：{html.escape(str(r['warn']))}</div>")
        if st == "FAIL" and r.get("error"):
            parts.append(f"<div class='err'>{html.escape(str(r['error']))}</div>")
        if st == "SKIP" and r.get("error"):
            parts.append(f"<div class='err'>环境缺失：{html.escape(str(r['error']))}</div>")
        parts.append("</section>")

    parts.append(f"</main><script>{JS}</script></body></html>")
    (out / "index.html").write_text("\n".join(parts), encoding="utf-8")
    print(f"写出 {out / 'index.html'}（{len(rows)} 条）")


if __name__ == "__main__":
    main()
