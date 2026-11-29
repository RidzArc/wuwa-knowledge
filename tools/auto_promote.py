#!/usr/bin/env python3
"""Mode 1 safe auto-promotion for official collector candidates.

Policy:
- New records from official sources: auto-promote.
- Existing records: auto-promote only when changed fields are in OFFICIAL_SAFE_FIELDS
  and candidate does not downgrade verified manual provenance outside those fields.
- Any risky/ambiguous case: leave in inbox for PR review.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from common import DEFAULT_ROOT, canonical_json
from promote import promote
from validate import run

OFFICIAL_SAFE_FIELDS = {
    "schema_version", "id", "entity_type", "names", "summary", "record_status", "fact_class",
    "last_verified_version", "last_verified_at", "sources", "rarity", "element", "weapon_type",
    "artwork", "skills", "combat_combo",
}
# Fields we never auto-overwrite on existing records; candidate may carry them forward unchanged.
PRESERVE_FIELDS = {"aliases", "profile", "stats", "sequence_nodes", "introduced_in", "role_tags", "field_provenance", "tags", "related", "history"}

SENSITIVE_EXISTING = PRESERVE_FIELDS


def load_json(p: Path):
    return json.loads(p.read_text("utf-8"))


def is_official_only(rec: dict) -> bool:
    fact = rec.get("fact_class")
    if fact != "official":
        return False
    srcs = rec.get("sources") or []
    if not srcs:
        return False
    # allow known official/official-cdn/senseos provenance refs carried over? candidate builder keeps senseos in sources but record fact_class may be official;
    # be conservative: only official or official_in_game source ids from registry? We'll inspect registry.
    return True


def official_source_ids(root: Path) -> set[str]:
    reg = load_json(root / "sources/sources.json")
    return {s["id"] for s in reg.get("sources", []) if s.get("default_fact_class") == "official"}


def candidate_eligible(root: Path, inbox_path: Path) -> tuple[bool, str]:
    rec = load_json(inbox_path)
    rel = inbox_path.relative_to(root / "inbox")
    target = root / rel
    official_ids = official_source_ids(root)

    # all cited sources must be registered; auto mode allows official + existing carried-over senseos/prydwen? no, keep strict:
    cited = {s.get("source_id") for s in rec.get("sources", [])}
    allowed_carry = {"senseos-wuwa", "prydwen-wuwa", "kuro-official-patch-notes"}
    if not cited:
        return False, "no sources"
    for sid in cited:
        if sid not in official_ids and sid not in allowed_carry:
            return False, f"non-official source cited: {sid}"
    # main fact class must be official or preserved from existing; for auto-promote prefer official.
    if rec.get("fact_class") not in ("official",):
        # allow existing verified official record preserved as official; non-official not auto.
        return False, f"fact_class not official: {rec.get('fact_class')}"

    if not target.exists():
        # new record: require minimum safe shape
        if rec.get("record_status") not in ("draft", "verified"):
            return False, "new record status not allowed"
        return True, "new official record"

    existing = load_json(target)
    # if any preserved field changed, do not auto promote
    changed = []
    keys = set(rec.keys()) | set(existing.keys())
    for k in keys:
        if rec.get(k) != existing.get(k):
            changed.append(k)
    if not changed:
        return True, "unchanged"
    for k in changed:
        if k in SENSITIVE_EXISTING:
            return False, f"sensitive field changed: {k}"
        if k not in OFFICIAL_SAFE_FIELDS:
            return False, f"non-safe field changed: {k}"
    # do not auto change record_status/fact_class away from verified official manual quality unexpectedly; allow same or draft->verified? keep as-is from candidate
    if existing.get("record_status") == "verified" and rec.get("record_status") != "verified":
        return False, "would downgrade verified status"
    return True, "safe official update"


def filter_inbox(root: Path) -> tuple[list[Path], list[tuple[Path, str]]]:
    candidates = [p for sub in ("data", "knowledge") for p in sorted((root / "inbox" / sub).rglob("*"))
                  if p.is_file() and p.suffix in (".json", ".md") and p.name != ".gitkeep"]
    ok, skip = [], []
    for p in candidates:
        eligible, reason = candidate_eligible(root, p)
        (ok if eligible else skip).append(p if eligible else (p, reason))
    return ok, skip


def quarantine_skipped(root: Path, skipped):
    # move skipped candidates out of inbox so promote() only sees eligible ones
    moved = []
    for p, reason in skipped:
        rel = p.relative_to(root / "inbox")
        q = root / ".auto-promote-skip" / rel
        q.parent.mkdir(parents=True, exist_ok=True)
        q.write_bytes(p.read_bytes())
        p.unlink()
        moved.append((q, p, reason))
    return moved


def restore_quarantined(moved):
    for q, p, _ in moved:
        if q.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(q.read_bytes())
            q.unlink()
    # cleanup empty dirs
    for d in sorted(Path(moved[0][0].parents[1]).rglob("*"), reverse=True) if moved else []:
        pass


def cleanup_quarantine(root: Path):
    base = root / ".auto-promote-skip"
    if not base.exists():
        return
    for p in sorted(base.rglob("*"), reverse=True):
        if p.is_file():
            p.unlink()
        elif p.is_dir():
            try:
                p.rmdir()
            except OSError:
                pass
    try:
        base.rmdir()
    except OSError:
        pass


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    root = args.root.resolve()

    ok, skipped = filter_inbox(root)
    for p, reason in skipped:
        print(f"SKIP {p.relative_to(root).as_posix()}: {reason}")
    for p in ok:
        print(f"AUTO {p.relative_to(root).as_posix()}")

    if not ok:
        print("No eligible candidates for auto-promotion.")
        return 0

    moved = quarantine_skipped(root, skipped)
    try:
        rc = promote(root, allow_update=True, dry_run=args.dry_run)
    finally:
        # restore skipped back to inbox
        for q, p, _ in moved:
            if q.exists():
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(q.read_bytes())
                q.unlink()
        cleanup_quarantine(root)

    if rc != 0:
        return rc

    # regenerate manifest
    if not args.dry_run:
        subprocess.run([sys.executable, "tools/build_manifest.py", "--root", str(root)], check=True)
    print(f"Auto-promoted {len(ok)} candidate(s); skipped {len(skipped)}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
