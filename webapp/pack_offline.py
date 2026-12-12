"""把一个训练任务打成**离线任务包**，供不能联网的机器执行。

为什么需要这个
--------------
医院/高校的内网机器通常只能经堡垒机人工登录，自动化 SSH 走不通；有些环境
连出网都不允许。这种情况下"点一下就跑"不成立，但研究还是要做。

离线包把整件事压成一个 zip：

    kunai-job/
      run.sh          一条命令跑完（自己找 python、自检依赖、落产物）
      job.py          纯 Python 源码，可读可改
      check_env.py    只报告不修改：python 版本、依赖、GPU 是否可用
      data/<原文件>    你的数据（可选，也可手动放）
      requirements.txt 精确版本，用于离线 wheel 安装
      manifest.json   模板 / 参数 / 数据 sha256 / 生成时间
      README.md       三步操作 + 常见故障

设计上的三个取舍
----------------
1. **不自动 pip install**。内网装不了包，脚本里写 install 只会让人白等。
   check_env.py 只报告缺什么，并给出离线 wheel 的做法。
2. **不写死解释器路径**。单位容器的 python 常常只在登录 shell 的 PATH 里
   （实测过 /root/miniconda3/bin/python），run.sh 依次尝试多个候选。
3. **产物必须落 outputs/**。回传时只拷这个目录，写别处等于白跑。
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
import zipfile
from pathlib import Path
from typing import Any

# 允许直接 `python webapp/pack_offline.py ...` 运行
_WEBAPP = Path(__file__).resolve().parent
if str(_WEBAPP) not in sys.path:
    sys.path.insert(0, str(_WEBAPP))

from app import compute_jobs as cj  # noqa: E402

#: 模板 → 离线环境需要的依赖（精确版本，来源 compute_service._STACK）
_DEPS: dict[str, list[str]] = {
    "tabular_ml": ["numpy==1.24.4", "pandas==2.0.3", "scikit-learn==1.3.2"],
    "image_classification": ["numpy==1.24.4", "torch==2.0.1"],
    "llm_lora": [
        "numpy==1.24.4",
        "torch==2.0.1",
        "transformers==4.44.2",
        "peft==0.13.2",
        "datasets==2.21.0",
    ],
}

RUN_SH = """#!/usr/bin/env bash
# 由 kunai 生成：一条命令跑完一次训练。
# 用法：  bash run.sh
# 产物：  outputs/metrics.json（回传时只拷 outputs/ 目录）
set -u

cd "$(dirname "$0")" || exit 1

echo "== 1/4 找 Python 解释器 =="
# 注意：所有环境变量都用 ${VAR:-} 展开。`set -u` + 未定义变量会让脚本在这里
# 直接退出（实测：非交互 shell 里 CONDA_PREFIX 不存在，报 unbound variable）。
PY=""
for c in python3 python /root/miniconda3/bin/python3 /root/miniconda3/bin/python \\
         "${HOME:-/root}/miniconda3/bin/python" "${CONDA_PREFIX:-/nonexistent}/bin/python"; do
  if command -v "$c" >/dev/null 2>&1; then PY="$c"; break; fi
  if [ -x "$c" ]; then PY="$c"; break; fi
done
if [ -z "$PY" ]; then
  echo "✗ 找不到 python。请在容器里确认解释器路径，或用：PY=/your/python bash run.sh"
  exit 127
fi
echo "   使用 $PY （$("$PY" -V 2>&1)）"

echo "== 2/4 检查依赖（只报告，不安装）=="
"$PY" check_env.py || true

echo "== 3/4 开始训练 =="
mkdir -p outputs
# 昇腾机器：先挂 npu_compat（它把 torch.cuda.* 映射到 torch.npu.*），
# 否则模板里的 torch.cuda.is_available() 恒为 False，几十小时的活会静默跑在 CPU 上。
if command -v npu-smi >/dev/null 2>&1 && [ -f npu_compat.py ]; then
  echo "   检测到 npu-smi，启用 NPU 适配（KUNAI_DEVICE=${KUNAI_DEVICE:-npu:0}）"
  export KUNAI_DEVICE="${KUNAI_DEVICE:-npu:0}"
  export PYTHONPATH=".:${PYTHONPATH:-}"
  "$PY" -c "import sys, runpy; import npu_compat; sys.argv=['job.py']; runpy.run_path('job.py', run_name='__main__')"
  RC=$?
else
  "$PY" job.py
  RC=$?
fi

echo "== 4/4 结束（退出码 $RC）=="
if [ -f outputs/metrics.json ]; then
  echo "---- outputs/metrics.json ----"
  cat outputs/metrics.json
  echo
else
  echo "⚠ 没有生成 outputs/metrics.json —— 检查上面的报错"
fi
exit "$RC"
"""

CHECK_ENV = '''"""环境自检：只报告，不修改。内网机器上先跑这个再跑训练。

用法：python check_env.py
"""
from __future__ import annotations

import platform
import sys

DEPS = {deps!r}

print("Python:", sys.version.split()[0], "|", platform.platform())
missing: list[str] = []
for spec in DEPS:
    name = spec.split("==")[0]
    mod = {{"scikit-learn": "sklearn", "peft": "peft"}}.get(name, name)
    try:
        m = __import__(mod)
    except ImportError:
        missing.append(spec)
        print(f"  ✗ {{spec}} 未安装")
        continue
    ver = getattr(m, "__version__", "?")
    print(f"  ✓ {{name}} {{ver}}（要求 {{spec.split('==')[-1]}}）")
    if "==" in spec and ver != spec.split("==")[-1]:
        print(f"    ⚠ 版本不一致。功能一般仍可用，但结果可能与预期不符")

try:
    import torch

    print("torch:", torch.__version__, "| cuda 可用:", torch.cuda.is_available(),
          "| 设备数:", torch.cuda.device_count() if torch.cuda.is_available() else 0)
    if torch.cuda.is_available():
        print("  GPU:", torch.cuda.get_device_name(0),
              f"| 显存 {{torch.cuda.get_device_properties(0).total_memory / 1024**3:.1f}} GB")
except ImportError:
    print("torch: 未安装（若这是表格任务，可忽略）")

# 昇腾：torch_npu 与 torch 是两个包，光有 torch 不代表能用 NPU
try:
    import torch_npu  # noqa: F401

    print("torch_npu:", torch_npu.__version__,
          "| npu 可用:", __import__("torch").npu.is_available(),
          "| 设备数:", __import__("torch").npu.device_count())
except ImportError:
    print("torch_npu: 未安装（只在昇腾机器上需要）")

if missing:
    print("\\n缺依赖。内网无法联网安装时，做法：")
    print("  1) 在有网的同版本机器上下载 wheel："
          "pip download -d wheels " + " ".join(missing))
    print("  2) 拷进内网后：pip install --no-index --find-links wheels " +
          " ".join(s.split('==')[0] for s in missing))
'''


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build(
    template_key: str,
    *,
    file_path: Path | None = None,
    params: dict[str, Any] | None = None,
    out_path: Path | None = None,
    include_data: bool = True,
) -> dict[str, Any]:
    """生成离线包，返回 ``{"zip": 路径, "files": [...], "size_mb": ...}``。"""
    if template_key not in cj.TEMPLATES:
        raise ValueError(f"未知模板：{template_key}（可选：{', '.join(cj.TEMPLATES)}）")
    tpl = cj.TEMPLATES[template_key]

    # 数据放进 data/ 子目录：与脚本分开，换数据集时不必重新打包
    data_name = ""
    if file_path is not None:
        p = Path(file_path)
        if not p.is_file():
            raise ValueError(f"数据文件不存在：{p}")
        data_name = f"data/{p.name}"
        # 先用占位名渲染，检查参数与模板是否匹配（不碰真数据）
        cj.validate(template_key, cj.render(template_key, params, data_name=data_name))

    py = cj.render(template_key, params, data_name=data_name or "data/REPLACE_ME.csv")

    stamp = time.strftime("%Y%m%d-%H%M%S")
    root = "kunai-job"
    default_out = Path.cwd() / f"kunai-job-{template_key}-{stamp}.zip"
    out = Path(out_path) if out_path else default_out
    out.parent.mkdir(parents=True, exist_ok=True)

    manifest = {
        "template": template_key,
        "label": tpl["label"],
        "params": params or {},
        "need_gpu": tpl["need_gpu"],
        "outputs": tpl["outputs"],
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "data": None,
        "deps": _DEPS.get(template_key, []),
        "note": "产物请从 outputs/ 回传；脚本与数据都在包内，不需要联网。",
    }
    if file_path is not None:
        p = Path(file_path)
        manifest["data"] = {
            "path": data_name,
            "bytes": p.stat().st_size,
            "sha256": _sha256(p),
            "included": bool(include_data),
        }

    readme = _readme(tpl, params or {}, data_name, include_data)

    added: list[str] = []
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, content in (
            (f"{root}/run.sh", RUN_SH),
            (f"{root}/job.py", py),
            (f"{root}/check_env.py", CHECK_ENV.format(deps=_DEPS.get(template_key, []))),
            (f"{root}/requirements.txt", "\n".join(_DEPS.get(template_key, [])) + "\n"),
            (f"{root}/manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2)),
            (f"{root}/README.md", readme),
        ):
            # 文本统一 LF：CRLF 会让 bash 把 `job.py\r` 当文件名
            data = content.replace("\r\n", "\n").encode("utf-8")
            zf.writestr(name, data)
            added.append(name)

        if include_data and file_path is not None:
            zf.write(Path(file_path), f"{root}/{data_name}")
            added.append(f"{root}/{data_name}")

        # 昇腾适配垫片：把仓库根的 npu_compat.py 一起带上。
        # 不带的话，昇腾机器上模板的 torch.cuda.is_available() 恒为 False，
        # 训练会静默降级到 CPU——不报错、只是慢几十倍，最难发现的一种错。
        npu = _WEBAPP.parent / "npu_compat.py"
        if npu.is_file():
            zf.write(npu, f"{root}/npu_compat.py")
            added.append(f"{root}/npu_compat.py")

    return {
        "zip": str(out),
        "files": added,
        "size_mb": round(out.stat().st_size / 1024 / 1024, 2),
        "manifest": manifest,
    }


def _readme(tpl: dict[str, Any], params: dict[str, Any], data_name: str,
            include_data: bool) -> str:
    gpu = "需要 GPU（CUDA）" if tpl["need_gpu"] else "CPU 即可，不需要显卡"
    params_txt = "\n".join(f"| `{k}` | `{v}` |" for k, v in params.items()) or "| — | 使用模板默认值 |"
    data_txt = (f"数据已包含：`{data_name}`" if include_data and data_name
                else "**数据未包含**：请把数据放到 `data/` 下，并确认文件名与 `job.py` 里的 `DATA` 一致")
    return f"""# {tpl['label']} · 离线任务包

生成时间：{__import__('time').strftime('%Y-%m-%d %H:%M:%S')}
算力要求：**{gpu}**

这个包是为**不能连接外网、只能人工登录**的机器准备的。整包拷进去就能跑，不需要下载任何东西。

## 三步

```bash
# 1) 拷进机器后解压
unzip kunai-job-*.zip && cd kunai-job

# 2) 先自检（只报告，不改环境）—— 缺什么会明确说
python check_env.py

# 3) 跑
bash run.sh
```

跑完产物在 `outputs/metrics.json`。**回传时只拷 `outputs/` 目录**，其余不用带回来。

## 这个任务在做什么

| 项 | 值 |
|---|---|
| 模板 | `{tpl['key']}` |
| 需要的数据 | {'；'.join(tpl.get('needs') or ['—'])} |
| 产物 | {'、'.join(tpl.get('outputs') or ['outputs/metrics.json'])} |

参数：

| 参数 | 取值 |
|---|---|
{params_txt}

{data_txt}

## 在昇腾（NPU）机器上跑

包内带了 `npu_compat.py`，`run.sh` 会在检测到 `npu-smi` 时自动启用。它把
`torch.cuda.*` 映射到 `torch.npu.*`，所以模板不用改。

但有三件事它做不到，遇到要改实现：

* `flash-attn` / `apex` 等编译期 CUDA 算子
* `torch.cuda.nccl` 多卡通信（NPU 用 HCCL，配置方式不同）
* CUDA Graph

另外昇腾上的 torch 是 `torch_npu`（配套的 torch 版本固定），**不能用 pip 装标准 torch**，
装错会让 NPU 直接不可用。`check_env.py` 会报 `torch_npu` 是否在、`npu` 是否可用。

强制走 CPU 复现结果：`KUNAI_DEVICE=cpu bash run.sh`。

## 常见故障

| 现象 | 原因与处理 |
|---|---|
| `找不到 python` | 容器里解释器不在 PATH。用 `PY=/opt/conda/bin/python bash run.sh` 显式指定 |
| `ModuleNotFoundError: torch` | 缺 torch。内网装不了就换一台有 torch 的机器，或按 `check_env.py` 末尾给的离线 wheel 做法 |
| `CUDA out of memory` | 改小 batch：编辑 `job.py` 顶部的 `BATCH`，或命令行传参重新打包 |
| `没有生成 outputs/metrics.json` | 训练中途报错了，看终端输出。脚本本身不会静默失败 |
| `bash: $'\\r': command not found` | 解压工具把行尾改成了 CRLF。用 `sed -i 's/\\r$//' run.sh` 修一次 |

## 合规提醒

如果数据含患者标识（姓名、住院号、检查号、日期），拷进任何共享机器前先脱敏。
`outputs/metrics.json` 里只有聚合指标，不含个体记录，可以安全回传。

## 包内文件

| 文件 | 用途 |
|---|---|
| `run.sh` | 一键运行（找解释器 → 自检 → 训练 → 报告产物） |
| `job.py` | 纯 Python 源码，可直接读懂、可直接改 |
| `check_env.py` | 环境自检，只读不写 |
| `manifest.json` | 模板、参数、数据 sha256（回传后可核对是否同一份数据） |
| `requirements.txt` | 精确版本，离线安装用 |
"""


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="把训练任务打成离线包（内网/堡垒机环境用）")
    ap.add_argument("--template", default="tabular_ml", choices=list(cj.TEMPLATES))
    ap.add_argument("--data", default="", help="数据文件路径；不给则包里只带脚本")
    ap.add_argument("--out", default="", help="输出 zip 路径；默认当前目录")
    ap.add_argument("--no-data", action="store_true", help="只打脚本，不含数据")
    ap.add_argument("--param", action="append", default=[], metavar="K=V",
                    help="模板参数，可重复：--param mode=3d --param epochs=5")
    args = ap.parse_args(argv)

    params: dict[str, Any] = {}
    for item in args.param:
        if "=" not in item:
            ap.error(f"--param 需要 K=V 形式，收到：{item}")
        k, v = item.split("=", 1)
        params[k.strip()] = v.strip()

    data = Path(args.data) if args.data else None
    if data is None and not args.no_data:
        print("提示：未指定 --data，将只打包脚本（数据需自行放入 data/）")

    info = build(
        args.template,
        file_path=data,
        params=params,
        out_path=Path(args.out) if args.out else None,
        include_data=bool(data) and not args.no_data,
    )
    print(f"已生成：{info['zip']}（{info['size_mb']} MB）")
    for f in info["files"]:
        print("  +", f)
    print("\n下一步：把 zip 拷进目标机器，解压后 `bash run.sh`。详见包内 README.md。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
