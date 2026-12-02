# filepath: scripts/train_financial_model.py
"""CLI Entrypoint for AI03 financial cashflow & revenue forecasting model training."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Add project root to sys.path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from training.financial_model import run_financial_model_selection


def main() -> None:
    parser = argparse.ArgumentParser(description="Train AI03 cashflow and revenue forecasting model.")
    parser.add_argument(
        "--data",
        type=Path,
        default=Path("data/processed/financial_data.csv"),
        help="Path to processed financial CSV",
    )
    parser.add_argument(
        "--model-dir",
        type=Path,
        default=Path("models"),
        help="Directory to save model artifacts",
    )
    args = parser.parse_args()

    run_financial_model_selection(data_path=args.data, model_dir=args.model_dir)


if __name__ == "__main__":
    main()
