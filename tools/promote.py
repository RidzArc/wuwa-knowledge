#!/usr/bin/env python3
"""Promote reviewed candidate records from inbox/ into data/ or knowledge/ without silent overwrites.

inbox/ mirrors the repository layout:  inbox/data/characters/x.json  ->  data/characters/x.json
Rules:
  * A target that already exists is NEVER overwritten unless --allow-update is passed.
  * On update, the previous file is archived to archive/<path>/<last_verified_version>__<sha8>.<ext> and a diff is printed.
  * The whole repository is re-validated afterwards; on any error every change is rolled back.
"""
from __future__ import annotations

import argparse
import difflib
import json
import sys
from pathlib import Path

from common import DEFAULT_ROOT, sha256_bytes
from validate import run


def _version_of(raw: bytes, suffix: str) -> str:
    try:
        if suffix == ".json":
            return json.loads(raw).get("last_verified_version") or "unversioned"
        from common import parse_front_matter
        fm, _ = parse_front_matter(raw.decode("utf-8"))
        return (fm or {}).get("last_verified_version") or "unversioned"
    except Exception:
        return "unversioned"


def promote(root: Path, allow_update: bool = False, dry_run: bool = False) -> int:
    candidates = [p for sub in ("data", "knowledge") for p in sorted((root / "inbox" / sub).rglob("*"))
                  if p.is_file() and p.suffix in (".json", ".md") and p.name != ".gitkeep"]
    if not candidates:
        print("inbox is empty; nothing to promote")
        return 0
    undo: list[tuple[Path, bytes | None, Path | None, Path, bytes]] = []
    conflicts = 0
    for src in candidates:
        rel = src.relative_to(root / "inbox")
        target, new = root / rel, src.read_bytes()
        old = target.read_bytes() if target.exists() else None
        archive = None
        if old is not None:
            if old == new:
                print(f"unchanged   {rel}")
                if not dry_run:
                    src.unlink()
                continue
            print(f"--- existing vs candidate: {rel}")
            diff = difflib.unified_diff(old.decode("utf-8", "replace").splitlines(True), new.decode("utf-8", "replace").splitlines(True), "existing", "candidate")
            text = "".join(diff)
            sys.stdout.buffer.write(text.encode(sys.stdout.encoding or "utf-8", "replace"))
            if not allow_update:
                print(f"CONFLICT    {rel}: target exists; review the diff, then re-run with --allow-update")
                conflicts += 1
                continue
            archive = root / "archive" / rel.with_suffix("") / f"{_version_of(old, target.suffix)}__{sha256_bytes(old)[:8]}{target.suffix}"
        print(f"{'would promote' if dry_run else 'promote'}  {rel}{' (update, old copy archived)' if archive else ''}")
        if dry_run:
            continue
        if archive:
            archive.parent.mkdir(parents=True, exist_ok=True)
            archive.write_bytes(old)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(new)
        undo.append((target, old, archive, src, new))
    if dry_run or not undo:
        return 1 if conflicts else 0
    report, _ = run(root)
    if report.errors:
        print("\nValidation failed after promotion; rolling back:")
        for e in report.errors:
            print(f"  ERROR {e}")
        for target, old, archive, _, _ in undo:
            target.write_bytes(old) if old is not None else target.unlink()
            if archive and archive.exists():
                archive.unlink()
        return 1
    for *_, src, _ in undo:
        src.unlink()
    print(f"\npromoted {len(undo)} file(s); remember to run: python tools/build_manifest.py")
    return 1 if conflicts else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    ap.add_argument("--allow-update", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    return promote(a.root.resolve(), a.allow_update, a.dry_run)


if __name__ == "__main__":
    sys.exit(main())
