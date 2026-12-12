"""Train and evaluate GreenSched AI carbon intensity forecasting models."""

from __future__ import annotations

import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ml.trainer import train_and_evaluate_models  # noqa: E402
from scripts.generate_baseline_data import RAW_CSV_PATH, save_baseline_datasets  # noqa: E402


def main() -> None:
    if not RAW_CSV_PATH.exists():
        save_baseline_datasets(days=60)
    metadata = train_and_evaluate_models()
    print(json.dumps(metadata, indent=2))


if __name__ == "__main__":
    main()
