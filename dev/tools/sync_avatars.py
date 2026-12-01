#!/usr/bin/env python3
"""Copy the avatar packs from Jaeger Avatar (where they are made) into Mochi/avatars, and lock what was copied.

    venv/bin/python dev/tools/sync_avatars.py            # copy from ~/GITHUB/JaegerAvatar/avatars
    venv/bin/python dev/tools/sync_avatars.py --check    # has anything here drifted from the lock?

Nobody edits Mochi/avatars: a change is made in Jaeger Avatar and synced. The lock (avatars.lock.json) records
the source commit and one hash per pack, and dev/tests/test_avatars.py fails when the folder and the lock disagree.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from jaeger_animation.avatar.packs import validate_catalog

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path.home() / "GITHUB/JaegerAvatar/avatars"
SKIP = {"__pycache__", ".DS_Store"}


def tree_hash(folder: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(p for p in folder.rglob("*") if p.is_file() and not SKIP & set(p.relative_to(folder).parts)):
        digest.update(path.relative_to(folder).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def hashes(root: Path) -> dict:
    return {p.name: tree_hash(p) for p in sorted(root.iterdir()) if p.is_dir() and any(f.is_file() for f in p.rglob("*"))} if root.is_dir() else {}


def sync(source: Path, dest: Path, lock: Path) -> dict:
    validate_catalog(source)   # a broken catalog is refused before anything here is touched
    git = lambda *a: subprocess.run(["git", "-C", str(source), *a], capture_output=True, text=True).stdout.strip()  # noqa: E731
    commit = git("rev-parse", "HEAD") + ("+uncommitted" if git("status", "--porcelain", "--", ".") else "")
    staged = dest.with_name(dest.name + ".incoming")
    shutil.rmtree(staged, ignore_errors=True)
    shutil.copytree(source, staged, ignore=shutil.ignore_patterns(*SKIP))
    old = dest.with_name(dest.name + ".old")   # swap by rename: a failure leaves either the old copy or the new one, never half
    shutil.rmtree(old, ignore_errors=True)
    if dest.exists():
        dest.rename(old)
    staged.rename(dest)
    shutil.rmtree(old, ignore_errors=True)
    record = {"schema": "avatars-lock/v1", "source_commit": commit, "packs": hashes(dest)}
    lock.write_text(json.dumps(record, indent=2) + "\n")
    return record


def check(dest: Path, lock: Path) -> list[str]:
    """The packs that are missing, extra or different from the lock. Empty when clean."""
    locked, found = json.loads(lock.read_text())["packs"], hashes(dest)
    return sorted(name for name in locked.keys() | found.keys() if locked.get(name) != found.get(name))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    dest, lock = ROOT / "avatars", ROOT / "avatars.lock.json"
    if args.check:
        drifted = check(dest, lock)
        print("\n".join(drifted) if drifted else f"{len(hashes(dest))} packs match the lock")
        sys.exit(1 if drifted else 0)
    record = sync(args.source, dest, lock)
    print(f"{len(record['packs'])} packs from {args.source} at {record['source_commit'] or 'no commit'}")
