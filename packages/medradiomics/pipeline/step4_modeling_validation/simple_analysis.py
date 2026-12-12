from __future__ import annotations

import argparse
import json

from medradiomics.pipeline.core.queue_match import PipelineInputError
from medradiomics.pipeline.step4_modeling_validation.research_analysis import run_downstream_analysis


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run research-grade feature selection, modeling, and validation.")
    parser.add_argument("--manifest", required=True, help="Path to queue_manifest.json")
    parser.add_argument("--output-dir", default="", help="Optional output directory")
    parser.add_argument("--skip-advanced-validation", action="store_true")
    parser.add_argument("--skip-formal-report", action="store_true")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        summary = run_downstream_analysis(
            args.manifest,
            output_dir=args.output_dir or None,
            run_advanced=not args.skip_advanced_validation,
            generate_formal_report=not args.skip_formal_report,
        )
    except PipelineInputError as exc:
        print("建模分析失败：" + str(exc))
        return 2
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
