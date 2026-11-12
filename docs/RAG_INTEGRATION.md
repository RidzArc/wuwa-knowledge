# RAG Integration

`python tools/build_rag_chunks.py` → `dist/rag/chunks.jsonl` (+ `chunks.meta.json` with count and hash). It is embedding-model agnostic.

## Chunk format

One JSON object per line:

```json
{
  "chunk_id": "character:example-id#main-0",
  "kind": "entity", "type": "character", "id": "example-id", "title": "...", "path": "data/characters/example-id.json",
  "fact_class": "official", "record_status": "verified",
  "introduced_in": "1.0", "removed_in": null, "last_verified_version": "2.3", "last_verified_at": "2026-11-12",
  "source_ids": ["..."], "related": ["weapon:other-id"], "tags": [], "language": "en",
  "heading_path": [], "text": "[character:example-id] Name | OFFICIAL | status: verified | verified in v2.3\n...",
  "content_hash": "sha256..."
}
```

- Every chunk's `text` starts with a **provenance header** so the LLM sees fact class and freshness even without metadata.
- Markdown is split on H2/H3 with the heading path preserved; entities are flattened to `field: value` lines (English).
- Stubs and deprecated records are excluded by default (`knowledge.config.json → rag`).
- `chunk_id` and `content_hash` are stable, so the consumer can **upsert only changed chunks** by diffing `content_hash`.

## Recommended serving behaviour

1. Embed `text`; store the rest as filterable metadata.
2. Retrieve top-k, then optionally expand via `related` ids (graph hop).
3. Prefer higher classes when chunks conflict; **always label theorycraft as opinion** in answers.
4. Include `last_verified_version` in answers; warn when it is older than `tracked_game_version` (from `manifest.json`).
5. If retrieval finds nothing, answer "not in the knowledge base"; the prompt must forbid filling gaps from model memory for stats and patch facts.
6. Pin the app to a **release tag** (`v*`) and read `manifest.json` to detect updates.
