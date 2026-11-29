#!/usr/bin/env python3
"""Generate manifest.json deterministically (no timestamps; identical input -> identical output)."""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from common import DEFAULT_ROOT, canonical_json, load_registry, sha256_bytes, sha256_file, schema_errors, validator_for
from validate import run


def build(root: Path) -> dict:
    report, repo = run(root)
    if report.errors:
        raise SystemExit("Refusing to build manifest: validation errors:\n  " + "\n  ".join(report.errors))
    files = []
    for it in repo.items:
        d = it.data
        files.append({k: v for k, v in {
            "path": it.rel, "kind": it.kind, "type": it.type, "id": it.id,
            "record_status": d.get("record_status"), "fact_class": d.get("fact_class"),
            "introduced_in": d.get("introduced_in") or d.get("applies_from"),
            "last_verified_version": d.get("last_verified_version"), "last_verified_at": d.get("last_verified_at"),
            "sha256": sha256_file(root / it.rel), "bytes": (root / it.rel).stat().st_size}.items() if v is not None})
    for rel in repo.taxonomy_files:
        files.append({"path": rel, "kind": "taxonomy", "id": Path(rel).stem,
                      "sha256": sha256_file(root / rel), "bytes": (root / rel).stat().st_size})
    sp = root / "sources" / "sources.json"
    files.append({"path": "sources/sources.json", "kind": "source_registry", "sha256": sha256_file(sp), "bytes": sp.stat().st_size})
    files.sort(key=lambda f: f["path"])
    schema_hash = sha256_bytes("".join(sha256_file(p) for p in sorted((root / "schemas").glob("*.json"))).encode())
    recs = [it for it in repo.items]
    verified = [it.data["last_verified_at"] for it in recs if it.data.get("last_verified_at")]
    return {
        "manifest_version": "1.0",
        "project": repo.config["project"], "game": repo.config["game"],
        "tracked_game_version": repo.config["tracked_game_version"],
        "knowledge_updated": max(verified) if verified else None,
        "schema_bundle_sha256": schema_hash,
        "counts": {"total": len(recs),
                   "by_type": dict(sorted(Counter(i.type for i in recs).items())),
                   "by_record_status": dict(sorted(Counter(i.data["record_status"] for i in recs).items())),
                   "by_fact_class": dict(sorted(Counter(i.data.get("fact_class", "unclassified") for i in recs).items()))},
        "files": files}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    ap.add_argument("--check", action="store_true", help="fail if manifest.json is out of date")
    a = ap.parse_args()
    root = a.root.resolve()
    manifest = build(root)
    errs = schema_errors(validator_for(load_registry(root), "manifest"), manifest)
    if errs:
        raise SystemExit("manifest does not match its schema:\n  " + "\n  ".join(errs))
    text = canonical_json(manifest)
    target = root / "manifest.json"
    if a.check:
        if not target.exists() or target.read_text("utf-8") != text:
            print("manifest.json is out of date. Run: python tools/build_manifest.py")
            return 1
        print("manifest.json is up to date")
        return 0
    target.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote manifest.json ({manifest['counts']['total']} records)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
