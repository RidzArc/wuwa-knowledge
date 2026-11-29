#!/usr/bin/env python3
"""Rewrite repository JSON files in canonical form (2-space indent, UTF-8, trailing newline)."""
import argparse, json
from pathlib import Path
from common import DEFAULT_ROOT, canonical_json

def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    paths = [*a.root.glob("data/**/*.json"), a.root / "sources/sources.json", a.root / "knowledge.config.json", a.root / "manifest.json"]
    bad = 0
    for p in sorted(x for x in paths if x.exists()):
        text = p.read_text("utf-8")
        new = canonical_json(json.loads(text))
        if new != text:
            bad += 1
            print(("would reformat " if a.check else "reformatted ") + p.relative_to(a.root).as_posix())
            if not a.check:
                p.write_text(new, encoding="utf-8", newline="\n")
    return 1 if (a.check and bad) else 0

if __name__ == "__main__":
    raise SystemExit(main())
