# WuWa Knowledge Engine

A structured, version-controlled, source-attributed knowledge repository for **Wuthering Waves**, designed to be consumed by an AI game-guide application (Gemini / OpenRouter) through RAG.

> **Status: foundation phase.** The structure, schemas, validators, and automation are in place. **No game data has been populated yet.** Every record added must be backed by a real, registered source. See [docs/DATA_STANDARDS.md](docs/DATA_STANDARDS.md).

## Principles

1. **Never fabricate.** No statistics, abilities, or patch facts without a source. Unknown means omitted, or `record_status: stub`.
2. **Provenance on everything.** Each record carries `fact_class`, `sources[]`, `last_verified_version`, `last_verified_at`.
3. **Official vs. theorycraft is explicit** (`official` / `datamined` / `community_verified` / `community_theorycraft`) and machine-enforced.
4. **One canonical home per fact.** References by `id`; inverse relationships are derived, never stored twice.
5. **History is preserved.** Patch records are append-only; superseded records are archived, not deleted.
6. **Machines validate; humans review.** CI rejects bad data; automated collectors can only propose via `inbox/` + PR.

## Layout

```
data/            Structured JSON, one file per entity: data/<category>/<id>.json
  taxonomy/      Controlled vocabularies (elements, weapon types, ...)
knowledge/       Markdown guides with YAML front matter: knowledge/<category>/<id>.md
schemas/         JSON Schema (draft 2020-12) for every record type, front matter, config, manifest
sources/         sources.json: registry of every citable source
inbox/           Staging for automated/unreviewed candidates (mirrors repo layout; never served)
archive/         Previous versions of updated records (written by tools/promote.py)
collectors/      Collector registry (automation scaffold)
tools/           validate, build_manifest, build_rag_chunks, format_json, promote
tests/           Rule tests (synthetic fixtures only)
docs/            Architecture, data standards, RAG, automation, templates
manifest.json    Generated index of all knowledge (deterministic)
knowledge.config.json   Tracked game version, languages, RAG settings
```

## Knowledge categories → storage

| Category | Storage |
|---|---|
| Characters, Weapons, Echoes, Sonata Effects, Enemies/Bosses, Materials, Regions, Quests, Events, Achievements, Patch History | JSON (`data/`) |
| Team Compositions, Builds, Endgame Content | JSON (`data/`, structured) + optional Markdown (`knowledge/`) for prose |
| Game Mechanics, Combat Guides, Strategies, Exploration guides | Markdown (`knowledge/`) |

## Quick start

```bash
make install     # pip install -r requirements.txt
make all         # format JSON, validate, rebuild manifest, run tests
make rag         # build dist/rag/chunks.jsonl for retrieval
```

Adding a record: copy a template from [docs/templates/](docs/templates/), register its sources in `sources/sources.json`, then `make all`. Details in [CONTRIBUTING.md](CONTRIBUTING.md).

## Documentation

- [Architecture & design decisions](docs/ARCHITECTURE.md)
- [Data standards (provenance, versioning, conflicts)](docs/DATA_STANDARDS.md)
- [RAG integration](docs/RAG_INTEGRATION.md)
- [Automation (GitHub Actions, collectors)](docs/AUTOMATION.md)

## Roadmap

1. ✅ Structure, schemas, validators, manifest, CI, promotion tooling
2. ⏭ Register verified sources; verify the two seeded taxonomies
3. ⏭ Patch history backbone (one `patch-x-y` record per version), set `tracked_game_version`
4. ⏭ Populate categories incrementally (stubs first, then facts with sources)
5. ⏭ Implement first collector against a registered source
