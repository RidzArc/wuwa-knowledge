# Automation

| Workflow | Trigger | Does |
|---|---|---|
| `validate.yml` | PR, push to `main` | JSON formatting check, `validate --strict`, manifest `--check`, tests, stale report |
| `publish.yml` | push to `main` (data paths), tag `v*`, manual | Re-validates, builds manifest check + `chunks.jsonl` + bundle, uploads an artifact; on a `v*` tag creates a GitHub Release |
| `collect.yml` | manual (schedule commented out) | Runs collectors into `inbox/`, opens a **review PR**. Scaffold: no collectors registered |

## Collector contract

A collector is registered in `collectors/registry.json` and must:

1. Read only sources present in `sources/sources.json` (respect each site's terms; do not scrape what you may not).
2. Write candidates to `inbox/` mirroring the repo layout (`inbox/data/characters/x.json`). **Never write to `data/` or `knowledge/`.**
3. Include genuine `sources[]` with `retrieved_at`; omit fields it cannot extract; never set `verified`.
4. Be idempotent and deterministic.

A reviewer then checks the candidates against the sources and runs `python tools/promote.py [--dry-run]`. Existing targets are never overwritten without `--allow-update` (diff shown, old copy archived). The whole repo is re-validated after promotion and rolled back on any error.

## Releasing

1. `make all`, merge to `main`.
2. Tag, e.g. `git tag v2026.11.12 && git push --tags` → the release carries `wuwa-knowledge-bundle.tar.gz`, `chunks.jsonl`, `chunks.meta.json`, `manifest.json`.

## Enabling later

- Scheduled collection: uncomment the cron in `collect.yml` after a collector is reviewed.
- Repo setting required for `collect.yml`: *Settings → Actions → Allow GitHub Actions to create pull requests*.
