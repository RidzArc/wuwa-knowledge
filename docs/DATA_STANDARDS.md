# Data Standards

## 1. Fact classes (`fact_class`)

| Class | Meaning | Required evidence |
|---|---|---|
| `official` | Stated by the developer: official site/social, in-game text, official patch notes | ≥1 source registered with `default_fact_class: official` |
| `datamined` | Extracted from game files | ≥1 source registered as `official` or `datamined` |
| `community_verified` | Documented by the community and reproducible in-game | any registered source |
| `community_theorycraft` | Opinion/optimisation: builds, rotations, tier lists, team advice | any registered source; Markdown must show the theorycraft notice |

A document's class is its **weakest** contained class. If an `official` document includes theorycraft, mark that passage with the notice block or split it into a separate document. Per-field exceptions in JSON use `field_provenance` (JSON Pointer → class + sources).

## 2. Record lifecycle (`record_status`)

- `stub`: identity only (`id`, `names`). No facts, no sources required. Never served to RAG.
- `draft`: facts present, not fully reviewed. Requires `fact_class`, `sources`, `last_verified_*`.
- `verified`: reviewed against sources; additionally requires `introduced_in`.
- `deprecated`: no longer valid in the game; requires `removed_in`. Kept for history, not served by default.

**Dangling references are errors.** To reference something not yet documented, create a `stub` for it first. This keeps the graph complete as the base grows.

## 3. Versioning and history

- `introduced_in` / `removed_in`: game versions bounding the record's validity.
- `last_verified_version` + `last_verified_at`: the freshness stamp. `knowledge.config.json → tracked_game_version` is the target; anything older is *stale* (`validate.py --report-stale`). No record may claim a version newer than the tracked one.
- `history[]`: short per-version change notes inside a record (summary + source ids).
- **Patch records** (`data/patches/patch-x-y.json`): append-only log of what changed per version, with `changes[]` referencing entities. This is the historical backbone for "what changed in vX?" questions. The id is derived from the version (`patch-<game_version.replace('.', '-')>`, e.g. `1.1` → `patch-1-1`) and is validated. Coverage grows incrementally: add a patch record for every version referenced by a record's `introduced_in` / `last_verified_version`, plus the `tracked_game_version` itself. A `changes[]` entry must reference an existing entity; if only the version timeline is verified, keep `changes[]` empty and record the sourced facts in `highlights[]` rather than inventing entity references.
- **Updates** to a record go through `tools/promote.py --allow-update`: the previous file is archived to `archive/<path>/<last_verified_version>__<hash>.<ext>` and git history keeps the rest. Never delete history.
- `knowledge_updated` in `manifest.json` = the newest `last_verified_at` in the repo.

## 4. Avoiding duplicates and conflicts

- One canonical file per `(entity_type, id)`; the validator rejects duplicates and mismatched filenames.
- Relationships are stored on **one side only** and the inverse is derived at build time (e.g. a weapon stores `signature_for`; a character does not store its signature weapon). Never store the same fact in two places.
- Recommendations (builds, teams) live only in `build` / `team_composition` records, never inside character records.
- Same English name + same type under different ids → validator warning (fails CI): resolve by merging or disambiguating.
- Conflicting sources: keep the higher-ranked class (`official` > `datamined` > `community_*`), cite both sources, and note the discrepancy in `field_provenance[...].note`. Do not average or guess.

## 5. Controlled vocabularies

`data/taxonomy/*.json` define allowed values (currently `element`, `weapon-type`). Records using a value outside the taxonomy fail validation. To add a value, edit the taxonomy with a source. The two seeded taxonomies are `draft` and **not yet source-backed**; verify them before relying on them.

## 6. Localisation

`names` and prose use `{ "en": "...", "<lang>": "..." }`. English is mandatory. Add languages in `knowledge.config.json`.

## 7. Source registry

Every citable source is declared once in `sources/sources.json` with `source_type`, `default_fact_class`, and an optional `reliability_note`. Records cite `{ source_id, retrieved_at, locator?, url?, note? }`. Never add a source you have not actually opened. Do not store full copyrighted text.
