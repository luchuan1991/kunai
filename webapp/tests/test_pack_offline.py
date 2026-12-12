"""离线任务包：给「只能人工登录、不能出网」的机器用的交付形态。

来历：内网机器普遍要过堡垒机（多数还带 MFA 与会话审计），程序化 SSH 走不通，
于是「点一下就跑」不成立。离线包把脚本、依赖清单、自检放到一个 zip 里，
人工拷进去 `bash run.sh` 就能跑——不依赖任何网络连通。

这一组测试锁的是**踩过的坑**，不是覆盖率：
* `set -u` + 未定义环境变量 → 脚本在第 11 行直接退出（实测，CONDA_PREFIX）
* CRLF 行尾 → bash 把 `job.py\\r` 当文件名
* 数据 sha256 → 回传后要能核对是不是同一份数据
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
WEBAPP = REPO / "webapp"
if str(WEBAPP) not in sys.path:
    sys.path.insert(0, str(WEBAPP))

import pack_offline  # noqa: E402


@pytest.fixture()
def csv_data(tmp_path: Path) -> Path:
    p = tmp_path / "cohort.csv"
    rows = ["age,egfr,event"]
    for i in range(120):
        rows.append(f"{40 + i % 40},{10 + i % 90},{1 if i % 3 == 0 else 0}")
    p.write_text("\n".join(rows), encoding="utf-8")
    return p


def _unzip(zip_path: Path, dest: Path) -> Path:
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(dest)
    return dest / "kunai-job"


def test_package_contains_everything_needed_offline(tmp_path: Path, csv_data: Path) -> None:
    """包内必须自带：脚本、自检、依赖清单、说明、清单文件、数据。"""
    out = tmp_path / "job.zip"
    info = pack_offline.build("tabular_ml", file_path=csv_data, params={"target": "event"},
                              out_path=out)
    names = {Path(f).name for f in info["files"]}
    assert {"run.sh", "job.py", "check_env.py", "requirements.txt",
            "manifest.json", "README.md"} <= names
    assert "cohort.csv" in names


def test_run_sh_guards_undefined_vars(tmp_path: Path, csv_data: Path) -> None:
    """`set -u` 下不许出现裸 `$CONDA_PREFIX` / `$HOME`。

    实测：非交互 shell 里 CONDA_PREFIX 不存在，脚本在「找解释器」这一步就
    报 `unbound variable` 退出了——包看着完整，实际一行都跑不了。
    """
    out = tmp_path / "job.zip"
    pack_offline.build("tabular_ml", file_path=csv_data, out_path=out)
    root = _unzip(out, tmp_path / "x")
    sh = (root / "run.sh").read_text(encoding="utf-8")
    assert "set -u" in sh, "没有 set -u 就不可靠；有 set -u 就必须给变量兜底"
    for var in ("CONDA_PREFIX", "HOME"):
        assert f"${var}" not in sh.replace("${" + var, ""), (
            f"run.sh 里出现了裸 ${var}，set -u 下会直接退出")
        assert "${" + var + ":-" in sh, f"{var} 必须写成 ${{{var}:-默认值}}"


def test_no_crlf_anywhere(tmp_path: Path, csv_data: Path) -> None:
    """CRLF 会让 bash 把 `job.py\\r` 当文件名（报 can't open file 'job.py'）。"""
    out = tmp_path / "job.zip"
    pack_offline.build("tabular_ml", file_path=csv_data, out_path=out)
    with zipfile.ZipFile(out) as zf:
        for name in zf.namelist():
            if name.endswith((".sh", ".py", ".txt", ".md", ".json")):
                assert b"\r\n" not in zf.read(name), f"{name} 含 CRLF"


def test_manifest_records_data_hash(tmp_path: Path, csv_data: Path) -> None:
    """回传产物后要能核对「是不是同一份数据跑的」。"""
    import hashlib

    out = tmp_path / "job.zip"
    info = pack_offline.build("tabular_ml", file_path=csv_data, out_path=out,
                              params={"target": "event", "folds": 3})
    m = info["manifest"]
    assert m["data"]["sha256"] == hashlib.sha256(csv_data.read_bytes()).hexdigest()
    assert m["data"]["bytes"] == csv_data.stat().st_size
    assert m["params"]["folds"] == 3


def test_template_params_are_rendered(tmp_path: Path) -> None:
    """mode=3d 必须真的进到脚本里，不能只是记在 manifest 上。"""
    out = tmp_path / "img.zip"
    pack_offline.build("image_classification", params={"mode": "3d", "epochs": 4, "batch": 2},
                       out_path=out)
    root = _unzip(out, tmp_path / "x")
    src = (root / "job.py").read_text(encoding="utf-8")
    assert "3d" in src.splitlines()[1], "docstring 里应标出 3d"
    assert "EPOCHS = 4" in src and "BATCH = 2" in src


def test_unknown_template_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="未知模板"):
        pack_offline.build("not_a_template", out_path=tmp_path / "x.zip")


def test_dependency_versions_are_pinned(tmp_path: Path, csv_data: Path) -> None:
    """版本必须钉死：内网装不上、也不该在现场升级。"""
    out = tmp_path / "job.zip"
    pack_offline.build("tabular_ml", file_path=csv_data, out_path=out)
    root = _unzip(out, tmp_path / "x")
    lines = [ln for ln in (root / "requirements.txt").read_text().splitlines() if ln.strip()]
    assert lines and all("==" in ln for ln in lines), lines


def test_readme_states_compliance_and_outputs(tmp_path: Path, csv_data: Path) -> None:
    """README 必须写明：只回传 outputs/、含 PHI 要先脱敏。"""
    out = tmp_path / "job.zip"
    pack_offline.build("tabular_ml", file_path=csv_data, out_path=out)
    root = _unzip(out, tmp_path / "x")
    md = (root / "README.md").read_text(encoding="utf-8")
    assert "outputs/" in md
    assert "脱敏" in md
    assert "check_env.py" in md


@pytest.mark.skipif(not shutil.which("bash"), reason="没有 bash，跳过真执行")
def test_end_to_end_run_produces_metrics(tmp_path: Path, csv_data: Path) -> None:
    """真跑一遍：解压 → bash run.sh → outputs/metrics.json 有 auc。

    只验表格模板（CPU 即可）。影像/LoRA 依赖 torch，本机没有，
    在测试里跑等于用「没装 torch」去证明「装了 torch 能跑」。
    """
    out = tmp_path / "job.zip"
    pack_offline.build("tabular_ml", file_path=csv_data, out_path=out,
                       params={"target": "event", "folds": 3})
    root = _unzip(out, tmp_path / "x")
    proc = subprocess.run(["bash", "run.sh"], cwd=str(root), capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=300)
    assert proc.returncode == 0, (proc.stdout or "")[-800:] + (proc.stderr or "")[-400:]
    metrics = json.loads((root / "outputs" / "metrics.json").read_text(encoding="utf-8"))
    assert "auc" in metrics and metrics["folds"] == 3
    # 脚本不应把「解释器没找到」当成成功
    assert "找不到 python" not in proc.stdout


def test_npu_shim_is_bundled_and_wired(tmp_path: Path) -> None:
    """昇腾机器必须能直接跑：npu_compat 在包内，且 run.sh 会启用它。

    不带这个垫片时，模板里 `torch.cuda.is_available()` 恒为 False，
    训练静默降级到 CPU——不报错，只是慢几十倍，是最难发现的一类错。
    """
    out = tmp_path / "npu.zip"
    pack_offline.build("image_classification", params={"mode": "2d"}, out_path=out)
    root = _unzip(out, tmp_path / "x")
    assert (root / "npu_compat.py").is_file(), "昇腾适配垫片没打进包"
    sh = (root / "run.sh").read_text(encoding="utf-8")
    assert "npu-smi" in sh, "run.sh 没有探测 NPU"
    assert "runpy.run_path" in sh, "必须经 runpy 跑，才能先 import npu_compat"
    # 仍然要有 CPU 兜底：不是所有机器都是昇腾
    assert "$PY\" job.py" in sh or 'job.py"' in sh


def test_check_env_reports_npu(tmp_path: Path) -> None:
    """check_env 要能回答「这台机器到底有没有 NPU」——这是选机器时的第一问。"""
    out = tmp_path / "npu.zip"
    pack_offline.build("tabular_ml", out_path=out)
    root = _unzip(out, tmp_path / "x")
    src = (root / "check_env.py").read_text(encoding="utf-8")
    assert "torch_npu" in src and "npu" in src
