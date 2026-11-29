# Automation

| Workflow | Trigger | Does |
|---|---|---|
| `validate.yml` | PR, push to `main` | JSON formatting check, `validate --strict`, manifest `--check`, tests, stale report |
| `publish.yml` | push to `main` (data paths), tag `v*`, manual | Re-validates, builds manifest check + `chunks.jsonl` + bundle, uploads an artifact; on a `v*` tag creates a GitHub Release |
| `collect.yml` | manual, schedule | Runs collectors into `inbox/`, auto-promotes **safe official-source** candidates, commits promoted changes to `main`, and opens a PR for any remaining sensitive/non-official candidates |

## Mode 1 policy (Full auto, safe)

Mode 1 is the default automation policy:

- **Auto-merge to `main`** only when a candidate passes validation and the auto-promotion safety checks.
- **Open a PR** when a candidate is sensitive, non-official, ambiguous, or would change protected fields.

### Auto-promote eligibility

A candidate is eligible for auto-promotion when:

1. It comes from sources registered in `sources/sources.json`.
2. Its `fact_class` is `official`.
3. All cited `sources[].source_id` values are official/allowed carry-over provenance (`kuro-official-patch-notes`, `senseos-wuwa`, `prydwen-wuwa` may be carried over only when already present on an existing record; they do not make a non-official record auto-eligible).
4. For **new records**, the record validates and has required official provenance.
5. For **existing records**, only safe fields changed: `schema_version`, `id`, `entity_type`, `names`, `summary`, `record_status` (no downgrade from verified), `fact_class`, `last_verified_version`, `last_verified_at`, `sources`, `rarity`, `element`, `weapon_type`, `artwork`, `skills`, `combat_combo`.
6. Protected/manual fields are never auto-overwritten: `aliases`, `profile`, `stats`, `sequence_nodes`, `introduced_in`, `role_tags`, `field_provenance`, `tags`, `related`, `history`.

If any rule fails, the candidate stays in `inbox/` for human review.

## Collector contract

A collector is registered in `collectors/registry.json` and must:

1. Read only sources present in `sources/sources.json` (respect each site's terms; do not scrape what you may not).
2. Write candidates to `inbox/` mirroring the repo layout (`inbox/data/characters/x.json`). **Never write directly to `data/` or `knowledge/`.**
3. Include genuine `sources[]` with `retrieved_at`; omit fields it cannot extract; never guess missing facts.
4. Be idempotent and deterministic.
5. Preserve existing manual/provenance fields when generating update candidates.

## Promotion

- `python tools/auto_promote.py [--dry-run]` applies Mode 1 safe auto-promotion. It quarantines ineligible inbox candidates, promotes eligible ones with `tools/promote.py --allow-update`, validates, rebuilds manifest, and restores ineligible candidates to `inbox/`.
- `python tools/promote.py [--dry-run] [--allow-update]` remains the manual review path. Existing targets are never overwritten without `--allow-update` (diff shown, old copy archived). The whole repo is re-validated after promotion and rolled back on any error.

## Releasing

1. `make all`, merge to `main`.
2. Tag, e.g. `git tag v2026.11.12 && git push --tags` - the release carries `wuwa-knowledge-bundle.tar.gz`, `chunks.jsonl`, `chunks.meta.json`, `manifest.json`.

## Enabling later

- Repo setting required for PR creation by `collect.yml`: *Settings -> Actions -> Allow GitHub Actions to create pull requests*.
- `repository_dispatch` from `wuwa-knowledge` to `wuwa-companion` can trigger immediate KB bundle sync after promoted changes; it requires a token/secret with access to the companion repo.
