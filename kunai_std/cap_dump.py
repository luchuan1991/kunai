"""能力清单导出：把 registry 里的 185 个命令连同函数签名导成 JSON，供前端生成表单。

为什么在子进程里导出
------------------
前端服务（webapp）可能跑在没装 torch 的解释器里；而 ``CAPABILITIES.load()`` 要导入
真正的实现模块。导出交给「有 torch 的那个解释器」做，webapp 只读缓存 JSON。

用法::

    python -m kunai_std.cap_dump            # 打印 JSON
    python -m kunai_std.cap_dump --out x.json
"""
from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path


def _jsonable(v):
    if v is inspect.Parameter.empty:
        return {"kind": "empty"}
    if isinstance(v, (str, int, float, bool)) or v is None:
        return {"kind": "value", "value": v}
    return {"kind": "repr", "value": repr(v)[:120]}


def _annotation(a) -> str:
    if a is inspect.Parameter.empty:
        return ""
    if isinstance(a, str):
        return a
    return getattr(a, "__name__", str(a).replace("typing.", ""))


#: 原始入口 → 扁平适配器入口（前端按后者出表单；前者参数里套 cfg，无法直接填）
REPLACE = {
    "kunai_std.dl.train:train_image_classifier": "kunai_std.adapters:dl_train",
    "kunai_std.dl.predict:predict_folder": "kunai_std.adapters:dl_predict",
    "kunai_std.dl.features:extract_features": "kunai_std.adapters:dl_features",
    "kunai_std.dl.gradcam:gradcam": "kunai_std.adapters:dl_gradcam",
    "kunai_std.dl.segmentation:train_segmenter": "kunai_std.adapters:dl_seg_train",
    "kunai_std.dl.segmentation:segment_folder": "kunai_std.adapters:dl_seg_predict",
    # 这两个原入口的参数网页端根本表达不了：list_modules 的 family 被当成 GLM 分布族，
    # enhance 要传已构造的 nn.Module（前端给的是 rf/xgb 这些表格模型名）
    "kunai_std.dl.pnp:list_modules": "kunai_std.adapters:dl_list_modules",
    "kunai_std.dl.pnp:enhance": "kunai_std.adapters:dl_enhance",
    "kunai_std.radiomics.pipeline:run_pipeline": "kunai_std.adapters:radiomics_run",
    "kunai_std.radiomics.features:extract_case": "kunai_std.adapters:radiomics_extract",
    # merge_datasets 的 frames 是 DataFrame 列表，前端只会上传两份表 → 换扁平适配器
    "kunai_std.stats.merge:merge_datasets": "kunai_std.adapters:stats_merge",
    # train/valid/test 三个参数都是 DataFrame，网页端只有"一份数据 + 可选第二份"，
    # 直接暴露会渲染成文本框、填列名必报错 → 换成自动拆分的扁平适配器
    "kunai_std.stats.predflow:validate_cox_prediction": "kunai_std.adapters:cox_pred_val",
}


def dump() -> dict:
    import inspect as _inspect

    from .adapters import ADAPTERS
    from .core.registry import CAPABILITIES, LINES

    caps = []
    for c in CAPABILITIES:
        item = {
            "line": c.line, "line_cn": LINES.get(c.line, c.line),
            "name": c.name, "entry": c.entry, "desc": c.desc, "needs": list(c.needs),
            "params": [], "error": None,
        }
        try:
            fn = c.load()
            sig = _inspect.signature(fn)
            for pname, p in sig.parameters.items():
                if p.kind in (inspect.Parameter.VAR_KEYWORD, inspect.Parameter.VAR_POSITIONAL):
                    continue
                # 运行时注入的对象不是用户输入：表单里既填不出来，填成字符串还会把
                # 默认对象顶掉（agent.loop 的 client/registry 就是这样暴露在外的）
                if pname in ("run", "args", "kwargs", "self", "cls",
                             "client", "registry", "cfg", "ctx", "preset"):
                    continue
                _ann = _annotation(p.annotation)
                if any(k in _ann for k in ("RunContext", "LLMClient", "ToolRegistry")):
                    continue
                item["params"].append({
                    "name": pname,
                    "annotation": _ann,
                    "default": _jsonable(p.default),
                    "required": p.default is inspect.Parameter.empty,
                })
        except Exception as exc:  # 缺依赖/导入失败：仍然列出来，标记不可用
            item["error"] = f"{type(exc).__name__}: {str(exc)[:120]}"
        item["flat_entry"] = REPLACE.get(c.entry)
        caps.append(item)

    # 适配器也要列出来，前端才知道扁平入口的签名
    replaces = {v: k for k, v in REPLACE.items()}
    for name, meta in ADAPTERS.items():
        entry = f"kunai_std.adapters:{name}"
        item = {"line": meta["line"], "line_cn": LINES.get(meta["line"], meta["line"]),
                "name": name, "entry": entry, "desc": meta["desc"], "needs": [],
                "params": [], "error": None, "flat_entry": None, "adapter": True,
                "replaces": replaces.get(entry)}
        try:
            fn = meta["fn"]
            for pname, p in inspect.signature(fn).parameters.items():
                if p.kind in (inspect.Parameter.VAR_KEYWORD, inspect.Parameter.VAR_POSITIONAL):
                    continue
                item["params"].append({
                    "name": pname, "annotation": _annotation(p.annotation),
                    "default": _jsonable(p.default),
                    "required": p.default is inspect.Parameter.empty,
                })
        except Exception as exc:
            item["error"] = f"{type(exc).__name__}: {str(exc)[:120]}"
        caps.append(item)
    return {"lines": LINES, "caps": caps}


def main(argv: list[str] | None = None) -> int:
    argv = argv or sys.argv[1:]
    out = None
    if "--out" in argv:
        out = Path(argv[argv.index("--out") + 1])
    payload = dump()
    text = json.dumps(payload, ensure_ascii=False, default=str)
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"已写出 {out}（{len(payload['caps'])} 条能力）")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
