"""Nightly database backup script for SwasthSaathi (SQLite & PostgreSQL)."""
import argparse
import gzip
import os
import shutil
import sqlite3
import subprocess
from datetime import datetime
from pathlib import Path


def backup_sqlite(db_path: Path, out_dir: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    raw_copy = out_dir / f"swasthsaathi_{stamp}.db"
    gz_path = out_dir / f"swasthsaathi_{stamp}.db.gz"
    src = sqlite3.connect(str(db_path))
    dst = sqlite3.connect(str(raw_copy))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    with open(raw_copy, "rb") as f_in, gzip.open(gz_path, "wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    raw_copy.unlink()
    return gz_path


def backup_postgres(db_url: str, out_dir: Path) -> Path:
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    gz_path = out_dir / f"swasthsaathi_{stamp}.sql.gz"
    proc = subprocess.run(["pg_dump", db_url], check=True, capture_output=True)
    with gzip.open(gz_path, "wb") as f_out:
        f_out.write(proc.stdout)
    return gz_path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db-url", default=os.environ.get("DATABASE_URL", "sqlite:///swasthsaathi.db"))
    ap.add_argument("--out-dir", default="backups")
    ap.add_argument("--keep", type=int, default=14)
    args = ap.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.db_url.startswith("sqlite:///"):
        db_file = Path(args.db_url.replace("sqlite:///", "", 1))
        created = backup_sqlite(db_file, out_dir)
    else:
        created = backup_postgres(args.db_url, out_dir)

    backups = sorted(out_dir.glob("swasthsaathi_*.gz"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in backups[args.keep :]:
        old.unlink()
    print(f"Created backup: {created}")


if __name__ == "__main__":
    main()
