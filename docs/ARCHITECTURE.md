# Architecture

```
 collectors (scaffold) ──► inbox/ ──► human review (PR) ──► tools/promote.py ──► data/ + knowledge/
                                                                                    │
            tools/validate.py  (schema · markdown · references · provenance rules)◄─┤
            tools/build_manifest.py  ──► manifest.json                              │
            tools/build_rag_chunks.py ──► dist/rag/chunks.jsonl ──► vector store / API
```

## Decisions

| Decision | Rationale |
|---|---|
| One JSON file per entity | Clean diffs/blame, no merge hotspots, trivial per-entity retrieval and archiving |
| Markdown + YAML front matter for prose | Human-friendly authoring; front matter gives the same provenance fields as JSON |
| JSON Schema 2020-12 with shared `common` defs | One definition of provenance/status/versioning; `unevaluatedProperties: false` rejects invented fields |
| Per-type required fields only when not `stub` | Lets the graph grow incrementally without fabricating data |
| `fact_class` + registered sources, cross-checked | Prevents "official" labels on unverified claims |
| Single-side relationships | Eliminates conflicting duplicates; inverses derived at build |
| Deterministic manifest (no timestamps) | CI can `--check` it; diffs only when content changes |
| Generated `dist/` is not committed | Artifacts are built by CI and attached to releases |
| `inbox/` staging + promote tool | Automation can never silently overwrite reviewed knowledge |

## Category map

JSON entity types: `character`, `weapon`, `echo`, `sonata_effect`, `enemy`, `material`, `region`, `quest`, `event`, `achievement`, `team_composition`, `build`, `endgame_content`, `patch`. Markdown `doc_type`: `mechanic`, `guide`, `combat_guide`, `strategy`, `explainer`, `glossary`, `faq`. The entity-type → folder mapping lives in `tools/common.py::ENTITY_TYPES`.

## Known limitations / next steps

- Per-type schemas are intentionally **minimal and loose on game-specific numbers** (`stats` is a flat map). Tighten each schema (e.g. skill multipliers, echo substats) as real, sourced data reveals the shape.
- Cross-reference keys are recognised by name (`material_id`, `echo_id`, ...); new reference fields must be registered in `tools/validate.py::REF_KEYS`.
- Archived versions are not served to RAG; "what changed" questions rely on patch records.
