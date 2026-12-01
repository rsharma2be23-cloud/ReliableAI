"""Command-line entry point for preparing stratified dataset splits."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from reliable_ai.ml.dataset import prepare_csv
from reliable_ai.ml.download import DATASET_FILE, PROJECT_ROOT


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=PROJECT_ROOT / "data" / "raw" / DATASET_FILE,
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=PROJECT_ROOT / "data" / "processed",
    )
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    report = prepare_csv(args.input, args.output_dir, seed=args.seed)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
