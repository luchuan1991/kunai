"""KEGG 通路富集（代谢物）：本地快照 + 超几何检验 + BH 校正。

为什么用本地快照而不是每次现查 KEGG：
  1) rest.kegg.jp 对连续请求限制严格，一次富集要 190 次请求会被掐；
  2) 用户机器不一定能连外网，但富集本身是纯统计，不该依赖网络。
快照由 scripts/build_kegg_background.py 生成，内容：map 号 → 通路名 + 化合物清单，
外加各物种的通路可用性（只存通路号，不存基因）。

口径：
  - 背景集 = 所有 map 通路包含的化合物并集（不含三大总览图 map01100/01110/01120，
    它们覆盖全代谢，放进来会把所有通路的显著性稀释成一样）；
  - 富集用 KEGG 参考图（map），与物种无关：代谢通路在物种间高度保守，
    物种只用来筛"这张图在该物种里是否存在"；
  - RichFactor = 命中数 / 该通路化合物数；p 值由超几何分布右尾给出。
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

SNAPSHOT = Path(__file__).resolve().parent / "data" / "kegg_compounds.json"
CPD_RE = re.compile(r"^C\d{5}$")

# 三大总览图：化合物数 1000–3000，属于"代谢通路"这类汇总图，不做富集
MEGA_MAPS = {"map01100", "map01110", "map01120"}

_cache: dict = {"data": None, "mtime": 0.0}


def load_snapshot() -> dict:
    """读快照，按 mtime 做一次内存缓存（重建快照后不用重启服务）。"""
    if not SNAPSHOT.exists():
        raise FileNotFoundError("KEGG 背景快照不存在：" + str(SNAPSHOT)
                                + "。先运行 scripts/build_kegg_background.py")
    mt = SNAPSHOT.stat().st_mtime
    if _cache["data"] is None or _cache["mtime"] != mt:
        _cache["data"] = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        _cache["mtime"] = mt
    return _cache["data"]


def info() -> dict:
    """前端启动时调用：告诉它背景库是否就绪、覆盖多少通路/化合物。"""
    try:
        data = load_snapshot()
    except FileNotFoundError as e:
        return {"ready": False, "message": str(e)}
    maps = data.get("maps", {})
    universe = set()
    for m in maps.values():
        universe.update(m.get("compounds", []))
    return {
        "ready": True,
        "built": data.get("built"),
        "source": data.get("source", "KEGG REST (rest.kegg.jp)"),
        "maps": len(maps),
        "compounds": len(universe),
        "organisms": sorted((data.get("organisms") or {}).keys()),
        "mapsByOrganism": {k: len(v) for k, v in (data.get("organisms") or {}).items()},
    }


def _lcomb(n: int, k: int) -> float:
    if k < 0 or k > n:
        return -math.inf
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def hyper_sf(k: int, N: int, M: int, n: int) -> float:
    """超几何右尾 P(X >= k)：N 背景总数、M 通路内总数、n 输入总数、k 命中数。

    直接求和而不走 scipy：N 通常几千、n 几十，循环几十次就到头，
    用 lgamma 算组合数可以避开 C(3000,40) 的溢出。
    """
    if k <= 0:
        return 1.0
    kmax = min(n, M)
    if k > kmax:
        return 1.0
    total = 0.0
    denom = _lcomb(N, n)
    for x in range(k, kmax + 1):
        total += math.exp(_lcomb(M, x) + _lcomb(N - M, n - x) - denom)
    return max(0.0, min(1.0, total))


def bh_adjust(pvals: list[float]) -> list[float]:
    """Benjamini–Hochberg。返回与输入同序的 q 值。

    q_(k) = min_{j>=k} ( m / j * p_(j) )，k 为升序排名；从最大 p 往回推可保证单调。
    """
    m = len(pvals)
    if not m:
        return []
    order = sorted(range(m), key=lambda i: pvals[i])
    q = [0.0] * m
    prev = 1.0
    for rank in range(m, 0, -1):
        i = order[rank - 1]
        val = pvals[i] * m / rank
        if val < prev:
            prev = val
        q[i] = min(1.0, prev)
    return q


def parse_ids(raw) -> tuple[list[str], list[str]]:
    """接受 C00031 / cpd:C00031 / c00031 / 带空白的写法，返回 (合法, 非法)。"""
    ok, bad = [], []
    for item in raw:
        s = str(item).strip().upper()
        s = s.replace("CPD:", "").strip()
        if CPD_RE.match(s):
            ok.append(s)
        elif s:
            bad.append(str(item).strip())
    return ok, bad


def enrich(ids, organism: str = "hsa", min_size: int = 5, max_size: int = 800) -> dict:
    """对一组 KEGG 化合物 ID 做通路富集。返回按 p 升序的结果表。"""
    data = load_snapshot()
    maps: dict = data.get("maps", {})
    orgs: dict = data.get("organisms") or {}

    valid, invalid = parse_ids(ids)
    valid = list(dict.fromkeys(valid))
    if not valid:
        raise ValueError("没有合法的 KEGG 化合物 ID（应形如 C00031）")

    # 该物种有哪些通路（只影响"是否展示"，不影响统计）
    org_set = set(orgs.get(organism) or [])
    filter_org = bool(org_set)

    universe = set()
    for mid, m in maps.items():
        if mid in MEGA_MAPS:
            continue
        universe.update(m.get("compounds", []))
    N = len(universe)

    query = set(valid) & universe
    unknown = sorted(set(valid) - universe)
    n = len(query)
    if n == 0:
        raise ValueError("输入的化合物都不在 KEGG 通路背景里，检查 ID 是否为 C 开头的化合物编号")

    rows = []
    for mid, m in maps.items():
        if mid in MEGA_MAPS:
            continue
        # 物种清单里存的是 hsa00010 这种号，参考图是 map00010，要换号比对
        org_id = organism + mid[3:]
        if filter_org and org_id not in org_set:
            continue
        comps = m.get("compounds", [])
        M = len(comps)
        if M < min_size or M > max_size:
            continue
        hits = sorted(query & set(comps))
        k = len(hits)
        if k < 1:
            continue
        rows.append({
            "id": mid,
            "id_org": org_id,
            "name": m.get("name", mid),
            "hits": k,
            "size": M,
            "richFactor": k / M if M else 0.0,
            "p": hyper_sf(k, N, M, n),
            "compounds": hits,
        })

    q = bh_adjust([r["p"] for r in rows])
    for r, qv in zip(rows, q):
        r["padj"] = qv
    rows.sort(key=lambda r: (r["p"], -r["hits"]))

    return {
        "organism": organism,
        "background": {"compounds": N, "pathways": len(rows), "maps": len(maps)},
        "input": {"total": len(valid), "mapped": n, "unknown": unknown[:20],
                  "unknownCount": len(unknown)},
        "rows": rows,
    }


def demo_ids(limit: int = 40) -> dict:
    """从快照里取几条代谢通路的化合物拼一份示例输入（含 log2FC）。

    选的是糖酵解 / TCA / 胆汁酸这几条经典通路，差异方向人为给定，
    只用于把图跑出来看效果，不代表任何真实实验。
    """
    data = load_snapshot()
    maps = data.get("maps", {})
    picks = []
    for mid in ("map00010", "map00020", "map00120"):
        comps = maps.get(mid, {}).get("compounds", [])[:14]
        picks.extend((c, mid) for c in comps)
    picks = picks[:limit]
    # 固定伪随机：不用 random，保证每次打开示例一致
    rows = []
    for i, (cpd, mid) in enumerate(picks):
        fc = round(((i * 37) % 11 - 5) * 0.42, 3)
        rows.append({"id": cpd, "log2FC": fc, "from": mid})
    return {"rows": rows}
