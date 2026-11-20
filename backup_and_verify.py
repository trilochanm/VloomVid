# backup_and_verify.py
"""
Backup and verify the SQLite database.

This script creates a timestamped backup of the main SQLite database
(`video_generator.db`) in the `backups/` directory and verifies the integrity
by comparing SHA-256 hashes of the source and the backup.

Usage:
    python backup_and_verify.py
"""

import hashlib
import shutil
import os
from datetime import datetime

# Paths
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DB_PATH = os.path.join(BASE_DIR, "video_generator.db")
BACKUP_DIR = os.path.join(BASE_DIR, "backups")

def compute_sha256(file_path: str) -> str:
    """Compute SHA-256 hash of a file."""
    sha256 = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha256.update(chunk)
    return sha256.hexdigest()

def backup_db() -> str:
    """Create a timestamped backup of the DB and return the backup path."""
    os.makedirs(BACKUP_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_name = f"video_generator_{timestamp}.db"
    backup_path = os.path.join(BACKUP_DIR, backup_name)
    shutil.copy2(DB_PATH, backup_path)
    return backup_path

def main():
    if not os.path.isfile(DB_PATH):
        print(f"Database not found at {DB_PATH}")
        return
    backup_path = backup_db()
    src_hash = compute_sha256(DB_PATH)
    backup_hash = compute_sha256(backup_path)
    if src_hash == backup_hash:
        print(f"Backup successful: {backup_path}")
        print(f"SHA-256 verified (match): {src_hash}")
    else:
        print("Hash mismatch! Backup may be corrupted.")
        print(f"Source hash: {src_hash}")
        print(f"Backup hash: {backup_hash}")

if __name__ == "__main__":
    main()
