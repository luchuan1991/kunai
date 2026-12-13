"""任务模板与提交：把「一键跑」补到能用。

设计取舍
--------
**不让用户写脚本。** 医学研究者要的是"跑出一个能写进论文的结果"，不是维护训练脚本。
所以模板是一个个**自包含的脚本生成器**：给定数据与少量参数，产出一段能在
远端实例里独立执行的 bash/py。

三个模板按"能否本地验证"分开对待：

* ``tabular_ml``：sklearn 就够，**本机可真跑**（测试里跑通了）；
* ``image_classification`` / ``llm_lora``：要 torch，本机没装 → 只做
  **语法编译 + 契约静态检查**，并明确标注"云端才有依赖"。

这不是偷懒，是把"已验证"和"未验证"分开：如果两个 torch 模板也标成"跑通"，
那就是拿本机的 sklearn 通过去担保一件根本没跑过的事。

状态与落盘
----------
任务在后台线程里跑（``TaskRunner.run`` 是阻塞的），状态写 ``var/compute/jobs.json``。
日志只留尾部（远端可能刷几十 MB），指标单独解析成 dict。

**没有进度百分比**：AutoDL 守候通道不回传中间状态，硬编一个进度条就是骗人。
状态给的是 ``queued → running → done/failed`` 加已运行秒数。
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any

VAR = Path(__file__).resolve().parents[1] / "var"
#: 任务账本位置。可用 ``KUNAI_COMPUTE_JOBS`` 覆盖——**子进程要靠这个变量找到同一个文件**，
#: 否则父进程写 A、worker 读 B，表现为状态永远停在 queued（测试里踩过）。
JOBS_FILE = Path(os.environ.get("KUNAI_COMPUTE_JOBS") or (VAR / "compute" / "jobs.json"))

#: 单任务内联上传上限。超过就走对象存储通道（本轮未接），先明确拒绝而不是慢慢卡死。
MAX_INLINE_MB = 200

_LOCK = threading.Lock()
GPU_UNIT_YUAN = 2.0


# ---------------------------------------------------------------------------
# 一、模板
# ---------------------------------------------------------------------------
#: 表格二分类：预处理 + 交叉验证 + 指标落盘。用 Pipeline 包住，避免折内外泄漏。
_TABULAR = '''# -*- coding: utf-8 -*-
"""表格二分类 + 交叉验证。由 kunai 算力面板生成，勿手改（改了就不可复现）。"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

DATA = Path($data)
TARGET = $target
N_SPLITS = $folds
MODEL = $model

df = pd.read_csv(DATA)
if TARGET not in df.columns:
    raise SystemExit("目标列不存在: " + TARGET + "；实际列: " + ", ".join(df.columns[:20]))

y = df[TARGET].astype(int).values
X = df.drop(columns=[TARGET])
# 只保留数值列：模板不猜类别编码，非数值列请先自行编码（否则静默丢列会改变结论）
X = X.select_dtypes(include=[np.number])

est = (LogisticRegression(max_iter=2000) if MODEL == "lr"
       else RandomForestClassifier(n_estimators=300, n_jobs=-1, random_state=42))
pipe = Pipeline([("imp", SimpleImputer(strategy="median")),
                 ("sc", StandardScaler()), ("clf", est)])

cv = StratifiedKFold(n_splits=N_SPLITS, shuffle=True, random_state=42)
proba = cross_val_predict(pipe, X, y, cv=cv, method="predict_proba")[:, 1]
pred = (proba >= 0.5).astype(int)

OUT = Path("outputs")
OUT.mkdir(exist_ok=True)
metrics = {
    "n": int(len(y)),
    "n_features_used": int(X.shape[1]),
    "positive_rate": round(float(y.mean()), 4),
    "auc": round(float(roc_auc_score(y, proba)), 4) if len(set(y)) > 1 else None,
    "accuracy": round(float(accuracy_score(y, pred)), 4),
    "model": MODEL,
    "folds": N_SPLITS,
    "dropped_columns": int(df.shape[1] - 1 - X.shape[1]),
}
(OUT / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
print(json.dumps(metrics, ensure_ascii=False))
'''

#: 2D/3D 影像分类：极简但完整的训练循环（不含数据增强的复杂配置）。
_IMAGE = '''# -*- coding: utf-8 -*-
"""影像分类（$mode）。由 kunai 算力面板生成。"""
import json
from pathlib import Path

import torch
import torch.nn as nn
from torch.utils.data import DataLoader, TensorDataset

torch.manual_seed(42)
DEV = "cuda" if torch.cuda.is_available() else "cpu"
EPOCHS = $epochs
BATCH = $batch

# 数据以 .npz 交付：X 形状 (N, C, H, W) 或 (N, 1, D, H, W)，y 为 0/1 标签。
# 用 npz 而不是让用户在云端解 DICOM：解 DICOM 的耗时与失败率都不该出现在训练脚本里。
blob = dict(__import__("numpy").load($data))
X = torch.tensor(blob["X"], dtype=torch.float32)
y = torch.tensor(blob["y"], dtype=torch.long)
ds = TensorDataset(X, y)
dl = DataLoader(ds, batch_size=BATCH, shuffle=True)

in_ch = X.shape[1]
net = nn.Sequential(
    nn.Conv$nd(in_ch, 16, 3, padding=1), nn.ReLU(), nn.MaxPool$nd(2),
    nn.Conv$nd(16, 32, 3, padding=1), nn.ReLU(), nn.AdaptiveAvgPool$nd(1), nn.Flatten(),
    nn.Linear(32, 2),
).to(DEV)
opt = torch.optim.AdamW(net.parameters(), lr=1e-3)
lossf = nn.CrossEntropyLoss()

for ep in range(EPOCHS):
    net.train()
    tot, correct, loss_sum = 0, 0, 0.0
    for xb, yb in dl:
        xb, yb = xb.to(DEV), yb.to(DEV)
        opt.zero_grad()
        out = net(xb)
        loss = lossf(out, yb)
        loss.backward()
        opt.step()
        loss_sum += float(loss) * len(yb)
        correct += int((out.argmax(1) == yb).sum())
        tot += len(yb)
    print(f"epoch {ep + 1}/{EPOCHS} loss={loss_sum / max(tot, 1):.4f} "
          f"acc={correct / max(tot, 1):.4f}", flush=True)

OUT = Path("outputs")
OUT.mkdir(exist_ok=True)
metrics = {"epochs": EPOCHS, "n": int(len(y)), "batch": BATCH, "device": DEV,
           "in_channels": int(in_ch), "mode": "$mode"}
(OUT / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
print(json.dumps(metrics, ensure_ascii=False))
'''

#: LoRA 微调：不含数据格式猜测，要求 jsonl（每行 {"text": "..."}）。
_LLM = '''# -*- coding: utf-8 -*-
"""LoRA 微调（$model_name）。由 kunai 算力面板生成。"""
import json
from pathlib import Path

import torch
from datasets import load_dataset
from peft import LoraConfig, get_peft_model
from transformers import (AutoModelForCausalLM, AutoTokenizer,
                          DataCollatorForLanguageModeling, Trainer, TrainingArguments)

BASE = $model_name
EPOCHS = $epochs
MAX_LEN = $max_len

tok = AutoTokenizer.from_pretrained(BASE)
if tok.pad_token is None:
    tok.pad_token = tok.eos_token

ds = load_dataset("json", data_files=$data, split="train")

def _encode(row):
    return tok(row["text"], truncation=True, max_length=MAX_LEN)

ds = ds.map(_encode, remove_columns=ds.column_names)

model = AutoModelForCausalLM.from_pretrained(BASE, torch_dtype=torch.bfloat16,
                                             device_map="auto")
model = get_peft_model(model, LoraConfig(
    r=8, lora_alpha=16, lora_dropout=0.05, bias="none", task_type="CAUSAL_LM"))

args = TrainingArguments(
    output_dir="out", num_train_epochs=EPOCHS,
    per_device_train_batch_size=1, gradient_accumulation_steps=4,
    learning_rate=2e-4, logging_steps=10, save_strategy="no",
    bf16=True, report_to=[],
)
Trainer(model=model, args=args, train_dataset=ds,
        data_collator=DataCollatorForLanguageModeling(tok, mlm=False)).train()
OUT = Path("outputs")
OUT.mkdir(exist_ok=True)
# 产物统一落 outputs/：执行器只回传这个目录，写别处等于白跑
model.save_pretrained(OUT / "lora_adapter")

metrics = {"base_model": BASE, "epochs": EPOCHS, "n_samples": int(len(ds)),
           "max_len": MAX_LEN}
(OUT / "metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2),
                                  encoding="utf-8")
print(json.dumps(metrics, ensure_ascii=False))
'''

TEMPLATES: dict[str, dict[str, Any]] = {
    "tabular_ml": {
        "key": "tabular_ml",
        "label": "表格二分类（交叉验证）",
        "need_gpu": False,
        "needs": ["一个 CSV", "一个 0/1 目标列"],
        "outputs": ["outputs/metrics.json"],
        "params": ["target", "folds", "model"],
        "script": _TABULAR,
        "advisory": {"task": "tabular"},
        "verified": "local",     # 本机真跑通过
    },
    "image_classification": {
        "key": "image_classification",
        "label": "影像分类（2D / 3D）",
        "need_gpu": True,
        "needs": ["X/y 打包的 .npz（X 为 N×C×H×W 或 N×1×D×H×W）"],
        "outputs": ["outputs/metrics.json"],
        "params": ["mode", "epochs", "batch"],
        "script": _IMAGE,
        "advisory": {"task": "image_2d"},
        "verified": "syntax-only",   # 本机无 torch，只做了语法与契约检查
    },
    "llm_lora": {
        "key": "llm_lora",
        "label": "LoRA 微调",
        "need_gpu": True,
        "needs": ["jsonl，每行一个 {\"text\": \"...\"}"],
        "outputs": ["outputs/metrics.json", "outputs/lora_adapter/"],
        "params": ["model_name", "epochs", "max_len"],
        "script": _LLM,
        "advisory": {"task": "llm_lora"},
        "verified": "syntax-only",
    },
}

_DEFAULTS: dict[str, dict[str, Any]] = {
    "tabular_ml": {"target": "event", "folds": 5, "model": "lr"},
    "image_classification": {"mode": "2d", "epochs": 2, "batch": 8},
    "llm_lora": {"model_name": "Qwen/Qwen2.5-0.5B", "epochs": 1, "max_len": 512},
}


def _quote(v: Any) -> str:
    """渲染进 Python 源码的字符串常量。

    模板里用 ``@"..."`` 作为占位记号（``@`` 不会被用户输入意外引入），
    这里替换成 ``repr`` 后的值——比手写引号拼接安全，能挡住带引号/换行的输入。
    """
    return repr(str(v))


def render(template_key: str, params: dict[str, Any] | None = None,
           data_name: str = "data") -> str:
    """把模板渲染成可直接执行的脚本。

    参数只接受模板声明的键；未声明的键会被忽略（避免把用户的笔误写进脚本）。
    """
    tpl = TEMPLATES.get(template_key)
    if tpl is None:
        raise ValueError(f"没有这个模板：{template_key}（可选：{', '.join(TEMPLATES)}）")
    merged = {**_DEFAULTS.get(template_key, {}), **(params or {})}
    unknown = set(params or {}) - set(tpl["params"])
    if unknown:
        raise ValueError(f"模板 {template_key} 不认识这些参数：{', '.join(sorted(unknown))}")

    #: 渲染成 Python 字符串字面量的参数（其余按整数渲染）
    str_params = {"target", "model", "model_name"}
    script = tpl["script"]
    script = script.replace("$data", _quote(data_name))
    # 按占位符长度降序替换：否则 $model 会先把 $model_name 拆坏
    for k in sorted(tpl["params"], key=len, reverse=True):
        if k in ("nd", "mode"):
            continue
        raw = merged.get(k, "")
        literal = _quote(raw) if k in str_params else str(int(raw))
        script = script.replace("$" + k, literal)
    # $mode 是标签（进 docstring 与 metrics），$nd 是卷积维度后缀，两者都渲染成裸文本
    mode = str(merged.get("mode") or "2d")
    script = script.replace("$mode", mode).replace("$nd", "2d" if mode == "2d" else "3d")
    leftovers = [ln for ln in script.splitlines()
                 if "$" in ln and not ln.lstrip().startswith("#")]
    if leftovers:
        raise ValueError(f"模板里有未替换的占位符：{leftovers[0].strip()[:80]}")
    return script


def to_bash(python_src: str) -> str:
    """把 Python 源码包成 bash 脚本。

    执行器（本地 LocalRunner 与云端 AutoDL 的 ``bash run.sh``）要的都是 **bash**，
    不是 Python 源码。直接把 ``.py`` 内容丢进去，会得到
    ``bash: syntax error near unexpected token``——而且看起来像"脚本有问题"，
    实际是包装层错了。

    heredoc 用引号包住结束符（``<<'KUNAI_PY'``），否则 ``$`` 与反引号会被 shell 展开，
    模板里任何带字符串的代码都会被打碎。
    """
    # 归一行尾：Windows 上的 CRLF 会让 bash 把 ``job.py\r`` 当文件名
    python_src = python_src.replace("\r\n", "\n")
    src = python_src if python_src.endswith("\n") else python_src + "\n"
    if "KUNAI_PY" in src:
        raise ValueError("脚本里出现了保留标记 KUNAI_PY，无法安全包装")
    return "cat > job.py <<'KUNAI_PY'\n" + src + "KUNAI_PY\npython job.py\n"


def validate(template_key: str, script: str) -> list[str]:
    """静态契约检查。返回问题列表（空 = 通过）。

    能查的都是"跑起来必然报错"的项：语法、输出契约、数据占位。查不出的是
    "逻辑对不对"——那只能真跑。所以 ``verified`` 字段分开标。
    """
    problems: list[str] = []
    try:
        compile(script, f"<{template_key}>", "exec")
    except SyntaxError as exc:
        problems.append(f"语法错误：{exc.msg}（第 {exc.lineno} 行）")
        return problems
    tpl = TEMPLATES[template_key]
    for out in tpl["outputs"]:
        if out.endswith("/"):
            continue          # 目录产物（如 lora_adapter/）不查字面量
        name = out.split("/")[-1]
        # 不查完整路径字面量：模板里通常写 OUT/"metrics.json"，硬查 "outputs/metrics.json"
        # 会误报。只要求「产物目录被用到」+「文件名出现」。
        if "outputs" not in script or name not in script:
            problems.append(f"没有写 {out}：执行器只回传 outputs/，写别处等于白跑")
    if "@" in script and "@$" in script:
        problems.append("仍有未替换的 @ 占位符")
    return problems


# ---------------------------------------------------------------------------
# 二、任务状态
# ---------------------------------------------------------------------------
def _read() -> dict[str, Any]:
    if not JOBS_FILE.is_file():
        return {"jobs": {}}
    try:
        return json.loads(JOBS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"jobs": {}}


def _write(data: dict[str, Any]) -> None:
    JOBS_FILE.parent.mkdir(parents=True, exist_ok=True)
    JOBS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def list_jobs(limit: int = 20) -> dict[str, Any]:
    with _LOCK:
        jobs = list(_read()["jobs"].values())
    jobs.sort(key=lambda j: j.get("created", 0), reverse=True)
    return {"ok": True, "jobs": jobs[:limit], "count": len(jobs)}


def get_job(job_id: str) -> dict[str, Any] | None:
    with _LOCK:
        return _read()["jobs"].get(job_id)


def _update(job_id: str, **fields: Any) -> dict[str, Any]:
    with _LOCK:
        data = _read()
        job = data["jobs"].get(job_id)
        if job is None:
            raise KeyError(job_id)
        job.update(fields)
        job["updated"] = time.time()
        _write(data)
        return dict(job)


# ---------------------------------------------------------------------------
# 三、提交
# ---------------------------------------------------------------------------
def reserve_gpu(uid: int, units: float) -> str:
    """全额预扣并保存批次，余额不足时整笔回滚。"""
    from . import accounts, rewards

    ref = uuid.uuid4().hex
    with accounts._conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("CREATE TABLE IF NOT EXISTS gpu_holds (ref TEXT PRIMARY KEY,"
                     " user_id INTEGER, debits TEXT, actual REAL, short REAL)")
        debits = rewards.debit_grants(conn, uid, "gpu", units)
        if sum(taken for _, taken in debits) + 1e-9 < units:
            raise ValueError(f"GPU 额度不足，需要预留 {units:.3f}，请缩短任务时限或联系管理员")
        conn.execute("INSERT INTO gpu_holds(ref,user_id,debits) VALUES(?,?,?)",
                     (ref, uid, json.dumps(debits)))
    return ref


def settle_hold(ref: str, actual: float) -> tuple[float, float]:
    """按原批次退回余额，重复结算返回首次结果。"""
    from . import accounts, rewards

    with accounts._conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM gpu_holds WHERE ref=?", (ref,)).fetchone()
        if row["actual"] is not None:
            return row["actual"], row["short"]
        debits = json.loads(row["debits"])
        diff = round(sum(taken for _, taken in debits) - actual, 3)
        short = 0.0
        if diff > 0:
            rewards.release_grants(conn, debits, diff)
        elif diff < 0:
            extra = rewards.debit_grants(conn, row["user_id"], "gpu", -diff)
            short = round(-diff - sum(taken for _, taken in extra), 3)
        conn.execute("UPDATE gpu_holds SET actual=?,short=? WHERE ref=?", (actual, short, ref))
        return actual, short


def _settle_gpu(job_id: str, elapsed_s: float) -> None:
    """优先使用供应商上报成本，旧任务按原先的预扣方式结算。"""
    job = get_job(job_id) or {}
    if job.get("settled") or job.get("dry_run"):
        return
    uid = int(job.get("user_id") or 0)
    reserved = float(job.get("reserved_h") or 0)
    if not uid or reserved <= 0:
        _update(job_id, settled=True)
        return
    rate = float(job.get("gpu_rate_yuan") or GPU_UNIT_YUAN)
    cost = float(job.get("cost_yuan") or 0) or elapsed_s * rate / 3600
    actual = round(cost / GPU_UNIT_YUAN, 3) if job.get("where") == "cloud" else 0.0
    short = 0.0
    try:
        if job.get("gpu_hold"):
            actual, short = settle_hold(job["gpu_hold"], actual)
        else:
            from . import rewards
            actual = max(0.02, round(elapsed_s / 3600, 3))
            if reserved > actual:
                rewards.refund(uid, "gpu", reserved - actual)
            elif actual > reserved:
                short = round(actual - reserved - rewards.consume(uid, "gpu", actual - reserved), 3)
    except Exception as exc:
        _update(job_id, settle_error=f"{type(exc).__name__}: {exc}")
        return
    diff = round(reserved - actual, 3)
    _update(job_id, settled=True, gpu_units_actual=actual, gpu_units_refund=max(0, diff),
            gpu_hours_actual=actual, gpu_hours_refund=diff, gpu_units_short=short,
            settle_error="实际 GPU 成本超过预留且剩余额度不足" if short > 0 else "")


def submit(template_key: str, *, file_path: Path, params: dict[str, Any] | None = None,
           extra_user_id: int = 0, reserved_h: float = 0.0,
           gpu_rate_yuan: float = 0, gpu_hold: str = "", approved_gpu: str | None = None,
           profile: dict[str, Any] | None = None, dry_run: bool = False,
           timeout: int = 3600, inline: bool = False,
           node_id: int = 0) -> dict[str, Any]:
    """提交一个任务。``dry_run`` 只算路由与费用，不开卡。

    正常路径起独立子进程，用 :func:`get_job` 轮询；``inline=True`` 则在当前进程
    同步执行（CLI 与测试用）。

    为什么要两个模式：界面上是常驻服务，子进程稳定；而**一次性脚本**跑完就退出，
    Windows 会连带终止子进程（实测：日志 0 字节、状态卡在 queued）。
    与其和进程生命周期较劲，不如把"我就要它跑完再返回"这条路径明确出来。
    """
    if template_key not in TEMPLATES:
        raise ValueError(f"没有这个模板：{template_key}")
    p = Path(file_path)
    if not p.is_file():
        raise ValueError(f"数据文件不存在：{p.name}")
    size_mb = p.stat().st_size / 1024 / 1024
    if size_mb > MAX_INLINE_MB:
        raise ValueError(
            f"数据 {size_mb:.0f} MB 超过内联上限 {MAX_INLINE_MB} MB。"
            "大文件需要走对象存储通道（本轮未接），请先抽样或改用共享盘。")

    tpl = TEMPLATES[template_key]
    script = render(template_key, params, data_name=p.name)
    problems = validate(template_key, script)
    if problems:
        raise ValueError("模板契约检查未通过：" + "；".join(problems))

    # 指定了用户自己的节点（AutoDL 实例 SSH）时，开卡前的一切平台侧预检都跳过：
    # 机器不是我们租的，余额、GPU 小时额度都不该拦这次执行。
    node = None
    if node_id:
        from . import gpu_nodes

        node = gpu_nodes.get(int(node_id))
        if not node:
            raise ValueError("指定的 GPU 节点不存在（可能已被删除）")
        if not gpu_nodes.can_view(node, int(extra_user_id or 0), False):
            raise ValueError("这个 GPU 节点不属于你")
        if not node.get("secret_enc"):
            raise ValueError("这个节点没有保存凭据，先在「GPU 节点」里重新填写")

    # 开卡前的最低门槛：余额必须 > 0。不预检的话，用户点「运行」后要等几十秒
    # 才收到「余额不足」——那正是「无感」要消灭的体验。
    if tpl["need_gpu"] and not dry_run and node is None and approved_gpu != "":
        bal = provider_balance()
        if bal is not None and bal <= 0:
            raise ValueError(
                f"AutoDL 余额 ¥{bal:.2f}，无法开卡。充值后重试"
                "（10–20 元可跑数次小任务）；或改用本机/机构算力。")

    job_id = time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    job = {
        "id": job_id,
        "template": template_key,
        "template_label": tpl["label"],
        "params": {**_DEFAULTS.get(template_key, {}), **(params or {})},
        "data": p.name,
        "data_path": str(p.resolve()),
        "data_mb": round(size_mb, 2),
        "status": "queued",
        "where": "",
        "provider": "",
        "dry_run": bool(dry_run),
        "timeout": int(timeout),
        "cost_yuan": 0.0,
        "elapsed_s": 0.0,
        "log_tail": "",
        "metrics": None,
        "outputs": [],
        "error": "",
        "created": time.time(),
        "updated": time.time(),
        # 归属与计费：多用户下没有 user_id 就无法结算、也无法隔离列表。
        # reserved_h 是提交时预扣的 GPU 小时，结束时按实际 elapsed 多退少补。
        "user_id": int(extra_user_id or 0),
        "reserved_h": float(reserved_h or 0.0),
        "gpu_rate_yuan": float(gpu_rate_yuan or 0.0),
        "gpu_hold": gpu_hold,
        "approved_gpu": approved_gpu,
        "profile": profile or {},
        "settled": False,
        # 用户自己的 GPU 节点：0 表示走平台 AutoDL。只存展示字段，凭据留在 gpu_nodes。
        "node_id": int(node_id or 0),
        "node_name": (node or {}).get("name") or "",
        "node_host": (node or {}).get("host") or "",
    }
    with _LOCK:
        data = _read()
        data["jobs"][job_id] = job
        _write(data)

    if dry_run:
        decision = ({"where": "ssh", "provider": node["name"], "cost_yuan": 0.0}
                    if node else _plan(template_key, profile))
        _update(job_id, status="planned", **decision)
        return get_job(job_id) or job

    if inline:
        run_job(job_id)
        return get_job(job_id) or job

    # 用独立进程，不用 daemon 线程。
    # 原因很实在：submit 可能被一次性脚本或 CLI 调用，父进程退出会带走线程，
    # 结果是「任务被腰斩 + 云上实例还在跑」。实测踩过一次，实例留了 3 分钟。
    # 子进程独立存活，能自己跑完、自己释放实例。
    import subprocess

    webapp_dir = Path(__file__).resolve().parents[1]
    env = {**os.environ, "KUNAI_COMPUTE_JOBS": str(JOBS_FILE)}
    kwargs: dict[str, Any] = {"cwd": str(webapp_dir), "env": env}
    if hasattr(subprocess, "CREATE_NO_WINDOW"):
        # Windows 上父进程退出会带走子进程（作业对象/控制台关联），
        # 表现为「状态卡在 queued，云上什么都没有」。DETACHED_PROCESS 让 worker
        # 真正独立存活——它必须活到把实例释放为止，否则就是在替用户烧钱。
        DETACHED = 0x00000008
        NEW_GROUP = 0x00000200
        kwargs["creationflags"] = DETACHED | NEW_GROUP | subprocess.CREATE_NO_WINDOW
    # worker 的 stdout/stderr 落到独立日志：出问题时至少能看到 traceback，
    # 而不是"状态卡在 running，什么都没说"。
    log_path = JOBS_FILE.parent / f"worker-{job_id}.log"
    try:
        with open(log_path, "ab") as lf:
            subprocess.Popen([sys.executable, "-m", "app.compute_worker", job_id],
                             stdout=lf, stderr=subprocess.STDOUT, **kwargs)
    except OSError as exc:
        _update(job_id, status="failed", settled=True, error=str(exc))
        raise
    return job


def _run_on_node(job: dict[str, Any], job_id: str, path: Path, py: str,
                 t0: float) -> int:
    """在用户自己的 GPU 节点上执行：传脚本与数据，取回 ``outputs/``。

    与平台租用路径的差别只在"机器是谁的"：产物格式、metrics.json 的解析、
    状态字段全部一致。所以失败时的排错方式也一样——先看 log_tail。
    """
    from . import gpu_nodes

    row = gpu_nodes.get(int(job.get("node_id") or 0))
    if not row:
        raise RuntimeError("指定的 GPU 节点已不存在（可能被删除）")
    runner = gpu_nodes.runner_for(row)
    base = (row.get("workdir") or "~/kunai/jobs").rstrip("/") or "~/kunai/jobs"
    remote = f"{base}/{job_id}"
    res = runner.run(to_bash(py), files={path.name: path.read_bytes()},
                     workdir=remote, timeout=int(job.get("timeout") or 3600))
    files = res.files or {}
    metrics = None
    raw = files.get("metrics.json")
    if raw:
        try:
            metrics = json.loads(raw.decode("utf-8"))
        except ValueError:
            metrics = None
    elapsed = round(time.time() - t0, 1)
    _update(job_id, status="done" if res.ok else "failed", where="ssh",
            provider=row.get("name") or row["host"], cost_yuan=0.0,
            elapsed_s=elapsed, log_tail=(res.log or "")[-8000:], metrics=metrics,
            outputs=sorted(files.keys()),
            error="" if res.ok else (res.log or "")[-400:])
    _settle_gpu(job_id, elapsed)
    return 0 if res.ok else 1


def provider_balance() -> float | None:
    """查云端余额（元）。查不到返回 None——**不要用 0 冒充「查不到」**：
    0 会让用户以为该去充值，None 才表示"这条通道没提供余额"。"""
    from . import compute_service

    try:
        m = compute_service._load()
        cfg = m["ComputeConfig"].load()
        built = m["REGISTRY"].build(cfg.provider_creds())
        for p in built:
            try:
                bal = float(p.balance())
            except Exception:  # noqa: BLE001 - 单个平台查不到不影响其他
                continue
            if bal >= 0:
                return bal
    except Exception:  # noqa: BLE001 - 算力层没装/没配
        return None
    return None


def _plan(template_key: str, profile: dict[str, Any] | None) -> dict[str, Any]:
    """只做路由决策，返回可展示的字段。"""
    from . import compute_service

    tpl = TEMPLATES[template_key]
    prof = dict(profile or {})
    if not prof:
        adv = compute_service.advice(tpl["advisory"])
        prof = {"gpu": tpl["need_gpu"], "vram_gb": adv["demand"]["vram_gb"],
                "gpu_hours": adv["demand"]["est_hours"]}
    try:
        m = compute_service._load()
        st = compute_service.status()
        hw = m["probe_hardware"](fast=False)
        available = tuple(p["name"] for p in st["providers"] if p["healthy"])
        tp = (m["TaskProfile"].gpu_task(vram_gb=float(prof.get("vram_gb") or 12),
                                        gpu_hours=float(prof.get("gpu_hours") or 1),
                                        name=tpl["key"])
              if tpl["need_gpu"] else m["TaskProfile"].cpu_task(tpl["key"]))
        if template_key == "image_classification" and not available and not hw.has_gpu:
            return {"where": "local", "provider": "", "gpu": "", "cost_yuan": 0.0,
                    "reason": "当前使用本机 CPU 验证影像分类流程", "warnings": [], "cpu_only": True}
        d = m["decide"](tp, hw, available, m["RoutePolicy"]())
        from medcompute.autodl import GPU_SPECS

        spec = GPU_SPECS.get(d.gpu) if d.provider == "autodl" else None
        rate = next((c["price"] for c in compute_service._CARDS if c["spec"] == spec), 0.0)
        estimated = round(rate * d.est_minutes / 60, 2) if rate else d.est_cost_yuan
        return {"where": d.where, "provider": d.provider, "gpu": d.gpu,
                "gpu_rate_yuan": rate, "cost_yuan": estimated,
                "reason": d.reason, "warnings": d.warnings}
    except Exception as exc:  # noqa: BLE001 - 规划失败也要给出原因，不能空着
        return {"where": "unroutable", "provider": "", "cost_yuan": 0.0,
                "reason": f"{type(exc).__name__}: {exc}", "warnings": []}


def run_job(job_id: str) -> int:
    """执行一个已排队的任务（由 ``python -m app.compute_worker <id>`` 调用）。

    从 jobs.json 里取参数、重新渲染脚本、跑完写回结果。**任何异常都落进
    ``job.error``，并以非 0 退出**——子进程绝不能静默死掉，否则父进程与界面
    都只会看到状态卡在 running。
    """
    from . import compute_service

    job = get_job(job_id)
    if job is None:
        return 2
    t0 = time.time()
    try:
        _update(job_id, status="running")
        m = compute_service._load()
        tpl = TEMPLATES[job["template"]]
        profile = dict(job.get("profile") or {})
        if not profile:
            adv = compute_service.advice(tpl["advisory"])
            profile = {"vram_gb": adv["demand"]["vram_gb"],
                       "gpu_hours": adv["demand"]["est_hours"]}
        tp = (m["TaskProfile"].gpu_task(vram_gb=float(profile.get("vram_gb") or 12),
                                        gpu_hours=float(profile.get("gpu_hours") or 1),
                                        name=tpl["key"])
              if tpl["need_gpu"] and not profile.get("cpu_only") else m["TaskProfile"].cpu_task(tpl["key"]))

        path = Path(job.get("data_path") or job["data"])
        py = render(job["template"], job.get("params"), data_name=path.name)
        script = to_bash(py)

        if int(job.get("node_id") or 0):
            return _run_on_node(job, job_id, path, py, t0)

        runner = m["TaskRunner"]()
        approved = job.get("approved_gpu") or ""
        limit = float(job.get("gpu_rate_yuan") or 0)
        if approved and (not job.get("gpu_hold") or not 0 < limit <= GPU_UNIT_YUAN):
            raise ValueError("缺少有效的 GPU 预留记录或单价")
        files = {path.name: path.read_bytes()}
        if not approved:
            files["job.py"] = py.encode("utf-8")
            script = "python job.py"
        res = runner.run(script, files=files,
                         profile=tp, timeout=int(job.get("timeout") or 3600),
                         approved_gpu=approved, price_limit=limit if approved else None)

        metrics = None
        raw = (res.files or {}).get("metrics.json")
        if raw:
            try:
                metrics = json.loads(raw.decode("utf-8"))
            except ValueError:
                metrics = None
        _update(
            job_id, status="done" if res.ok else "failed",
            where=res.where, provider=res.provider,
            cost_yuan=round(getattr(res, "cost_yuan", 0.0) or 0.0, 2),
            elapsed_s=round(time.time() - t0, 1),
            log_tail=(res.log or "")[-8000:],
            metrics=metrics,
            outputs=sorted((res.files or {}).keys()),
            error="" if res.ok else (res.log or "")[-400:],
        )
        _settle_gpu(job_id, round(time.time() - t0, 1))
        return 0 if res.ok else 1
    except Exception as exc:  # noqa: BLE001 - 子进程必须自己收口
        _update(job_id, status="failed", elapsed_s=round(time.time() - t0, 1),
                error=f"{type(exc).__name__}: {exc}")
        _settle_gpu(job_id, round(time.time() - t0, 1))
        return 1
