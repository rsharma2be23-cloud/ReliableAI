"""Idempotently seed fictional local demo users with hashed passwords."""

from __future__ import annotations

import argparse
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from reliable_ai.auth.passwords import hash_password
from reliable_ai.database.connection import DemoDatabase, default_database_path

DEMO_USERS = (
    ("demo-alpha", "CUST-DEMO-ALPHA", "AlphaDemo-2026!"),
    ("demo-beta", "CUST-DEMO-BETA", "BetaDemo-2026!"),
)


@dataclass(frozen=True)
class SeedSummary:
    users_inserted: int


def seed_demo_users(database: DemoDatabase) -> SeedSummary:
    """Create missing demo users while preserving existing credentials."""
    database.initialize()
    inserted = 0
    for username, customer_id, password in DEMO_USERS:
        if database.get_auth_user(username) is None:
            inserted += database.create_auth_user_if_missing(
                username=username,
                customer_id=customer_id,
                password_hash=hash_password(password),
            )
    return SeedSummary(users_inserted=inserted)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=default_database_path())
    args = parser.parse_args()
    print(json.dumps(asdict(seed_demo_users(DemoDatabase(args.database))), indent=2))


if __name__ == "__main__":
    main()
