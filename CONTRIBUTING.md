# Contributing

## Non-negotiable rules (humans and AI agents)

1. **Do not invent.** If you cannot point to a source you actually read, leave the field out. Use `record_status: stub` for identity-only records.
2. **Do not claim `official` without an official source.** The validator checks that at least one cited source is registered as official.
3. **Opinion is not fact.** Builds, tier lists, rotations, and team advice are `community_theorycraft`, and Markdown of that class must carry a `> **Community theorycraft**` notice.
4. **Register sources first.** Every `source_id` must exist in `sources/sources.json`. Never fabricate a URL; for in-game text omit `url` and describe it in `locator`.
5. **Check before you overwrite.** Existing files are changed only via `tools/promote.py --allow-update` (shows a diff, archives the old copy) or a reviewed PR.
6. **Do not paste copyrighted text.** Summarise in your own words; keep quotes short. Record where it came from in `sources[].locator`.

## Workflow

1. Add/verify sources in `sources/sources.json`.
2. Create the record from [docs/templates/](docs/templates/). Referenced entities must exist; create a `stub` first if needed.
3. Set `last_verified_version` and `last_verified_at`. If the data reflects a patch change, add/update the matching `patch-x-y` record.
4. `make all` must pass (`validate --strict` treats warnings as errors).
5. Open a PR; fill out the checklist.

## Naming conventions

| Thing | Convention | Example |
|---|---|---|
| Record `id` | kebab-case ASCII, stable, never reused/renamed | `example-resonator` |
| File name | exactly `<id>.json` / `<id>.md` | `example-resonator.json` |
| `entity_type` | snake_case singular | `sonata_effect` |
| Data folders | kebab-case plural | `sonata-effects/` |
| Patch id | `patch-<major>-<minor>[-<patch>]` | `patch-2-3` |
| Game version | `MAJOR.MINOR[.PATCH]` | `2.3` |
| Dates | ISO 8601 `YYYY-MM-DD` | `2026-11-12` |
| Language keys | BCP-47 lowercase | `en`, `id` |

Homonyms get a disambiguating id (e.g. `name-weapon` vs `name-echo`); the validator warns on identical English names within one type.
