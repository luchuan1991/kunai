"""批量跑测：对指定 scope 的方案逐个执行 data/train/eval/infer，输出 CSV 报告。"""
import argparse
import csv
import os
import re
import subprocess
import sys

HERE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "solutions")  # 指向 solutions/ 目录
PY = sys.executable

TORCH_PAT = re.compile(r"(import|from)\s+(torch|monai)\b")
ML_PAT = re.compile(r"(import|from)\s+(zkey_algo|sklearn|scipy|lifelines|xgboost|lightgbm|shap|radiomics|SimpleITK|pydicom|networkx|statsmodels|transformers|nibabel|seaborn|pandas)\b")


def classify(d):
    has_torch = has_ml = False
    for root, _d, files in os.walk(d):
        for f in files:
            if not f.endswith(".py"):
                continue
            try:
                t = open(os.path.join(root, f), encoding="utf-8", errors="ignore").read()
            except Exception:
                continue
            if TORCH_PAT.search(t):
                has_torch = True
            if ML_PAT.search(t):
                has_ml = True
    return "gpu" if has_torch else ("cpu" if has_ml else "light")


def modes_of(d):
    mp = os.path.join(d, "main.py")
    if not os.path.exists(mp):
        return []
    t = open(mp, encoding="utf-8", errors="ignore").read()
    modes = [m for m in ["data", "train", "eval", "infer"] if ('"' + m + '"') in t or ("'" + m + "'") in t]
    return modes or ["all"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scope", choices=["all", "light", "cpu", "gpu"], default="light")
    ap.add_argument("--lo", type=int, default=1)
    ap.add_argument("--hi", type=int, default=99)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(HERE), "results", "batch_report.csv"))
    args = ap.parse_args()

    env = dict(os.environ)
    env["MPLBACKEND"] = "Agg"
    env["PYTHONIOENCODING"] = "utf-8"
    # 算法库已内迁 packages/medml（zkey_algo/utils），注入 PYTHONPATH 保证 from utils/zkey_algo 可解析
    _algo = os.path.join(os.path.dirname(HERE), "packages", "medml")
    env["PYTHONPATH"] = _algo + os.pathsep + env.get("PYTHONPATH", "")

    sols = []
    for name in sorted(os.listdir(HERE)):
        if not name.startswith("sol"):
            continue
        p = os.path.join(HERE, name)
        if not os.path.isdir(p):
            continue
        num = name.split(".")[0][3:]
        if not num.isdigit():
            continue
        if not (args.lo <= int(num) <= args.hi):
            continue
        if not os.path.exists(os.path.join(p, "main.py")):
            continue
        kind = classify(p)
        if args.scope != "all" and kind != args.scope:
            continue
        sols.append((name, kind))

    print(f"[batch] scope={args.scope} 方案数={len(sols)}")
    rows = []
    for name, kind in sols:
        d = os.path.join(HERE, name)
        modes = modes_of(d)
        for m in modes:
            try:
                r = subprocess.run([PY, "main.py", "--mode", m], cwd=d, env=env,
                                   capture_output=True, text=True, encoding="utf-8",
                                   errors="replace", timeout=600)
                ok = r.returncode == 0
                tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
                rows.append([name, kind, m, "PASS" if ok else "FAIL", r.returncode, "\n".join(tail)])
                print(f"  {'OK ' if ok else 'XX '}{name} [{kind}] {m} -> {r.returncode}")
            except subprocess.TimeoutExpired:
                rows.append([name, kind, m, "FAIL", -1, "TIMEOUT"])
                print(f"  XX {name} [{kind}] {m} -> TIMEOUT")
            except Exception as e:
                rows.append([name, kind, m, "FAIL", -1, f"ERR {e}"])
                print(f"  XX {name} [{kind}] {m} -> ERR {e}")

    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["solution", "kind", "mode", "status", "exit", "tail"])
        w.writerows(rows)
    n_pass = sum(1 for r in rows if r[3] == "PASS")
    print(f"\n[batch] 完成 {len(rows)} 次运行 PASS={n_pass} FAIL={len(rows)-n_pass}")
    print(f"[batch] 报告 {args.out}")


if __name__ == "__main__":
    main()
