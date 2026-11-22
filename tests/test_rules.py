"""Rule tests. All records here are SYNTHETIC fixtures created in a temp copy of the repo; they are not game data."""
import json
import shutil
from pathlib import Path

import pytest

import build_manifest
import build_rag_chunks
import promote
import validate
from common import DEFAULT_ROOT, ENTITY_TYPES, canonical_json

SRC_OFFICIAL = {"id": "test-official", "title": "Synthetic official source", "source_type": "official_site",
                "default_fact_class": "official", "added_at": "2026-01-01"}
SRC_COMMUNITY = {"id": "test-community", "title": "Synthetic community source", "source_type": "community_wiki",
                 "default_fact_class": "community_verified", "added_at": "2026-01-01"}


@pytest.fixture
def repo(tmp_path):
    dst = tmp_path / "repo"
    ign = shutil.ignore_patterns(".git", "dist", "__pycache__", ".pytest_cache", "tests", "inbox", "archive")
    shutil.copytree(DEFAULT_ROOT, dst, ignore=ign)
    # Rule tests use SYNTHETIC records only; strip any real records now shipped in the repo
    # before injecting the synthetic source registry, so they cannot leak into assertions.
    for dirname in ENTITY_TYPES.values():
        for p in (dst / "data" / dirname).glob("*.json"):
            p.unlink()
    for p in (dst / "knowledge").rglob("*.md"):
        p.unlink()
    for d in ("inbox/data", "inbox/knowledge", "archive"):
        (dst / d).mkdir(parents=True)
    put(dst, "sources/sources.json", {"schema_version": "1.0", "sources": [SRC_OFFICIAL, SRC_COMMUNITY]})
    return dst


def put(root, rel, data):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(canonical_json(data) if isinstance(data, (dict, list)) else data, "utf-8")


def src(sid="test-official"):
    return [{"source_id": sid, "retrieved_at": "2026-01-02"}]


def character(**over):
    d = {"schema_version": "1.0", "id": "test-resonator", "entity_type": "character", "names": {"en": "Test Resonator"},
         "record_status": "draft", "fact_class": "official", "last_verified_version": "1.0", "last_verified_at": "2026-01-02",
         "sources": src(), "rarity": 5, "element": "glacio", "weapon_type": "sword"}
    d.update(over)
    return d


def errors(root):
    return validate.run(root)[0].errors


def test_shipped_repo_is_valid():
    report, _ = validate.run(DEFAULT_ROOT)
    assert not report.errors and not report.warnings


def test_valid_record_passes(repo):
    put(repo, "data/characters/test-resonator.json", character())
    assert errors(repo) == []


def test_stub_needs_no_sources_but_verified_does(repo):
    put(repo, "data/characters/test-resonator.json",
        {"schema_version": "1.0", "id": "test-resonator", "entity_type": "character", "names": {"en": "T"}, "record_status": "stub"})
    assert errors(repo) == []
    put(repo, "data/characters/test-resonator.json", character(sources=[]))
    assert errors(repo)


def test_unknown_source_rejected(repo):
    put(repo, "data/characters/test-resonator.json", character(sources=src("made-up-source")))
    assert any("unknown source id" in e for e in errors(repo))


def test_official_claim_needs_official_source(repo):
    put(repo, "data/characters/test-resonator.json", character(sources=src("test-community")))
    assert any("requires at least one source" in e for e in errors(repo))
    put(repo, "data/characters/test-resonator.json", character(fact_class="community_verified", sources=src("test-community")))
    assert errors(repo) == []


def test_filename_must_match_id_and_folder_type(repo):
    put(repo, "data/characters/wrong-name.json", character())
    assert any("filename must equal id" in e for e in errors(repo))
    (repo / "data/characters/wrong-name.json").rename(repo / "data/weapons/test-resonator.json")
    assert any("does not match folder" in e for e in errors(repo))


def test_dangling_reference_requires_stub(repo):
    put(repo, "data/characters/test-resonator.json", character(materials=[{"material_id": "test-material"}]))
    assert any("unresolved reference material:test-material" in e for e in errors(repo))
    put(repo, "data/materials/test-material.json",
        {"schema_version": "1.0", "id": "test-material", "entity_type": "material", "names": {"en": "M"}, "record_status": "stub"})
    assert errors(repo) == []


def test_taxonomy_enforced(repo):
    put(repo, "data/characters/test-resonator.json", character(element="plasma"))
    assert any("not a value of taxonomy 'element'" in e for e in errors(repo))


def test_unknown_fields_rejected(repo):
    put(repo, "data/characters/test-resonator.json", character(invented_stat=123))
    assert errors(repo)


def test_version_cannot_exceed_tracked(repo):
    cfg = json.loads((repo / "knowledge.config.json").read_text())
    cfg["tracked_game_version"] = "1.0"
    put(repo, "knowledge.config.json", cfg)
    put(repo, "data/characters/test-resonator.json", character(last_verified_version="1.1"))
    assert any("newer than tracked_game_version" in e for e in errors(repo))


def test_duplicate_names_warn(repo):
    put(repo, "data/characters/test-resonator.json", character())
    put(repo, "data/characters/test-resonator-two.json", character(id="test-resonator-two"))
    report, _ = validate.run(repo)
    assert any("possible duplicate" in w for w in report.warnings)


DOC = """---
schema_version: "1.0"
id: test-guide
title: Test Guide
doc_type: guide
summary: A synthetic guide used only by the test suite.
record_status: draft
fact_class: {fc}
applies_from: "1.0"
last_verified_version: "1.0"
last_verified_at: "2026-01-02"
sources:
  - source_id: {sid}
    retrieved_at: "2026-01-02"
---

# Test Guide

{notice}

## Section

Some content.
"""


def test_theorycraft_markdown_requires_notice(repo):
    put(repo, "knowledge/strategies/test-guide.md", DOC.format(fc="community_theorycraft", sid="test-community", notice=""))
    assert any("theorycraft" in e for e in errors(repo))
    put(repo, "knowledge/strategies/test-guide.md",
        DOC.format(fc="community_theorycraft", sid="test-community", notice="> **Community theorycraft** - opinion, not official."))
    assert errors(repo) == []


def test_markdown_structure_and_links(repo):
    bad = DOC.format(fc="community_verified", sid="test-community", notice="[x](missing.md)") + "\n#### Skipped level\n"
    put(repo, "knowledge/strategies/test-guide.md", bad)
    e = errors(repo)
    assert any("broken relative link" in x for x in e) and any("heading level jumps" in x for x in e)


def test_manifest_is_deterministic_and_rag_excludes_stubs(repo, tmp_path):
    put(repo, "data/characters/test-resonator.json", character())
    put(repo, "data/materials/test-material.json",
        {"schema_version": "1.0", "id": "test-material", "entity_type": "material", "names": {"en": "M"}, "record_status": "stub"})
    put(repo, "knowledge/strategies/test-guide.md", DOC.format(fc="community_verified", sid="test-community", notice="Hello."))
    assert build_manifest.build(repo) == build_manifest.build(repo)
    items = validate.run(repo)[1].items
    chunks = [c for it in items if it.data["record_status"] != "stub" for c in build_rag_chunks.chunks_for(it, 1800)]
    ids = {c["id"] for c in chunks}
    assert ids == {"test-resonator", "test-guide"}
    by_id = {c["id"]: c["text"] for c in chunks}
    assert "| OFFICIAL |" in by_id["test-resonator"].splitlines()[0]
    assert "| COMMUNITY-VERIFIED |" in by_id["test-guide"].splitlines()[0]


def test_promote_never_overwrites_without_flag_and_rolls_back(repo):
    put(repo, "data/characters/test-resonator.json", character())
    put(repo, "inbox/data/characters/test-resonator.json", character(rarity=4))
    assert promote.promote(repo) == 1
    assert json.loads((repo / "data/characters/test-resonator.json").read_text())["rarity"] == 5
    assert promote.promote(repo, allow_update=True) == 0
    assert json.loads((repo / "data/characters/test-resonator.json").read_text())["rarity"] == 4
    assert list((repo / "archive").rglob("*.json"))
    # invalid candidate is rolled back
    put(repo, "inbox/data/characters/test-resonator.json", character(element="plasma"))
    assert promote.promote(repo, allow_update=True) == 1
    assert json.loads((repo / "data/characters/test-resonator.json").read_text())["element"] == "glacio"
