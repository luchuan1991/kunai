"""方案执行器：按步骤跑、断点续跑、每步留痕。

三条硬规则
----------
1. **一步一状态**：``state.json`` 里记 ``pending/running/success/failed/skipped``，
   任何时刻都能回答"跑到哪了、上一步的产物在哪、为什么挂了"
2. **续跑不重算**：已成功的步骤默认跳过；``force=True`` 才强制重跑，
   改一个建模参数不必从特征筛选开始
3. **失败有上下文**：异常连同 traceback 写进 ``logs/<step>.log``，
   不在终端只留一行 "Error"

参数传递
--------
步骤的 ``params`` 里 ``{name}`` 由 :meth:`SolutionSpec.render` 替换成 ``vars`` 的值。
若第一个参数是 DataFrame（函数签名里叫 ``df``/``data``/``frame``），自动注入数据；
若参数里给了 ``_as_object``（点路径），则用其余参数构造该对象并作为首个位置参数——
影像组学配置这类 dataclass 只能这么传。
"""
from __future__ import annotations

import importlib
import inspect
import json
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from .spec import SolutionSpec, StepSpec

_DF_ARGS = {"df", "data", "frame", "table"}


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _resolve(path: str):
    """``"kunai_std.stats.table1"`` → 可调用对象。"""
    mod, _, attr = path.rpartition(".")
    if not mod:
        raise ValueError(f"call 必须是点路径：{path!r}")
    try:
        module = importlib.import_module(mod)
    except ImportError as exc:
        raise ImportError(f"无法导入 {mod}：{exc}") from exc
    if not hasattr(module, attr):
        raise AttributeError(f"{mod} 里没有 {attr}")
    return getattr(module, attr)


class SolutionRunner:
    """执行一条 :class:`SolutionSpec`。"""

    def __init__(
        self,
        spec: SolutionSpec,
        workdir: str | Path | None = None,
        seed: int = 42,
        verbose: bool = True,
        use_id_subdir: bool = True,
    ) -> None:
        self.spec = spec
        base = Path(workdir or "solution_runs").resolve()
        # 服务端已经按 run_id 建好目录时传 use_id_subdir=False，避免 <run>/<方案>/<产物> 多套一层
        self.workdir = (base / spec.id) if use_id_subdir else base
        self.workdir.mkdir(parents=True, exist_ok=True)
        (self.workdir / "logs").mkdir(exist_ok=True)
        self.seed = seed
        self.verbose = verbose
        self._df: pd.DataFrame | None = None
        # 方案级配色：config.yaml 里的 display.colors 优先于全局默认，
        # 这样同一篇论文的图在不同机器上出图颜色一致
        pal = (spec.meta or {}).get("palette")
        if pal:
            from ..core import theme

            theme.use(pal)
            self.palette_note = theme.describe()
        else:
            self.palette_note = "palette=全局默认"

    # -- 状态 -------------------------------------------------------------
    @property
    def state_path(self) -> Path:
        return self.workdir / "state.json"

    def state(self) -> dict:
        if self.state_path.exists():
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        return {"spec_id": self.spec.id, "name": self.spec.name,
                "updated": _now(), "steps": {}}

    def _save_state(self, st: dict) -> None:
        st["updated"] = _now()
        self.state_path.write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")

    def status(self) -> pd.DataFrame:
        """每步状态一览（命令行与门户都吃这张表）。"""
        st = self.state()
        rows = []
        for s in self.spec.steps:
            rec = st["steps"].get(s.id, {})
            rows.append({
                "步骤": s.id,
                "说明": s.desc or s.call,
                "状态": rec.get("status", "pending"),
                "耗时(s)": rec.get("duration"),
                "结果": rec.get("summary", ""),
                "错误": rec.get("error", ""),
            })
        return pd.DataFrame(rows)

    # -- 数据 -------------------------------------------------------------
    def data(self) -> pd.DataFrame:
        """按需读一次数据并缓存（大表反复读会拖慢整条流程）。"""
        if self._df is not None:
            return self._df
        if not self.spec.data:
            raise ValueError("方案未指定 data；请设置 SolutionSpec.data 或改用纯计算步骤")
        path = Path(self.spec.data)
        if not path.is_absolute():
            path = (self.workdir.parent.parent / path) if not path.exists() else path
        if not path.exists():
            raise FileNotFoundError(f"数据文件不存在：{path}")
        self._df = pd.read_csv(path)
        return self._df

    # -- 执行 -------------------------------------------------------------
    def _log(self, step_id: str, text: str) -> None:
        with (self.workdir / "logs" / f"{step_id}.log").open("a", encoding="utf-8") as fh:
            fh.write(f"[{_now()}] {text}\n")

    def _prepare_args(self, step: StepSpec, func) -> tuple[list, dict]:
        params = self.spec.render(step.params)
        obj_path = params.pop("_as_object", None)
        args: list[Any] = []
        if obj_path:
            cls = _resolve(obj_path)
            args.append(cls(**params))
            return args, {}

        try:
            sig = inspect.signature(func)
            first = next(iter(sig.parameters.values()))
        except (TypeError, StopIteration, ValueError):
            first = None
        if first is not None and first.name in _DF_ARGS:
            args.append(self.data())
        return args, params

    def _record_result(self, step: StepSpec, out: Any) -> dict:
        """把返回值摘要成状态里的一行，同时保留完整产物路径。"""
        if out is None:
            return {"类型": "None"}
        if hasattr(out, "metrics") and hasattr(out, "run"):
            summary = {
                "类型": "Result",
                "run": str(out.run.dir),
                "指标": {k: v for k, v in list(out.metrics.items())[:8]},
                "表": list(getattr(out, "tables", {})),
                "图": [Path(p).name for p in getattr(out, "figures", [])][:6],
            }
            self._log(step.id, f"Result 落盘：{out.run.dir}")
            return summary
        if isinstance(out, pd.DataFrame):
            p = self.workdir / f"{step.id}.csv"
            out.to_csv(p, index=False, encoding="utf-8-sig")
            return {"类型": "DataFrame", "形状": list(out.shape), "文件": p.name}
        if isinstance(out, dict):
            p = self.workdir / f"{step.id}.json"
            p.write_text(json.dumps(out, ensure_ascii=False, indent=2, default=str),
                         encoding="utf-8")
            return {"类型": "dict", "键": list(out)[:8], "文件": p.name}
        return {"类型": type(out).__name__, "值": str(out)[:200]}

    def run_step(self, step_id: str, force: bool = False) -> dict:
        """跑单个步骤（含依赖检查），返回该步状态记录。"""
        step = self.spec.step(step_id)
        st = self.state()
        prev = st["steps"].get(step_id, {})
        if prev.get("status") == "success" and not force:
            return {**prev, "skipped": True}

        for dep in step.depends_on:
            dep_status = st["steps"].get(dep, {}).get("status")
            if dep_status != "success":
                raise RuntimeError(f"步骤 {step_id} 依赖的 {dep} 状态为 {dep_status or '未运行'}")

        started = time.time()
        st["steps"][step_id] = {"status": "running", "started": _now(), "call": step.call}
        self._save_state(st)
        if self.verbose:
            print(f"[{self.spec.id}] ▶ {step_id}  {step.call}")

        try:
            func = _resolve(step.call)
            args, kwargs = self._prepare_args(step, func)
            self._log(step_id, f"call={step.call} args={len(args)} kwargs={sorted(kwargs)}")
            out = func(*args, **kwargs)
            summary = self._record_result(step, out)
            rec = {"status": "success", "started": st["steps"][step_id]["started"],
                   "finished": _now(), "duration": round(time.time() - started, 2),
                   "call": step.call, "summary": json.dumps(summary, ensure_ascii=False)[:400],
                   "result": summary}
            if self.verbose:
                print(f"[{self.spec.id}] ✓ {step_id}  {rec['duration']}s")
        except Exception as exc:
            rec = {"status": "failed", "started": st["steps"][step_id]["started"],
                   "finished": _now(), "duration": round(time.time() - started, 2),
                   "call": step.call, "error": f"{type(exc).__name__}: {exc}"}
            self._log(step_id, traceback.format_exc())
            if self.verbose:
                print(f"[{self.spec.id}] ✗ {step_id}  {type(exc).__name__}: {exc}")
            if step.optional:
                rec["status"] = "skipped"
        st["steps"][step_id] = rec
        self._save_state(st)
        return rec

    def run_all(self, force: bool = False, stop_on_error: bool = True) -> dict:
        """按拓扑序跑完全部步骤；``stop_on_error=False`` 时出错继续跑后续依赖满足的步骤。"""
        problems = self.spec.validate()
        if problems:
            raise ValueError("方案校验未通过：\n- " + "\n- ".join(problems))

        results: dict[str, dict] = {}
        for step in self.spec.topo_order():
            try:
                results[step.id] = self.run_step(step.id, force=force)
            except Exception as exc:
                results[step.id] = {"status": "failed", "error": str(exc)}
                if stop_on_error:
                    break
        done = sum(1 for r in results.values() if r.get("status") == "success")
        return {"spec": self.spec.id, "steps": len(results), "success": done,
                "failed": [k for k, v in results.items() if v.get("status") == "failed"],
                "detail": results, "workdir": str(self.workdir)}

    # -- 报告 -------------------------------------------------------------
    def report(self) -> Path:
        """把状态表写成 markdown，放进方案目录，作为"这次跑了什么"的凭证。"""
        table = self.status()
        cols = list(table.columns)
        lines = [f"# {self.spec.name}", "",
                 f"- 方案 id：`{self.spec.id}`", f"- 任务：{self.spec.task}",
                 f"- 数据：`{self.spec.data}`", f"- 工作目录：`{self.workdir}`", "",
                 "| " + " | ".join(cols) + " |",
                 "|" + "|".join(["---"] * len(cols)) + "|"]
        # 不用 DataFrame.to_markdown：它依赖 tabulate，内网环境未必装
        for _, row in table.iterrows():
            cells = [str(row[c]).replace("|", "/").replace("\n", " ") for c in cols]
            lines.append("| " + " | ".join(cells) + " |")
        lines.append("")
        path = self.workdir / "report.md"
        path.write_text("\n".join(lines), encoding="utf-8")
        return path
