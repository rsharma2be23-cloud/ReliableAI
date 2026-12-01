"""Download the pinned official Bitext CSV and verify its source revision."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[4]
DATASET_FILE = "Bitext_Sample_Customer_Support_Training_Dataset_27K_responses-v11.csv"
SOURCE_REPOSITORY = "https://github.com/bitext/customer-support-llm-chatbot-training-dataset"
SOURCE_REVISION = "72ea2203180d14a416b579c657033ecd21e59a11"
SOURCE_GIT_BLOB_SHA1 = "404649b80bb5ec57463d7ce7e17bc48e63b01fbc"
SOURCE_URL = (
    f"https://raw.githubusercontent.com/bitext/customer-support-llm-chatbot-training-dataset/"
    f"{SOURCE_REVISION}/data/{DATASET_FILE}"
)
DEFAULT_OUTPUT = PROJECT_ROOT / "data" / "raw" / DATASET_FILE


def git_blob_sha1(content: bytes) -> str:
    """Compute Git's content-addressed blob SHA-1 for a downloaded file."""
    header = f"blob {len(content)}\0".encode("ascii")
    return hashlib.sha1(header + content).hexdigest()


def download_dataset(output_path: Path = DEFAULT_OUTPUT, *, force: bool = False) -> dict[str, str | int]:
    """Download and verify the exact CSV from the pinned Bitext commit."""
    if output_path.exists() and not force:
        content = output_path.read_bytes()
    else:
        request = urllib.request.Request(
            SOURCE_URL,
            headers={"User-Agent": "ReliableAI-dataset-preparation/1.0"},
        )
        with urllib.request.urlopen(request, timeout=60) as response:
            content = response.read()

    actual_git_sha = git_blob_sha1(content)
    if actual_git_sha != SOURCE_GIT_BLOB_SHA1:
        raise ValueError(
            "Downloaded dataset does not match the pinned Bitext file: "
            f"expected {SOURCE_GIT_BLOB_SHA1}, got {actual_git_sha}"
        )

    if force or not output_path.exists():
        output_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = output_path.with_suffix(output_path.suffix + ".part")
        try:
            temporary_path.write_bytes(content)
            os.replace(temporary_path, output_path)
        finally:
            if temporary_path.exists():
                temporary_path.unlink()

    return {
        "path": str(output_path),
        "source_url": SOURCE_URL,
        "source_revision": SOURCE_REVISION,
        "git_blob_sha1": actual_git_sha,
        "sha256": hashlib.sha256(content).hexdigest(),
        "bytes": len(content),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--force", action="store_true", help="Download even if the file exists")
    args = parser.parse_args()
    result = download_dataset(args.output, force=args.force)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
