#!/usr/bin/env python3
"""Build retrieval chunks (JSONL) from validated knowledge. Embedding-model agnostic."""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from common import DEFAULT_ROOT, Item, iter_headings, sha256_bytes
from validate import run

SKIP = {"schema_version", "field_provenance", "history", "sources", "entity_type", "id", "names", "summary",
        "aliases", "tags", "related", "record_status", "fact_class", "introduced_in", "removed_in",
        "last_verified_version", "last_verified_at"}
LABEL = {"official": "OFFICIAL", "datamined": "DATAMINED", "community_verified": "COMMUNITY-VERIFIED",
         "community_theorycraft": "COMMUNITY THEORYCRAFT (opinion)"}


def is_loc(v) -> bool:
    return isinstance(v, dict) and "en" in v and all(isinstance(x, str) for x in v.values())


def flatten(node, prefix="") -> list[str]:
    if is_loc(node):
        return [f"{prefix}: {node['en']}"]
    if isinstance(node, dict):
        return [ln for k, v in node.items() if not (not prefix and k in SKIP) for ln in flatten(v, f"{prefix}.{k}" if prefix else k)]
    if isinstance(node, list):
        if all(not isinstance(x, (dict, list)) for x in node):
            return [f"{prefix}: {', '.join(map(str, node))}"] if node else []
        return [ln for i, x in enumerate(node, 1) for ln in flatten(x, f"{prefix}[{i}]")]
    return [f"{prefix}: {node}"]


def split_text(lines: list[str], limit: int) -> list[str]:
    chunks, cur = [], ""
    for ln in lines:
        while len(ln) > limit:  # hard-split oversized lines
            if cur:
                chunks.append(cur); cur = ""
            chunks.append(ln[:limit]); ln = ln[limit:]
        if cur and len(cur) + len(ln) + 1 > limit:
            chunks.append(cur); cur = ""
        cur = f"{cur}\n{ln}" if cur else ln
    if cur:
        chunks.append(cur)
    return chunks


def header(it: Item, title: str, path: list[str]) -> str:
    d = it.data
    ver = d.get("last_verified_version", "n/a")
    return (f"[{it.type}:{it.id}] {' > '.join([title, *path])} | {LABEL.get(d.get('fact_class'), 'UNCLASSIFIED')} "
            f"| status: {d['record_status']} | verified in v{ver}")


def doc_sections(body: str) -> list[tuple[list[str], list[str]]]:
    """Split markdown by H2/H3 into (heading_path, lines). Content before the first H2 is the intro."""
    lines, heads = body.splitlines(), [h for h in iter_headings(body) if h[0] in (2, 3)]
    out, stack = [], []
    start = 0
    def emit(end, path):
        seg = [l for l in lines[start:end] if l.strip()]
        if seg: out.append((path, lines[start:end]))
    path: list[str] = []
    for lvl, title, ln in heads:
        emit(ln - 1, path)
        stack = [s for s in stack if s[0] < lvl] + [(lvl, title)]
        path, start = [t for _, t in stack], ln
    emit(len(lines), path)
    return out


def chunks_for(it: Item, limit: int) -> list[dict]:
    d, out = it.data, []
    title = d["names"]["en"] if it.kind == "entity" else d["title"]
    meta = {"kind": it.kind, "type": it.type, "id": it.id, "title": title, "path": it.rel,
            "fact_class": d.get("fact_class"), "record_status": d["record_status"],
            "introduced_in": d.get("introduced_in") or d.get("applies_from"), "removed_in": d.get("removed_in") or d.get("applies_to"),
            "last_verified_version": d.get("last_verified_version"), "last_verified_at": d.get("last_verified_at"),
            "source_ids": sorted({s["source_id"] for s in d.get("sources", [])}),
            "related": [f"{r['type']}:{r['id']}" for r in d.get("related", [])], "tags": d.get("tags", []), "language": "en"}
    parts: list[tuple[list[str], list[str]]]
    if it.kind == "entity":
        lines = ([d["summary"]["en"]] if "summary" in d else []) + ([f"aliases: {', '.join(d['aliases'])}"] if d.get("aliases") else [])
        parts = [([], lines + flatten(d))]
    else:
        parts = [([], [d["summary"]])] + doc_sections(it.body)
    for path, lines in parts:
        for n, text in enumerate(split_text(lines, limit)):
            full = f"{header(it, title, path)}\n{text}"
            cid = f"{it.type}:{it.id}#{'/'.join(re.sub(r'[^a-z0-9]+', '-', p.lower()).strip('-') for p in path) or 'main'}-{n}"
            out.append({"chunk_id": cid, **meta, "heading_path": path, "text": full, "content_hash": sha256_bytes(full.encode())})
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    ap.add_argument("--out", type=Path, default=None, help="default: <root>/dist/rag")
    ap.add_argument("--include-stubs", action="store_true")
    a = ap.parse_args()
    root = a.root.resolve()
    report, repo = run(root)
    if report.errors:
        raise SystemExit("Refusing to build chunks: validation errors:\n  " + "\n  ".join(report.errors))
    exclude = set(repo.config["rag"]["exclude_record_statuses"])
    if a.include_stubs:
        exclude.discard("stub")
    limit = repo.config["rag"]["chunk_max_chars"]
    chunks = sorted((c for it in repo.items if it.data["record_status"] not in exclude for c in chunks_for(it, limit)),
                    key=lambda c: c["chunk_id"])
    out = (a.out or root / "dist" / "rag"); out.mkdir(parents=True, exist_ok=True)
    body = "".join(json.dumps(c, ensure_ascii=False, sort_keys=True) + "\n" for c in chunks)
    (out / "chunks.jsonl").write_text(body, "utf-8", newline="\n")
    (out / "chunks.meta.json").write_text(json.dumps({
        "chunk_count": len(chunks), "sha256": sha256_bytes(body.encode()),
        "tracked_game_version": repo.config["tracked_game_version"], "excluded_record_statuses": sorted(exclude)}, indent=2) + "\n", "utf-8", newline="\n")
    print(f"wrote {len(chunks)} chunks to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
