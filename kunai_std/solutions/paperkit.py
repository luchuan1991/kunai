"""方案编排的网页端封装：生成规格、体检、逐步执行、结果汇总。

为什么需要这一层
----------------
``catalog.build`` 返回的是 :class:`SolutionSpec` 对象，网页拿到的只是它的字符串表示；
``SolutionRunner`` 更是只在本地 HTTP 服务里用过。结果是这条线在门户上只有"看模板"有用，
"逐步执行、断点续跑、留痕"全是描述里的话。

这一层做四件具体的事：

1. **compose** 把模板变成一份可入库的 ``*.solution.json``（论文的 Analysis plan 就是它）；
2. **lint_plan** 在跑之前挑错：列名对不上、调用路径不存在、预测模型缺校准与 DCA；
3. **run_plan** 调 ``SolutionRunner`` 真跑，状态写 ``state.json``，已成功的步骤自动跳过；
4. **plan_report** 把状态与产物汇总成表，并给一段只描述"做了什么"的 Methods 骨架。

一条边界
--------
Methods 骨架**不写任何结果数字**。它只按步骤顺序陈述方法，数字由作者从产物里取 ——
自动生成"AUC 0.87"这种句子，一旦数据换了自己不会变，是最容易被撤稿的东西。
"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path

import pandas as pd

from ..core.config import RunContext, load
from ..core.result import Result
from .catalog import TEMPLATES, build
from .runner import SolutionRunner
from .spec import SolutionSpec

__all__ = ["compose", "lint_plan", "run_plan", "plan_report"]

#: 这些变量按"列名"理解，体检时逐个核对是否在数据里
COL_VARS = ("outcome", "time", "event", "label", "status", "group", "by")
LIST_VARS = ("features", "covariates", "xs", "candidates")

#: 预测模型类方案应当出现的环节（按调用路径关键词判断）
BINARY_MUST = [("calibration", "校准曲线"), ("dca", "决策曲线"),
               ("prediction", "预测模型/列线图")]
SURVIVAL_MUST = [("cox", "Cox 回归")]


def _resolve_path(p: str) -> Path:
    """相对路径按仓库根解析（任务的工作目录不一定是仓库根）。"""
    path = Path(str(p)).expanduser()
    if path.is_absolute():
        return path
    repo = Path(__file__).resolve().parents[2]
    cand = repo / path
    return cand if cand.exists() else Path.cwd() / path


def _fingerprint(spec: SolutionSpec) -> str:
    """方案内容指纹：步骤 + 变量 + 任务类型 + 数据路径。

    同一模板改过变量后仍是同一个 spec.id，共用 workdir。没有指纹的话，
    续跑会把上一版的结果当成这一版的（"改完参数直接跑，数字没变"）。
    """
    payload = {
        "task": spec.task, "data": str(spec.data or ""), "vars": spec.vars,
        "steps": [{"id": s.id, "call": s.call, "params": s.params,
                   "depends_on": s.depends_on, "optional": s.optional}
                  for s in spec.steps],
    }
    return hashlib.sha1(json.dumps(payload, ensure_ascii=False, sort_keys=True)
                        .encode("utf-8")).hexdigest()[:12]


def _solution_home() -> Path:
    """方案运行的固定目录：必须跨任务持久，断点续跑才有意义。"""
    home = load().out_dir / "solution_runs"
    home.mkdir(parents=True, exist_ok=True)
    return home


def _csv_columns(path: str) -> list[str]:
    try:
        return list(pd.read_csv(path, nrows=0).columns)
    except Exception:  # noqa: BLE001
        return []


def _split(v) -> list[str]:
    """兼容三种形态：列表、逗号串、以及被转成字符串的列表。

    门户把 ``features="age,bmi"`` 自动拆成列表后，驱动又按 ``str`` 注解把它
    变成 ``"['age', 'bmi']"``。不认这一种，方案里的变量名就会变成
    ``"['age'"`` 这种带引号和方括号的东西，跑到建模那一步才炸。
    """
    if isinstance(v, (list, tuple)):
        return [str(x).strip() for x in v if str(x).strip()]
    if not v:
        return []
    text = str(v).strip()
    if text.startswith("[") and text.endswith("]"):
        try:
            import ast

            val = ast.literal_eval(text)
            if isinstance(val, (list, tuple)):
                return [str(x).strip() for x in val if str(x).strip()]
        except (ValueError, SyntaxError):
            pass
    return [x.strip() for x in text.replace("，", ",").split(",") if x.strip()]


def _step_table(spec: SolutionSpec) -> pd.DataFrame:
    rows = []
    for s in spec.steps:
        rows.append({
            "步骤": s.id, "说明": s.desc or s.call,
            "调用": s.call,
            "依赖": "、".join(s.depends_on) if s.depends_on else "—",
            "可选": "是" if s.optional else "",
        })
    return pd.DataFrame(rows)


def _read_json(raw) -> dict:
    try:
        return json.loads(raw) if raw else {}
    except (TypeError, json.JSONDecodeError):
        return {}


def _compact_status(df: pd.DataFrame) -> pd.DataFrame:
    """把 state 里的原始 JSON 压成一张能看的表。

    runner.status() 的「结果」列是整段 JSON（含嵌套的运行目录与全部指标），
    直接摆出来在网页上会撑成一列极宽的文字，等于没排版。
    """
    rows = []
    for _, r in df.iterrows():
        d = _read_json(r.get("结果"))
        run = d.get("run") or ""
        art = Path(run).name if run else (d.get("文件") or d.get("值", ""))
        metrics = d.get("指标") or {}
        if isinstance(metrics, dict) and metrics:
            key = "，".join(f"{k}={v}" for k, v in list(metrics.items())[:3])
        else:
            key = ""
        rows.append({
            "步骤": r.get("步骤", ""), "说明": r.get("说明", ""),
            "状态": r.get("状态", ""), "耗时(s)": r.get("耗时(s)"),
            "产出": art, "关键指标": key, "错误": r.get("错误", ""),
        })
    return pd.DataFrame(rows)


def _artifacts(df: pd.DataFrame) -> pd.DataFrame:
    """每个步骤的图与表。产物落在各自的 run 目录里，不在方案 workdir。"""
    rows = []
    for _, r in df.iterrows():
        d = _read_json(r.get("结果"))
        run = d.get("run")
        if run and Path(run).exists():
            for f in sorted(Path(run).rglob("*")):
                if f.is_file() and f.parent.name in ("figures", "tables"):
                    rows.append({
                        "步骤": r.get("步骤", ""),
                        "类型": "图" if f.parent.name == "figures" else "表",
                        "文件": str(f.relative_to(Path(run).parent)),
                        "大小(KB)": round(f.stat().st_size / 1024, 1),
                    })
        elif d.get("文件"):
            rows.append({"步骤": r.get("步骤", ""), "类型": d.get("类型", ""),
                         "文件": d["文件"], "大小(KB)": ""})
    return pd.DataFrame(rows)


def _var_table(spec: SolutionSpec) -> pd.DataFrame:
    rows = []
    for k, v in spec.vars.items():
        rows.append({"变量": k, "值": json.dumps(v, ensure_ascii=False)})
    return pd.DataFrame(rows) if rows else pd.DataFrame([{"变量": "（无）", "值": ""}])


# ---------------------------------------------------------------------------
# 1) 生成方案规格
# ---------------------------------------------------------------------------
def compose(
    template: str = "tabular_binary",
    data: str = "",
    outcome: str = "",
    features: str = "",
    time: str = "",
    event: str = "",
    plan_id: str = "",
    run: RunContext | None = None,
) -> Result:
    """按模板生成一份方案文件，并把变量替换成自己的列名。

    产出的 JSON 就是论文里的 Analysis plan：评审要"预定义分析"时，给的是这份文件，
    而不是回忆里的一套流程。
    """
    res = Result.create("方案编排", run, template=template)
    if template not in TEMPLATES:
        raise ValueError(f"没有模板 {template}；可选：{sorted(TEMPLATES)}")

    variables: dict = {}
    if outcome:
        variables["outcome"] = outcome
    if features:
        variables["features"] = _split(features)
    if time:
        variables["time"] = time
    if event:
        variables["event"] = event

    spec = build(template, data=data or None, solution_id=plan_id or None, **variables)
    problems = spec.validate()

    out = res.run.dir / "plan" / f"{spec.id}.solution.json"
    spec.save(out)

    res.add_table("步骤", _step_table(spec))
    res.add_table("变量", _var_table(spec))
    if problems:
        res.add_table("校验问题", pd.DataFrame({"问题": problems}))
        res.warn(f"方案有 {len(problems)} 处校验问题，建议先跑「方案体检」再执行")

    res.add_text(f"方案文件：{out}")
    res.add_text(
        "下一步：① 用「方案体检」核对列名与环节是否齐；② 用「逐步执行」跑；"
        "③ 改了变量就重新生成一份并保留旧版本 —— 论文里的 Analysis plan 应该是执行前定稿的那一版。"
    )
    res.add_metric("步骤数", len(spec.steps))
    res.save()
    return res


# ---------------------------------------------------------------------------
# 2) 方案体检
# ---------------------------------------------------------------------------
def lint_plan(plan: str = "", data: str = "", run: RunContext | None = None) -> Result:
    """执行前挑错：列名、调用路径、依赖、缺失环节。

    重点不在语法，而在"评审会问但方案里没写"的东西：预测模型没有校准与 DCA、
    生存分析没有 PH 假设、变量名和实际表对不上。
    """
    if not plan:
        raise ValueError("请填写方案文件路径（先用「方案编排」生成）")
    path = _resolve_path(plan)
    if not path.exists():
        raise ValueError(f"找不到方案文件：{plan}")

    res = Result.create("方案体检", run)
    spec = SolutionSpec.load(path)
    issues: list[dict] = []

    def add(level: str, where: str, problem: str, fix: str) -> None:
        issues.append({"级别": level, "位置": where, "问题": problem, "怎么改": fix})

    for p in spec.validate():
        add("高", "方案", p, "按提示补齐或改掉再执行")

    # 调用路径能否解析（写错一个字母，跑到那一步才炸）
    for s in spec.steps:
        mod, _, attr = s.call.rpartition(".")
        try:
            __import__(mod)
        except Exception as exc:  # noqa: BLE001
            add("高", s.id, f"调用模块无法导入：{s.call}（{type(exc).__name__}）",
                "检查点路径拼写，或该模块依赖未安装")
            continue
        import importlib

        if not hasattr(importlib.import_module(mod), attr):
            add("高", s.id, f"模块 {mod} 里没有 {attr}", "检查函数名")

    # 列名与数据
    data_path = data or spec.data or ""
    cols = _csv_columns(str(_resolve_path(data_path))) if data_path else []
    if data_path and not cols:
        add("高", "数据", f"读不到数据或没有表头：{data_path}", "确认路径与编码（UTF-8/GBK）")
    if cols:
        for k in COL_VARS:
            v = spec.vars.get(k)
            if isinstance(v, str) and v and v not in cols:
                add("高", k, f"列「{v}」不在数据里", f"数据可用列：{cols[:8]}…")
        for k in LIST_VARS:
            for v in _split(spec.vars.get(k)):
                if v not in cols:
                    add("高", k, f"列「{v}」不在数据里", "变量名要与表头完全一致（含空格与大小写）")

    # 环节完整性：按任务类型看该有的步骤在不在
    calls = " ".join(s.call.lower() for s in spec.steps)
    if spec.task == "binary":
        for key, label in BINARY_MUST:
            if key not in calls:
                add("中", "环节", f"没有「{label}」环节",
                    "预测模型类论文通常被要求同时报区分度、校准与临床净获益")
    if spec.task == "survival" and not any(k in calls for k in ("cox", "ph")):
        add("中", "环节", "没有 Cox 或 PH 假设检验", "生存分析至少要给 HR 与 PH 假设结果")

    # 顺序：筛选必须在划分之后。两种情形要分开说 ——
    # 建模步骤自带 test_size 时，"没有划分"是假象，真正的问题是划分发生在筛选之后。
    has_split_step = any("split" in s.call.lower() for s in spec.steps)

    def _splits_inside(call: str) -> bool:
        """建模函数是否自带 test_size（划分发生在它内部，而不是方案里）。"""
        try:
            import inspect

            from .runner import _resolve

            return "test_size" in inspect.signature(_resolve(call)).parameters
        except Exception:  # noqa: BLE001
            return False

    model_splits = any("train" in s.call.lower() and _splits_inside(s.call)
                       for s in spec.steps)
    has_select = any(k in calls for k in ("select", "lasso", "uni_multivar"))
    if has_select and not has_split_step:
        if model_splits:
            add("高", "顺序", "变量筛选在建模之前，而划分发生在建模步骤内部",
                "筛选用的是全体样本（含测试集），AUC 会虚高；把筛选放到划分之后，"
                "或先单独跑一个 split 步骤再分别建方案")
        else:
            add("中", "顺序", "有变量筛选但方案里没有数据划分",
                "筛选只在训练集做；没有划分就筛选等于用全体样本定变量")

    res.add_table("问题清单", pd.DataFrame(issues) if issues else pd.DataFrame(
        [{"级别": "—", "位置": "全部", "问题": "未发现结构性问题", "怎么改": "可以直接执行"}]))
    res.add_table("步骤", _step_table(spec))

    hi = sum(1 for i in issues if i["级别"] == "高")
    mid = sum(1 for i in issues if i["级别"] == "中")
    res.add_metric("高优先", hi)
    res.add_metric("中优先", mid)
    res.add_text(
        f"方案「{spec.name}」共 {len(spec.steps)} 步：高优先 {hi} 条、中优先 {mid} 条。"
        + ("高优先问题会让执行在第几步直接失败，先清掉。" if hi
           else "结构上可通过，去「逐步执行」；执行后仍要回头核对产物是否就是论文要的表。")
    )
    res.save()
    return res


# ---------------------------------------------------------------------------
# 3) 逐步执行
# ---------------------------------------------------------------------------
def run_plan(plan: str = "", force: bool = False, run: RunContext | None = None) -> Result:
    """按方案跑，每步留痕；已成功的步骤默认跳过（断点续跑）。

    ``force=True`` 强制全部重跑。**改一个参数不必从特征筛选重来**，
    但反过来也要注意：跳过的是"成功过"的步骤，改了上游参数却不 force，
    下游用的仍是旧产物 —— 这是续跑机制最容易被误解的地方。
    """
    if not plan:
        raise ValueError("请填写方案文件路径")
    path = _resolve_path(plan)
    if not path.exists():
        raise ValueError(f"找不到方案文件：{plan}")

    res = Result.create("逐步执行", run)
    spec = SolutionSpec.load(path)
    workdir = _solution_home() / spec.id
    fp = _fingerprint(spec)

    # 内容变了就不能续跑：旧状态属于上一版方案
    state_path = workdir / "state.json"
    if state_path.exists():
        try:
            old = json.loads(state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            old = {}
        old_fp = old.get("spec_hash")
        if old_fp and old_fp != fp:
            backup = workdir / f"state.{time.strftime('%Y%m%d-%H%M%S')}.json"
            state_path.rename(backup)
            res.add_text(f"方案内容与上次运行不同（指纹 {old_fp} → {fp}），"
                         f"旧状态已备份为 {backup.name}，本次按全量执行。")
            force = True
        elif not old_fp:
            res.warn("该方案有旧运行记录但没有内容指纹（早期版本），无法判断是否同一版；"
                     "本次按现有方案执行，必要时勾选「强制重跑」")

    runner = SolutionRunner(spec, workdir=workdir, use_id_subdir=False, verbose=False)

    before = runner.status()
    done_before = int((before["状态"] == "success").sum()) if len(before) else 0

    out = runner.run_all(force=bool(force), stop_on_error=False)
    status = runner.status()
    compact = _compact_status(status)
    res.add_table("步骤状态", compact)
    res.run.path("solution").mkdir(parents=True, exist_ok=True)
    compact.to_csv(res.run.path("solution", "status.csv"), index=False, encoding="utf-8-sig")

    # 指纹写回状态：下次续跑据此判断是不是同一版方案
    try:
        st = runner.state()
        st["spec_hash"] = fp
        runner._save_state(st)  # noqa: SLF001 —— 状态文件本就是 runner 的私有格式
    except (OSError, AttributeError):
        pass

    total = len(status)
    ok = int((status["状态"] == "success").sum())
    failed = compact[compact["状态"] == "failed"]
    skipped = int((status["状态"] == "skipped").sum())
    res.add_metric("成功", ok)
    res.add_metric("失败", len(failed))
    res.add_metric("跳过(可选步骤)", skipped)
    res.add_text(f"运行目录：{workdir}")
    if done_before and not force:
        res.add_text(f"续跑：进入时已有 {done_before} 步成功，本次未强制重跑的部分直接复用旧产物。")

    if len(failed):
        res.warn("失败步骤：" + "、".join(failed["步骤"].tolist()[:5])
                 + "；日志在 " + str(workdir / "logs"))
        res.add_table("失败详情", failed[["步骤", "错误"]])
    if ok == total:
        res.add_text("全部步骤成功。下一步用「结果汇总」生成状态表与 Methods 骨架。")
    res.add_text(
        "改了上游参数要重跑时，用 force=true 全量重来；只改下游才适合续跑 —— "
        "否则下游吃的是旧产物，数字与方案对不上。"
    )
    res.save()
    return res


# ---------------------------------------------------------------------------
# 4) 结果汇总与 Methods 骨架
# ---------------------------------------------------------------------------
def plan_report(plan: str = "", run: RunContext | None = None) -> Result:
    """汇总方案运行：每步状态、产物文件、Methods 骨架（不含任何结果数字）。

    Methods 只陈述"用了什么方法、按什么顺序"，不写 AUC、不写 P 值。
    这些数字必须从产物里取，否则换数据后句子不会跟着变。
    """
    if not plan:
        raise ValueError("请填写方案文件路径")
    path = _resolve_path(plan)
    if not path.exists():
        raise ValueError(f"找不到方案文件：{plan}")

    res = Result.create("结果汇总", run)
    spec = SolutionSpec.load(path)
    workdir = _solution_home() / spec.id
    if not (workdir / "state.json").exists():
        raise ValueError(f"方案「{spec.id}」还没有运行记录，先跑「逐步执行」")

    runner = SolutionRunner(spec, workdir=workdir, use_id_subdir=False, verbose=False)
    status = runner.status()
    compact = _compact_status(status)
    res.add_table("步骤状态", compact)

    art = _artifacts(status)
    if len(art):
        res.add_table("产物", art)
    res.add_metric("图", int((art["类型"] == "图").sum()) if len(art) else 0)
    res.add_metric("表", int((art["类型"] == "表").sum()) if len(art) else 0)

    done = compact[compact["状态"] == "success"]
    pend = compact[compact["状态"].isin(["pending", "running"])]
    bad = compact[compact["状态"] == "failed"]

    # Methods 骨架：只写方法与顺序
    lines = []
    for i, s in enumerate(spec.steps, start=1):
        desc = s.desc or s.call
        if s.id in set(done["步骤"]):
            lines.append(f"{i}. {desc}")
    methods = ("统计分析与建模按预定义方案执行：" + "；".join(lines) + "。"
               "全部步骤由同一份方案文件驱动，可逐步复跑。")
    res.add_text(methods)
    res.add_text("这段只描述方法，不含结果数字；AUC/HR/P 值请从上面「产物」里的表取，别手抄错。")

    if len(pend):
        res.warn(f"还有 {len(pend)} 步未完成：" + "、".join(pend["步骤"].tolist()[:5])
                 + "；Methods 只覆盖已成功的步骤")
    if len(bad):
        res.warn(f"{len(bad)} 步失败，Methods 里不要写这些步骤，先把它们跑通")

    res.add_text("下一步：到「投稿交付」做产物清单与素材体检，再把方案文件随复现包一起归档。")
    res.add_metric("完成步数", len(done))
    res.add_metric("总步数", len(status))
    res.save()
    return res
