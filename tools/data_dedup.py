"""data/ 去重：SHA256 完全相同的文件只留必要的那几份。

保留规则（按组，组 = 同一 SHA256）：
  * 被受跟踪代码引用的副本**全部保留**。改引用会改变界面上显示的示例文件名，
    属于另一类改动，不在这里做。
  * 组内没有任何副本被引用时，保留一份代表：优先不带「 (1)」后缀、不是 UUID 名、
    目录层级浅、文件名短的那份。
  * 其余副本**不删除**，移到 --backup 目录（保留相对路径），并写 moved.tsv，
    可用 --restore 原样放回。

依赖 data/MANIFEST.csv（tools/data_manifest.py 生成）。执行前会重新计算 SHA256，
清单过期（文件已变）的组整组跳过。

用法::

    python tools/data_dedup.py                          # 预览
    python tools/data_dedup.py --apply --backup DIR     # 执行
    python tools/data_dedup.py --restore DIR            # 还原
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import re
import shutil
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MANIFEST = DATA / "MANIFEST.csv"

DUP_SUFFIX = re.compile(r" \(\d+\)(?=\.[^.]+$)")
UUID_NAME = re.compile(r"^[0-9a-f]{32}\.", re.I)


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _rank(row: dict) -> tuple:
    name = row["path"].rsplit("/", 1)[-1]
    return (bool(DUP_SUFFIX.search(name)), bool(UUID_NAME.match(name)),
            row["path"].count("/"), len(name), row["path"])


#: 不参与去重的成对文件：名字本身表达了角色（训练/测试、不同标注来源），
#: 内容相同说明数据有问题，应当修数据，而不是删掉其中一份把问题藏起来。
SKIP_GLOBS = ("structured/*_SVM_train.csv", "structured/*_SVM_test.csv",
              "clinical/label_*.csv")


def _skipped(path: str) -> bool:
    from fnmatch import fnmatch
    return any(fnmatch(path, g) for g in SKIP_GLOBS)


def plan() -> list[dict]:
    """返回要移走的副本列表，每项带 keeper（保留的那份）。"""
    if not MANIFEST.is_file():
        sys.exit("缺 data/MANIFEST.csv：先运行 python tools/data_manifest.py")
    rows = list(csv.DictReader(MANIFEST.open(encoding="utf-8-sig")))
    groups: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        groups[r["sha256"]].append(r)
    moves = []
    for sha, g in groups.items():
        if len(g) < 2 or any(_skipped(r["path"]) for r in g):
            continue
        referenced = [r for r in g if int(r["ref_count"] or 0) > 0]
        keep = referenced or [min(g, key=_rank)]
        keeper = min(keep, key=_rank)["path"]
        kept = {r["path"] for r in keep}
        for r in g:
            if r["path"] not in kept:
                moves.append({"path": r["path"], "sha256": sha, "bytes": int(r["bytes"]),
                              "keeper": keeper})
    return sorted(moves, key=lambda m: m["path"])


def apply(moves: list[dict], backup: Path) -> int:
    backup.mkdir(parents=True, exist_ok=True)
    log = backup / "moved.tsv"
    done = skipped = 0
    with log.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        if f.tell() == 0:
            w.writerow(["path", "sha256", "bytes", "keeper"])
        for m in moves:
            src, keeper = DATA / m["path"], DATA / m["keeper"]
            # 两边都要现算一次：清单生成后文件可能被改过，不能凭旧哈希删
            if not (src.is_file() and keeper.is_file()
                    and _sha256(src) == m["sha256"] == _sha256(keeper)):
                print(f"  SKIP（文件已变或缺失）{m['path']}")
                skipped += 1
                continue
            dst = backup / m["path"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
            w.writerow([m["path"], m["sha256"], m["bytes"], m["keeper"]])
            done += 1
    print(f"已移走 {done} 个，跳过 {skipped} 个；记录 {log}")
    return 1 if skipped else 0


def restore(backup: Path) -> int:
    log = backup / "moved.tsv"
    if not log.is_file():
        sys.exit(f"找不到 {log}")
    back = conflict = 0
    for r in csv.DictReader(log.open(encoding="utf-8"), delimiter="\t"):
        src, dst = backup / r["path"], DATA / r["path"]
        if not src.is_file():
            continue
        if dst.exists():
            print(f"  CONFLICT 目标已存在，未覆盖：{r['path']}")
            conflict += 1
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        back += 1
    print(f"已还原 {back} 个，冲突 {conflict} 个")
    return 1 if conflict else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--backup", type=Path)
    ap.add_argument("--restore", type=Path)
    a = ap.parse_args()
    if a.restore:
        return restore(a.restore)
    moves = plan()
    mb = sum(m["bytes"] for m in moves) / 1e6
    print(f"可移走副本 {len(moves)} 个，共 {mb:.1f} MB")
    if not a.apply:
        for m in moves:
            print(f"  {m['path']}  ==  {m['keeper']}")
        return 0
    if not a.backup:
        sys.exit("--apply 需要 --backup DIR（副本移到那里，不删除）")
    return apply(moves, a.backup)


if __name__ == "__main__":
    raise SystemExit(main())
