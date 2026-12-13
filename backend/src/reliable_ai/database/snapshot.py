"""Copy a live SQLite database or restore its snapshot into a NEW file."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3


def copy_database(source: Path, destination: Path):
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True)) as reader:
        with destination.open("xb"):
            pass
        with closing(sqlite3.connect(destination)) as writer:
            reader.backup(writer)
            if (writer.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
                    or writer.execute("PRAGMA foreign_key_check").fetchone()):
                raise ValueError("Snapshot verification failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    copy_database(args.source, args.destination)
