"""导入本机科研配套数据，逐文件校验并在全部完成后发布清单。"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def ingest(source: Path, target: Path) -> dict:
    source = source.resolve(strict=True)
    target = target.resolve()
    if source.is_relative_to(target) or target.is_relative_to(source):
        raise ValueError("源目录与目标目录必须独立")
    records = []
    target.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target) as work:
        stage = Path(work) / "incoming"
        for src in sorted(source.rglob("*")):
            if not src.is_file():
                continue
            rel = src.relative_to(source)
            dst = target / rel
            if not src.resolve().is_relative_to(source) or not dst.resolve().is_relative_to(target):
                raise ValueError("数据文件超出目录范围")
            checksum = digest(src)
            if not dst.exists():
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, stage)
                if digest(stage) != checksum:
                    raise IOError(f"校验失败 {rel}")
                stage.rename(dst)
            elif digest(dst) != checksum:
                raise FileExistsError(f"本地已有不同版本 {rel}")
            records.append({"path": rel.as_posix(), "bytes": dst.stat().st_size,
                            "sha256": checksum, "format": "nii.gz" if dst.name.endswith(".nii.gz")
                            else dst.suffix.lower().lstrip(".")})
        if not records:
            raise ValueError("数据目录为空")
        manifest = {"schema": "kunai.cohort.v1", "count": len(records),
                    "bytes": sum(r["bytes"] for r in records), "files": records}
        stage.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        stage.replace(target / "kunai-manifest.json")
    return manifest


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    cli.add_argument("--target", type=Path, default=Path(__file__).resolve().parents[2]
                     / "_data" / "datasets" / "kunai-cohort")
    args = cli.parse_args()
    result = ingest(args.source, args.target)
    print(result["count"], result["bytes"])
