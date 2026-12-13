"""PBPK-lite 药代动力学模拟：灌注限速四房室 + well-stirred 肝清除。

TCMSP 那套是 PK-Sim + OSPSuite-R（器官级 PBPK，几十个房室，需要授权与 R 环境）。
本机没有 PK-Sim，也没有 R，所以这里做的是**能自己算清楚**的版本：

- 四个房室：血浆、肝、肾、其余组织，血流量与体积取 ICRP 成年男性标准值；
- 组织分配系数 Kp 用 logP 的经验近似（不是 Rodgers-Shental 组分法），页面上标明；
- 肝清除用 well-stirred：CLh = Qh·fu·CLint / (Qh + fu·CLint)，CLint 由 HLM 值换算（45×10⁶ cells/g × 1800 g）；
- 三种给药：静脉推注、静脉输注、口服溶液（一级吸收，ka 由 Caco-2 分级映射）；
- 输出 Cmax / Tmax / AUC0-24 / t½ / CL / Vss，以及线性与半对数两张浓度-时间曲线。

必须说清楚的两件事（写在界面上，不藏在注释里）：
1. **PPB 与 HLM 没有本地模型**，按 logP 经验式估算，行内标「估算」，可改成实测值重算；
2. **Kp 是经验近似**，不是组分法 PBPK；因此结果的绝对值仅供同一批化合物之间横向比较。

它不是 PK-Sim 的替代品，是一台「离线能跑、每一步都能追问」的初筛工具。
"""

from __future__ import annotations

import time
import uuid
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from rdkit import Chem, RDLogger
from rdkit.Chem import Crippen, Descriptors

from kunai_std.core.fonts import font_stack

from .admet import _caco2, _esol_logs, _standardize, split_smiles

RDLogger.DisableLog("rdApp.*")

LABEL_FONTS = font_stack("zh")

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "var" / "output" / "pbpk"
MAX_MOLECULES = 50
T_END = 24.0          # h，报告窗口（与面板一致）
N_POINTS = 97         # 面板同样取 97 个采样点
T_SIM = 240.0         # h，内部积分时长：24 h 只覆盖 6 个半衰期，截断会让 CL 偏 10–17%

# --- 人体生理（ICRP 成年男性 70 kg，单位 L、L/h）
BW = 70.0
QC = 5.6 * 60                 # 心输出量 L/h (5.6 L/min)
V = {"plasma": 3.0, "liver": 1.69, "kidney": 0.31, "rest": 42.0 - 5.0}
Q = {"liver": 1.24 * 60, "kidney": 1.10 * 60}
Q["rest"] = QC - Q["liver"] - Q["kidney"]
MPPGL = 45.0                  # 10^6 cells / g liver
LW = 1800.0                   # g liver

DOSES = {"bolus": "静脉推注", "infusion": "静脉输注", "oral": "口服溶液"}


def _ppb_est(logp: float) -> float:
    """血浆蛋白结合率经验估算（随脂溶性上升，0–0.99）。"""
    return float(1 / (1 + np.exp(-(logp - 2.0) / 1.2))) * 0.99


def _clint_est(logp: float) -> float:
    """HLM 内在清除率经验估算（µL/min/10^6 cells），随 logP 上升，封顶 300。"""
    return float(np.clip(3.0 * 10 ** (0.35 * (logp - 1.0)), 1.0, 300.0))


def _kp(logp: float) -> dict:
    """组织分配系数经验近似：亲脂药进组织多，亲水药留在血浆。"""
    base = float(np.clip(1.0 + 0.45 * logp, 0.3, 8.0))
    return {"liver": base * 1.3, "kidney": base * 1.1, "rest": base * 0.9}


def _params(mol) -> dict:
    logp = float(Crippen.MolLogP(mol))
    grade, _ = _caco2(mol)
    ppb = _ppb_est(logp)
    clint = _clint_est(logp)
    ka = {"高": 1.6, "中": 0.8, "低": 0.25}.get(grade, 0.8)
    return {
        "mw": round(float(Descriptors.MolWt(mol)), 2),
        "alogp": round(logp, 2),
        "logs": round(float(_esol_logs(mol)), 2),
        "caco2": grade,
        "ppb": round(ppb * 100, 1),
        "clint": round(clint, 1),
        "ka": ka,
        "kp": _kp(logp),
        "fu": round(1 - ppb, 3),
    }


def _simulate(mw: float, p: dict, dose_mg: float, route: str, t_inf: float) -> dict:
    """四房室 ODE。返回时间、血浆浓度（µmol/L）与派生指标。"""
    from scipy.integrate import solve_ivp

    fu = p["fu"]
    kp = p["kp"]
    # HLM → 全肝 CLint（L/h）：µL/min/10^6 · 45 · 1800 · 60 / 1e6
    clint_h = p["clint"] * MPPGL * LW * 60 / 1e6
    q_li, q_ki = Q["liver"], Q["kidney"]
    v_pl, v_li, v_ki, v_re = V["plasma"], V["liver"], V["kidney"], V["rest"]
    dose_umol = dose_mg * 1000 / max(mw, 1)     # mg → µmol
    ka = p["ka"]

    def rhs(t, y):
        a_pl, a_li, a_ki, a_re, a_gut = y[0], y[1], y[2], y[3], y[4]
        c_pl = max(a_pl, 0) / v_pl
        # 组织静脉端浓度 = 组织浓度 / Kp（灌注限速，组织内瞬时平衡）
        c_li = max(a_li, 0) / v_li / kp["liver"]
        c_ki = max(a_ki, 0) / v_ki / kp["kidney"]
        c_re = max(a_re, 0) / v_re / kp["rest"]
        # 血浆出流即动脉浓度；组织回流进血浆。写成混合静脉当动脉会重复计一次流量，
        # 实测会让总药量凭空消失（首版就是这么错的，IV 推注 1 h 后浓度归零）。
        d_pl = q_li * c_li + q_ki * c_ki + Q["rest"] * c_re - QC * c_pl
        d_li = q_li * (c_pl - c_li) - clint_h * fu * c_li
        d_ki = q_ki * (c_pl - c_ki)
        d_re = Q["rest"] * (c_pl - c_re)
        d_gut = -ka * max(a_gut, 0)
        if route == "oral":
            d_li += ka * max(a_gut, 0)
        if route == "infusion" and t <= t_inf:
            d_pl += dose_umol / max(t_inf, 1e-6)
        # 第 6 个状态量是 AUC 本身：由积分器算，而不是在 97 个采样点上做梯形。
        # 采样间隔 0.25 h 会把静推的初始尖峰（半分钟量级）摊成一个大三角，AUC 虚高约 30%。
        # 第 7 个状态量：累计消除量。用「消除量 / AUC」算清除率，
        # 这样口服时不会把生物利用度混进 CL（D/AUC 得到的是表观清除率）。
        return [d_pl, d_li, d_ki, d_re, d_gut, c_pl, clint_h * fu * c_li]

    y0 = [dose_umol if route == "bolus" else 0.0, 0.0, 0.0, 0.0,
          dose_umol if route == "oral" else 0.0, 0.0, 0.0]
    t_eval = np.linspace(0, T_END, N_POINTS)
    # 内部多积到 T_SIM，曲线只取前 24 h；AUC/CL 用完整曲线算，避免截断偏差
    t_all = np.concatenate([t_eval, [T_SIM]])
    sol = solve_ivp(rhs, (0, T_SIM), y0, t_eval=t_all, method="LSODA",
                    rtol=1e-7, atol=1e-10, max_step=0.25)
    c = np.maximum(sol.y[0][:N_POINTS], 0) / v_pl       # µmol/L

    cmax = float(c.max())
    tmax = float(t_eval[int(c.argmax())])
    auc = float(sol.y[5][N_POINTS - 1])      # AUC0–24，展示用
    auc_inf = float(sol.y[5][-1])            # AUC0–∞，算 CL / F 用
    # 末端半衰期：取最后 40% 时间窗做 log 线性回归。
    # 不用「浓度 > 1% Cmax」做门槛——IV 推注的初始尖峰把 Cmax 抬得很高，
    # 门槛会把整条消除相都筛掉，半衰期就变成 None（第一版踩过）。
    tail = (t_eval >= T_END * 0.6) & (c > 0)
    if tail.sum() >= 3:
        k = -np.polyfit(t_eval[tail], np.log(c[tail]), 1)[0]
        half = float(np.log(2) / k) if k > 0 else float("inf")
    else:
        half = float("inf")
    elim = float(sol.y[6][-1])
    cl = elim / auc_inf if auc_inf > 0 else float("inf")        # L/h，真实血浆清除率
    f_bio = float("nan")
    vss = cl * half / np.log(2) if np.isfinite(half) else float("nan")
    return {"t": t_eval, "c": c, "cmax": cmax, "tmax": tmax, "auc": auc,
            "half": half, "cl": cl, "vss": vss, "f_bio": f_bio,
            "auc_inf": auc_inf, "elim": elim}


def _figure(t, c, path: Path, title: str) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.6), dpi=200)
    for ax, logy in zip(axes, (False, True)):
        ax.plot(t, c, color="#2E6FDB", lw=1.8)
        ax.set_xlabel("给药后时间 (h)", fontsize=8.5, fontfamily=LABEL_FONTS)
        ax.set_ylabel("血浆总浓度 (µmol/L)", fontsize=8.5, fontfamily=LABEL_FONTS)
        ax.tick_params(labelsize=7.5)
        ax.grid(alpha=.22)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        if logy:
            ax.set_yscale("log")
            ax.set_title("半对数", fontsize=9, fontfamily=LABEL_FONTS)
        else:
            ax.set_title("线性", fontsize=9, fontfamily=LABEL_FONTS)
    fig.suptitle(title, fontsize=9.5, fontfamily=LABEL_FONTS)
    fig.tight_layout()
    fig.savefig(path, facecolor="white", dpi=300)
    plt.close(fig)


def validate(text: str) -> dict:
    smis = split_smiles(text)[:MAX_MOLECULES]
    rows = []
    for i, s in enumerate(smis, 1):
        mol, err = _standardize(s)
        rows.append({"id": i, "smiles": s, "ok": mol is not None,
                     "error": "" if mol else (err or "无法解析"),
                     "formula": Chem.rdMolDescriptors.CalcMolFormula(mol) if mol else "",
                     "mw": round(float(Descriptors.MolWt(mol)), 2) if mol else None})
    bad = [x for x in rows if not x["ok"]]
    return {"count": len(rows), "ok": len(rows) - len(bad), "failed": len(bad),
            "limit": MAX_MOLECULES, "rows": rows,
            "trimmed": len(split_smiles(text)) > MAX_MOLECULES}


def run(text: str, dose_mg: float = 10.0, route: str = "oral",
        t_inf: float = 0.5) -> dict:
    smis = split_smiles(text)[:MAX_MOLECULES]
    if not smis:
        raise ValueError("没有可解析的 SMILES")
    route = route if route in DOSES else "oral"
    dose_mg = float(max(0.01, min(dose_mg, 5000)))

    job = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    outdir = OUT / job
    outdir.mkdir(parents=True, exist_ok=True)

    rows, curves = [], []
    for i, s in enumerate(smis, 1):
        mol, err = _standardize(s)
        if mol is None:
            rows.append({"id": i, "smiles": s, "status": "failed", "error": err or "无法解析",
                         "cmax": None, "tmax": None, "auc": None, "half": None,
                         "cl": None, "vss": None, "figure": ""})
            continue
        p = _params(mol)
        sim = _simulate(p["mw"], p, dose_mg, route, t_inf)
        f_bio_pct = None
        if route == "oral":
            # 生物利用度 = AUC_oral × CL_ref / 剂量；CL_ref 取同一分子的静推模拟
            ref = _simulate(p["mw"], p, dose_mg, "bolus", t_inf)
            if ref["auc_inf"] > 0 and sim["auc_inf"] > 0:
                f_bio_pct = round(ref["cl"] * sim["auc_inf"]
                                  / (dose_mg * 1000 / max(p["mw"], 1)) * 100, 1)
        fig_name = f"{i:02d}_pk.png"
        _figure(sim["t"], sim["c"], outdir / fig_name,
                f"#{i} {Chem.rdMolDescriptors.CalcMolFormula(mol)} · "
                f"{DOSES[route]} {dose_mg:g} mg")
        curves.append({"label": f"#{i}", "t": sim["t"].round(3).tolist(),
                       "c": sim["c"].round(4).tolist()})
        rows.append({
            "id": i, "smiles": s, "status": "succeeded", "error": "",
            "formula": Chem.rdMolDescriptors.CalcMolFormula(mol),
            "mw": p["mw"], "alogp": p["alogp"], "logs": p["logs"], "caco2": p["caco2"],
            "ppb": p["ppb"], "clint": p["clint"], "fu": p["fu"],
            "cmax": round(sim["cmax"], 3), "tmax": round(sim["tmax"], 2),
            "auc": round(sim["auc"], 1),
            "half": None if not np.isfinite(sim["half"]) else round(sim["half"], 2),
            "cl": round(sim["cl"], 2),
            "f_bio": f_bio_pct,
            "vss": None if not np.isfinite(sim["vss"]) else round(sim["vss"], 1),
            "figure": fig_name,
        })

    if curves:
        # 一张总图：所有分子叠在一起，便于横向比较暴露量
        fig, ax = plt.subplots(figsize=(6.6, 4.0), dpi=200)
        for cur in curves:
            ax.plot(cur["t"], cur["c"], lw=1.6, label=cur["label"])
        ax.set_xlabel("给药后时间 (h)", fontsize=9, fontfamily=LABEL_FONTS)
        ax.set_ylabel("血浆总浓度 (µmol/L)", fontsize=9, fontfamily=LABEL_FONTS)
        ax.set_yscale("log")
        ax.grid(alpha=.22)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        ax.legend(prop={"family": LABEL_FONTS, "size": 8}, frameon=False)
        fig.tight_layout()
        fig.savefig(outdir / "all.png", facecolor="white", dpi=300)
        plt.close(fig)

    ok = [r for r in rows if r["status"] == "succeeded"]
    return {
        "job": job, "rows": rows, "n_total": len(rows), "n_ok": len(ok),
        "dose_mg": dose_mg, "route": route, "route_cn": DOSES[route],
        "t_inf": t_inf, "t_end": T_END, "n_points": N_POINTS, "curves": curves,
        "all_figure": f"/api/tools/pbpk/fig/{job}/all.png" if curves else "",
        "params": {"QC": QC, "V": V, "Q": Q, "MPPGL": MPPGL, "LW": LW},
        "note": ("四房室灌注限速模型（血浆/肝/肾/其余），参数取 ICRP 成年男性；"
                 "Kp 由 logP 经验近似，PPB 与 HLM CLint 为经验估算，二者可在结果表里看到原值。"
                 "肝清除用 well-stirred：CLh = Qh·fu·CLint/(Qh+fu·CLint)。"
                 "PK-Sim 的器官级 PBPK 与 R 引擎本机没有，故这是离线可复现的初筛版本，"
                 "绝对值不宜当作人体实测预测，横向比较相对暴露更可靠。"),
    }


def figure(job: str, name: str) -> Path:
    fp = OUT / (job or "").replace("..", "").replace("/", "") / \
        (name or "").replace("..", "").replace("/", "")
    if not fp.exists() or fp.suffix.lower() != ".png":
        raise FileNotFoundError(name)
    return fp


def manifest() -> dict:
    return {
        "max_molecules": MAX_MOLECULES,
        "routes": DOSES,
        "t_end": T_END,
        "n_points": N_POINTS,
        "default_dose": 10.0,
        "physiology": {"body_weight": BW, "cardiac_output_L_h": QC,
                       "volumes_L": V, "flows_L_h": Q},
        "estimated": ["PPB（按 logP 逻辑斯蒂估算）", "HLM CLint（按 logP 幂律估算）",
                      "Kp（按 logP 线性近似）"],
        "unavailable": "PK-Sim / OSPSuite-R：需商业授权与 R 环境，本机未装",
    }
