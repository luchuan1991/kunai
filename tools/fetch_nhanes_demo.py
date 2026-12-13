"""Download a small, reproducible NHANES 2017–2018 public-use example.

The original XPT modules are preserved beside a merged CSV. The download is
stored under the ignored local ``_data`` tree and is not redistributed in Git.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from datetime import date
from pathlib import Path
from urllib.request import urlopen

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "_data" / "datasets" / "nhanes"
BASE_URL = "https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2017/DataFiles/"
MODULES = ("DEMO_J", "BMX_J", "BPX_J", "CBC_J", "BIOPRO_J")


def _download(module: str, folder: Path) -> tuple[Path, dict]:
    url = f"{BASE_URL}{module}.xpt"
    with urlopen(url, timeout=90) as response:
        payload = response.read()
    if len(payload) < 1_000 or not payload.startswith(b"HEADER RECORD"):
        raise ValueError(f"CDC returned an invalid XPT file for {module}")

    path = folder / f"{module}.xpt"
    path.write_bytes(payload)
    frame = pd.read_sas(path, format="xport", encoding="utf-8")
    if "SEQN" not in frame.columns or frame["SEQN"].duplicated().any():
        raise ValueError(f"{module} has a missing or duplicated SEQN key")
    return path, {
        "name": path.name,
        "url": url,
        "bytes": len(payload),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "rows": len(frame),
        "columns": len(frame.columns),
    }


def fetch(destination: Path = DATA_DIR) -> dict:
    """Download, validate, merge, and atomically publish the example files."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="nhanes-", dir=destination.parent) as temp:
        staging = Path(temp)
        frames = []
        files = []
        for module in MODULES:
            path, record = _download(module, staging)
            files.append(record)
            frames.append(pd.read_sas(path, format="xport", encoding="utf-8"))

        merged = frames[0]
        for frame in frames[1:]:
            merged = merged.merge(frame, on="SEQN", how="left", validate="one_to_one",
                                  suffixes=("", "_duplicate"))
        duplicate_columns = [name for name in merged if name.endswith("_duplicate")]
        if duplicate_columns:
            merged = merged.drop(columns=duplicate_columns)

        csv_path = staging / "nhanes_2017_2018_sample.csv"
        merged.to_csv(csv_path, index=False, encoding="utf-8-sig")
        manifest = {
            "dataset_id": "nhanes",
            "title": "NHANES 2017–2018 public-use sample",
            "source": "CDC/NCHS",
            "cycle": "2017–2018",
            "accessed_at": date.today().isoformat(),
            "license": "Public-use federal data. Cite CDC/NCHS and follow file-specific terms.",
            "merge_key": "SEQN",
            "files": files,
            "merged_file": {
                "name": csv_path.name,
                "rows": len(merged),
                "columns": len(merged.columns),
                "sha256": hashlib.sha256(csv_path.read_bytes()).hexdigest(),
            },
        }
        (staging / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        destination.mkdir(parents=True, exist_ok=True)
        for source in staging.iterdir():
            source.replace(destination / source.name)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, default=DATA_DIR)
    args = parser.parse_args()
    print(json.dumps(fetch(args.destination), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
