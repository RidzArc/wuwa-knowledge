#!/usr/bin/env python3
"""Collector runner (scaffold).

Contract for every collector (see docs/AUTOMATION.md):
  * Reads ONLY sources registered in sources/sources.json.
  * Writes candidate records to inbox/ (mirroring repo layout), never to data/ or knowledge/.
  * Candidates must carry real `sources[]` entries with retrieved_at; fields it cannot extract are omitted, never guessed.
  * Anything it cannot verify stays record_status "draft" (or "stub"), never "verified".
No collectors are registered yet, so this currently does nothing.
"""
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--collector", help="run only this collector id")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    registry = json.loads((ROOT / "collectors" / "registry.json").read_text("utf-8"))
    selected = [c for c in registry["collectors"] if c.get("enabled") and (not a.collector or c["id"] == a.collector)]
    if not selected:
        print("No enabled collectors registered (collectors/registry.json). Nothing to do.")
        return 0
    raise NotImplementedError("Collector execution is not implemented yet; add it per docs/AUTOMATION.md")

if __name__ == "__main__":
    sys.exit(main())
