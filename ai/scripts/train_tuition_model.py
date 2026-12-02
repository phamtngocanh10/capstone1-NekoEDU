# filepath: scripts/train_tuition_model.py
"""CLI Entrypoint for AI01 tuition risk model training pipeline."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from training.tuition_model import run_model_selection


def main() -> None:
    parser = argparse.ArgumentParser(description="Train AI01 tuition late-payment risk classifier.")
    parser.add_argument(
        "--data",
        type=Path,
        default=Path("data/processed/tuition_data.csv"),
        help="Path to processed tuition CSV",
    )
    parser.add_argument(
        "--model-dir",
        type=Path,
        default=Path("models"),
        help="Directory to save model artifacts",
    )
    args = parser.parse_args()

    run_model_selection(data_path=args.data, model_dir=args.model_dir)


if __name__ == "__main__":
    main()
