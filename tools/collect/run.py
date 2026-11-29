#!/usr/bin/env python3
"""Collector runner.

Contract (docs/AUTOMATION.md): collectors read only registered sources, write candidates to inbox/,
include genuine sources[] with retrieved_at, omit unknown fields, never set verified, and be idempotent.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load collector module: {path}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--collector", help="run only this collector id")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    registry = json.loads((ROOT / "collectors" / "registry.json").read_text("utf-8"))
    selected = [c for c in registry.get("collectors", []) if c.get("enabled") and (not args.collector or c.get("id") == args.collector)]
    if not selected:
        print("No enabled collectors registered (collectors/registry.json). Nothing to do.")
        return 0

    for c in selected:
        cid = c["id"]
        module_name = c.get("module") or f"collectors.{cid.replace('-', '_')}"
        mod_path = ROOT / (module_name.replace(".", "/") + ".py")
        if not mod_path.exists():
            raise RuntimeError(f"Collector {cid}: module not found: {mod_path}")
        mod = load_module(mod_path, f"wuwa_collect_{cid.replace('-', '_')}")
        if not hasattr(mod, "collect"):
            raise RuntimeError(f"Collector {cid}: module must define collect(root: Path, dry_run: bool=False) -> dict")
        result = mod.collect(ROOT, dry_run=args.dry_run)
        print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
