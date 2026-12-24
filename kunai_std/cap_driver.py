"""通用能力驱动（webapp 子进程入口）：按 registry 的 ``module:func`` 调用任意命令。

与 :mod:`kunai_std.gaps_driver` 的区别
------------------------------------
gap 驱动只认 13 条缺口的固定入口；这个驱动认 **任何** registry 能力，负责三件事：

1. **注入数据**：把上传的 CSV 读成 DataFrame 传给 ``df``/``df1``/``df2`` 参数；
2. **类型纠偏**：前端表单全是字符串，按函数注解转成 int/float/bool/list[str]；
3. **结果归一**：Result / DataFrame / dict 都转成同一份 manifest（见 ``manifest.py``）。

安全边界：只接受 ``entry``，且必须能在 registry 里查到 —— 不接受任意 module 字符串。
"""
from __future__ import annotations

import contextlib
import importlib
import io
import json
import sys
import time
import traceback
from pathlib import Path

from .manifest import result_manifest, value_manifest, write_manifest


def _emit(tag: str, payload: dict) -> None:
    sys.stdout.write(f"@@{tag} {json.dumps(payload, ensure_ascii=False, default=str)}\n")
    sys.stdout.flush()


def _emit_log(msg: str, **kv) -> None:
    payload = {"t": time.strftime("%H:%M:%S"), "msg": msg}
    payload.update(kv)
    _emit("LOG", payload)


def _load_df(path: str | None):
    """读输入表：统一走 ``kunai_std.core.io.read_table``。

    以前这里自己写了个简化版（utf-8 → gbk 两次尝试），和主流程用的 read_table
    不是同一套：列名两端的空格不去掉、``NA``/``-``/``无`` 这些缺失记号不统一，
    结果同一张表在"选列名"接口和"跑统计"驱动里列名不一致，用户看到"列不存在"。
    """
    if not path:
        return None
    from .core.io import read_table

    return read_table(path)


def _is_num(x) -> bool:
    """能不能安全转成数字（"0.02" 能，"女" 不能 —— 后者不许被强行转成 float）。"""
    if isinstance(x, (int, float)) and not isinstance(x, bool):
        return True
    try:
        float(str(x))
        return True
    except (TypeError, ValueError):
        return False


def _coerce(value, annotation: str):
    """按注解把前端传来的值转成正确类型。转换失败就原样返回，让函数自己报错。"""
    if value is None:
        return None
    ann = (annotation or "").replace(" ", "")
    try:
        if "list[list" in ann or "list[list" in (annotation or ""):
            # 嵌套列表（如多模型策略的分层协变量）表单只能给字符串，
            # 按逗号拆会把它拆坏，交给函数自己按 "|" 解析
            return value
        if isinstance(value, (list, tuple)) and "list[" in ann:
            # 联合注解（``str | list[str]``）的字符串以 "str" 开头，会先命中下面的
            # "str in ann" 分支，把列表 str() 成 "['收缩压_基线']" 当列名用，
            # 报"缺少必需列"却看不出原因。前端多选传的就是列表，这里直接放行。
            items = list(value)
            if "float" in ann or "int" in ann:
                cast = float if "float" in ann else int
                items = [cast(float(x)) if _is_num(x) else x for x in items]
            return items
        if ann.startswith("list[") or ann.startswith("tuple["):
            if isinstance(value, str):
                items = [x.strip() for x in value.replace("，", ",").split(",") if x.strip()]
            elif isinstance(value, (list, tuple)):
                items = list(value)
            else:
                items = [value]
            # tuple[float, float] / list[float] 是数值序列（轴范围 0,48；P 值坐标
            # 0.02,0.06；风险表时点 0,12,24）。只拆成字符串的话，下游 f"{b:g}"
            # 会直接抛 "Unknown format code 'g' for object of type 'str'"。
            if "float" in ann or "int" in ann:
                cast = float if "float" in ann else int
                items = [cast(float(x)) if _is_num(x) else x for x in items]
            return items
        if "bool" in ann:
            if isinstance(value, str):
                return value.strip().lower() in ("1", "true", "yes", "on", "是")
            return bool(value)
        if "int" in ann and "print" not in ann:
            return int(float(value))
        if "float" in ann:
            return float(value)
        if "Path" in ann or "str" in ann:
            return None if value == "" else str(value)
    except (TypeError, ValueError):
        return value
    return value


def _column_for(df, val, ann: str):
    """注解是 Series/ndarray 的参数，前端传的是列名 —— 换成该列数据。

    这类入口的签名收的是数组而不是列名（预测概率、真实标签、孟德尔随机化的
    bx/sx/sy、各种 y_cal/prob_cal）。不换就会把 "prob" 这个字符串当成一整列
    数据往下传，报出来的是"无法识别为二分类（示例取值：['prob']）"，
    看着像数据有问题，其实是参数没绑上。
    """
    if df is None or not isinstance(val, str) or not val:
        return None
    low = (ann or "").lower()
    if "series" not in low and "ndarray" not in low and "array" not in low:
        return None
    if val not in df.columns:
        return None
    return df[val] if "series" in low else df[val].to_numpy()


def run(spec: dict) -> int:
    from .core.registry import find, find_entry

    entry = str(spec.get("entry") or "").strip()
    params = dict(spec.get("params") or {})
    manifest_path = spec.get("manifest")
    name = spec.get("name") or entry.split(":")[-1]
    line = spec.get("line") or ""

    # 必须按 entry 精确查：find() 是按动作名，ml.train 与 dl.train 会撞名
    cap = find_entry(entry) if entry else None
    fn = None
    if cap is not None:
        fn = cap.load()
    elif entry.startswith("kunai_std.adapters:"):
        # 扁平适配器（dl_train / radiomics_run / stats_merge）不在 registry 里，
        # 只作为 REPLACE 的 flat_entry 出现在能力目录中；这里必须单独放行，
        # 否则网页端点了就是"未注册的能力"
        from .adapters import ADAPTERS

        item = ADAPTERS.get(entry.split(":")[-1])
        if item is not None:
            fn = item["fn"]
    elif entry:
        # 兼容旧链接：按动作名再查一次（撞名时可能是另一条线，仅作兜底）
        try:
            fn = find(entry.split(":")[-1]).load()
        except KeyError:
            fn = None
    if fn is None:
        _emit("ERROR", {"error": f"registry 里没有这个入口：{entry}"})
        return 2

    # 图库卡片「图形设置」：字号倍率与配色主题。必须在调 fn 之前生效，
    # 因为各绘图入口内部的 style() 会读这两个全局状态。
    style_spec = dict(spec.get("style") or {})
    if style_spec:
        from .core.io import set_user_style
        th = style_spec.get("theme")
        if th:
            from .core.theme import use as _use_theme
            try:
                _use_theme(th)
                _emit_log(f"配色：{th}", stage="style")
            except Exception as exc:
                _emit_log(f"配色 {th} 不可用，沿用默认（{type(exc).__name__}）", stage="style")
        set_user_style(font_scale=style_spec.get("font_scale"))

    import inspect

    sig = inspect.signature(fn)
    kwargs: dict = {}
    df = _load_df(spec.get("data"))
    df2 = _load_df(spec.get("data2"))
    _emit_log(f"调用 {entry}", stage="start")
    if df is not None:
        _emit_log(f"数据：{df.shape[0]} 行 × {df.shape[1]} 列", stage="data")

    for pname, p in sig.parameters.items():
        ann = getattr(p.annotation, "__name__", str(p.annotation)) if p.annotation is not inspect.Parameter.empty else ""
        ann = "" if ann == "_empty" else ann
        if p.kind in (p.VAR_KEYWORD, p.VAR_POSITIONAL):
            continue
        if pname in ("run",):
            continue
        if pname in params:
            val = params[pname]
            # 声明为 DataFrame 的参数（flows/edges/values/expr 等）允许前端传路径：
            # 图库里用户只会「上传一个文件」，不会理解"参数要 DataFrame"这回事。
            if entry == "kunai_std.causal.mr:multivariable_ivw" and pname in ("bx", "sx") and df is not None:
                # 多暴露需要二维矩阵，兼容旧表单提交单个列名。
                columns = [val] if isinstance(val, str) else val
                kwargs[pname] = df[columns].to_numpy()
            elif "DataFrame" in ann and isinstance(val, str) and val:
                kwargs[pname] = _load_df(val)
            else:
                bound = _column_for(df, val, ann)
                kwargs[pname] = bound if bound is not None else _coerce(val, ann)
        elif pname in ("df", "df1", "data") and df is not None:
            kwargs[pname] = df
        elif pname == "df2" and df2 is not None:
            kwargs[pname] = df2
        elif pname == "data" and spec.get("data"):
            kwargs[pname] = spec["data"]
    missing = [n for n, p in sig.parameters.items()
               if p.default is inspect.Parameter.empty and n not in kwargs
               and p.kind not in (p.VAR_KEYWORD, p.VAR_POSITIONAL, p.KEYWORD_ONLY)]
    if missing:
        _emit("ERROR", {"error": f"缺少必填参数：{', '.join(missing)}"})
        return 2

    _emit_log(f"参数：{json.dumps({k: (v.shape if hasattr(v, 'shape') else v) for k, v in kwargs.items()}, ensure_ascii=False, default=str)[:300]}",
              stage="params")

    t0 = time.time()
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            res = fn(**kwargs)
    except Exception as exc:
        for line_txt in buf.getvalue().splitlines()[-20:]:
            _emit_log(line_txt, stage="stdout")
        tb = traceback.format_exc().strip().splitlines()[-6:]
        _emit("ERROR", {"error": f"{type(exc).__name__}: {exc}", "traceback": tb})
        return 3
    elapsed = time.time() - t0

    for line_txt in buf.getvalue().splitlines()[-40:]:
        if line_txt.strip():
            _emit_log(line_txt, stage="stdout")

    from .core.result import Result

    if isinstance(res, Result):
        payload = result_manifest(res, name=name, line=line, elapsed=elapsed, params=params)
    else:
        payload = value_manifest(res, name=name, line=line, elapsed=elapsed, params=params)
    # 把参数写进 run 目录：metrics.json 只有结果，没有"怎么跑出来的"。
    # 复现包要靠这份 params.json 才能复原命令；旧运行缺这份文件时如实标注。
    try:
        run_dir = payload.get("run_dir")
        if run_dir:
            Path(run_dir, "params.json").write_text(
                json.dumps(params, ensure_ascii=False, indent=1, default=str),
                encoding="utf-8")
    except (OSError, TypeError):
        pass

    write_manifest(payload, manifest_path)
    _emit_log(f"完成，用时 {elapsed:.2f}s", stage="done")
    _emit("RESULT", payload)
    return 0


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="通用能力驱动（给 webapp 用）")
    ap.add_argument("--spec", required=True, help="spec JSON 文件")
    args = ap.parse_args(argv)
    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    return run(spec)


if __name__ == "__main__":
    raise SystemExit(main())
