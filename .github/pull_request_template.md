## What changed
<!-- Entities / documents added or updated -->

## Checklist
- [ ] Every non-stub record has real `sources[]` that exist in `sources/sources.json`
- [ ] `fact_class` is honest (nothing unverified marked `official`; opinion marked `community_theorycraft`)
- [ ] No existing record was overwritten without reviewing its contents (updates archived via `tools/promote.py`)
- [ ] `last_verified_version` / `last_verified_at` set; patch record added or updated if this reflects a patch change
- [ ] `make all` passes locally (format, validate, manifest, tests)
- [ ] No game statistic, ability, or patch detail was guessed or taken from memory
