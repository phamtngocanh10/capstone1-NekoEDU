"""CLI enrollment forecast script for NEKO Edu AI02 (Production 84-Month ModelService).

Usage:
    python scripts/predict_enrollment.py --horizon 3
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from app.config import get_settings
from app.services.model_service import ModelService


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Forecast monthly enrollments using production AI02 artifact.")
    parser.add_argument("--horizon", type=int, default=3, choices=[1, 2, 3], help="Forecast horizon in months (1-3).")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    settings = get_settings()
    service = ModelService.load(
        settings.model_path,
        settings.model_metadata_path,
        settings.model_training_report_path,
    )
    if not service.loaded:
        print(json.dumps({"error": "Enrollment forecast model artifact is unavailable."}, ensure_ascii=False))
        sys.exit(1)
    print(json.dumps(service.forecast(args.horizon), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(sys.argv[1:])
