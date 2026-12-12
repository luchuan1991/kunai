from __future__ import annotations

import argparse
import json
import traceback
from datetime import datetime
from pathlib import Path
from typing import Dict


def write_response(path: Path, payload: Dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def dispatch(action: str, payload: Dict[str, object]) -> Dict[str, object]:
    if action == "pathology_wsi_foundation":
        from medradiomics.models.pathology.wsi_foundation import run_wsi_foundation_request

        return run_wsi_foundation_request(payload)
    if action == "report_transformer":
        from medradiomics.models.nlp.transformer_features import run_transformer_request

        return run_transformer_request(payload)
    if action == "medical3d_foundation":
        from medradiomics.models.deep_learning.medical3d_foundation import run_medical3d_request

        return run_medical3d_request(payload)
    if action == "medical3d_train":
        from medradiomics.models.deep_learning.medical3d_foundation import run_medical3d_training_request

        return run_medical3d_training_request(payload)
    raise ValueError(f"Unknown AI action: {action}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Huangsir radiomics modern AI sidecar worker.")
    parser.add_argument("--request", required=True)
    parser.add_argument("--response", required=True)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    request_path = Path(args.request)
    response_path = Path(args.response)
    try:
        request = json.loads(request_path.read_text(encoding="utf-8"))
        action = str(request.get("action", "") or "")
        payload = request.get("payload", {})
        if not isinstance(payload, dict):
            raise ValueError("AI request payload must be a JSON object.")
        result = dispatch(action, payload)
        write_response(
            response_path,
            {
                "schema": "huangsir.radiomics.ai_response.v1",
                "ok": True,
                "createdAt": datetime.now().isoformat(timespec="seconds"),
                "action": action,
                "result": result,
            },
        )
        print(json.dumps({"ok": True, "action": action}, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001
        write_response(
            response_path,
            {
                "schema": "huangsir.radiomics.ai_response.v1",
                "ok": False,
                "createdAt": datetime.now().isoformat(timespec="seconds"),
                "errorType": exc.__class__.__name__,
                "message": str(exc),
                "traceback": traceback.format_exc(),
            },
        )
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
