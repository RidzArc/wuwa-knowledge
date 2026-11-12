#!/usr/bin/env python3
"""Validate the knowledge repository: JSON Schema, Markdown structure, cross-reference integrity."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import yaml

from common import (DEFAULT_ROOT, ENTITY_TYPES, FACT_CLASS_RANK, Item, Report, canonical_json,
                    iter_headings, load_registry, parse_front_matter, schema_errors, validator_for, vtuple)

REF_KEYS = {"material_id": "material", "character_id": "character", "weapon_id": "weapon", "echo_id": "echo",
            "main_echo_id": "echo", "region_id": "region", "parent_region_id": "region", "build_id": "build",
            "signature_for": "character", "walkthrough_doc": "document"}
REF_LIST_KEYS = {"sonata_effect_ids": "sonata_effect", "enemy_ids": "enemy"}
THEORYCRAFT_NOTICE = re.compile(r"^>\s*\*\*Community theorycraft\*\*", re.M | re.I)


class Repo:
    def __init__(self, root: Path):
        self.root = root
        self.config: dict = {}
        self.sources: dict[str, dict] = {}
        self.taxonomies: dict[str, set[str]] = {}
        self.taxonomy_files: list[str] = []
        self.items: list[Item] = []
        self.has_sources_file = False


def _read_json(p: Path, root: Path, report: Report, check_format: bool = True):
    rel = p.relative_to(root).as_posix()
    text = p.read_text("utf-8")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        report.error(rel, f"invalid JSON ({e})")
        return None
    if check_format and text != canonical_json(data):
        report.warn(rel, "non-canonical formatting (run: python tools/format_json.py)")
    return data


def load_repo(root: Path, report: Report) -> Repo:
    repo = Repo(root)
    reg = load_registry(root)
    V = lambda name: validator_for(reg, name)

    def check(validator, data, rel):
        errs = schema_errors(validator, data)
        for e in errs:
            report.error(rel, e)
        return not errs

    cfg_p = root / "knowledge.config.json"
    if cfg_p.exists():
        d = _read_json(cfg_p, root, report)
        if d is not None and check(V("config"), d, "knowledge.config.json"):
            repo.config = d
    else:
        report.error("knowledge.config.json", "missing")

    src_p = root / "sources" / "sources.json"
    if src_p.exists():
        d = _read_json(src_p, root, report)
        if d is not None and check(V("source-registry"), d, "sources/sources.json"):
            for s in d["sources"]:
                if s["id"] in repo.sources:
                    report.error("sources/sources.json", f"duplicate source id '{s['id']}'")
                repo.sources[s["id"]] = s
            repo.has_sources_file = True
    else:
        report.error("sources/sources.json", "missing")

    for p in sorted((root / "data" / "taxonomy").glob("*.json")):
        rel = p.relative_to(root).as_posix()
        d = _read_json(p, root, report)
        if d is not None and check(V("taxonomy"), d, rel):
            if p.stem != d["taxonomy"]:
                report.error(rel, f"filename must equal taxonomy id '{d['taxonomy']}'")
            repo.taxonomies[d["taxonomy"]] = {v["id"] for v in d["values"]}
            repo.taxonomy_files.append(rel)

    for etype, dirname in ENTITY_TYPES.items():
        validator = V(etype.replace("_", "-"))
        for p in sorted((root / "data" / dirname).glob("*.json")):
            rel = p.relative_to(root).as_posix()
            d = _read_json(p, root, report)
            if d is None:
                continue
            if isinstance(d, dict) and d.get("entity_type") not in (None, etype):
                report.error(rel, f"entity_type '{d['entity_type']}' does not match folder (expected '{etype}')")
                continue
            if not check(validator, d, rel):
                continue
            if p.stem != d["id"]:
                report.error(rel, f"filename must equal id '{d['id']}'")
            repo.items.append(Item("entity", etype, d["id"], rel, d))

    doc_v = V("document")
    for p in sorted((root / "knowledge").rglob("*.md")):
        rel = p.relative_to(root).as_posix()
        if p.name.lower() == "readme.md":
            continue
        try:
            fm, body = parse_front_matter(p.read_text("utf-8"))
        except yaml.YAMLError as e:
            report.error(rel, f"invalid YAML front matter ({e})")
            continue
        if not isinstance(fm, dict):
            report.error(rel, "missing YAML front matter")
            continue
        if not check(doc_v, fm, rel):
            continue
        if p.stem != fm["id"]:
            report.error(rel, f"filename must equal id '{fm['id']}'")
        check_markdown(rel, p, body, fm, report)
        repo.items.append(Item("document", "document", fm["id"], rel, fm, body))
    return repo


def check_markdown(rel: str, path: Path, body: str, fm: dict, report: Report) -> None:
    heads = list(iter_headings(body))
    if sum(1 for lvl, _, _ in heads if lvl == 1) != 1:
        report.error(rel, "document must contain exactly one H1 heading")
    prev = 0
    for lvl, title, line in heads:
        if prev and lvl > prev + 1:
            report.error(rel, f"line {line}: heading level jumps from H{prev} to H{lvl} ('{title}')")
        prev = lvl
    if fm.get("record_status") != "stub" and not body.strip():
        report.error(rel, "non-stub document has an empty body")
    if fm.get("fact_class") == "community_theorycraft" and not THEORYCRAFT_NOTICE.search(body):
        report.error(rel, "theorycraft document must include a '> **Community theorycraft**' notice")
    for target in re.findall(r"\[[^\]]*\]\(([^)\s]+)\)", body):
        if re.match(r"^(https?:|mailto:|#)", target):
            continue
        if not (path.parent / target.split("#")[0]).exists():
            report.error(rel, f"broken relative link '{target}'")


def iter_refs(node, ptr=""):
    """Yield (ref_type, ref_id, pointer) for every cross-reference in a record."""
    if isinstance(node, dict):
        if "entity_type" in node and "entity_id" in node and ptr:
            yield node["entity_type"], node["entity_id"], ptr
        for k, v in node.items():
            p = f"{ptr}/{k}"
            if k in REF_KEYS and isinstance(v, str):
                yield REF_KEYS[k], v, p
            elif k in REF_LIST_KEYS and isinstance(v, list):
                for i, x in enumerate(v):
                    yield REF_LIST_KEYS[k], x, f"{p}/{i}"
            elif k == "related" and isinstance(v, list):
                for i, x in enumerate(v):
                    yield x["type"], x["id"], f"{p}/{i}"
            else:
                yield from iter_refs(v, p)
    elif isinstance(node, list):
        for i, x in enumerate(node):
            yield from iter_refs(x, f"{ptr}/{i}")


def iter_source_ids(node, ptr=""):
    if isinstance(node, dict):
        for k, v in node.items():
            p = f"{ptr}/{k}"
            if k == "source_id" and isinstance(v, str):
                yield v, p
            elif k == "source_ids" and isinstance(v, list):
                for i, x in enumerate(v):
                    yield x, f"{p}/{i}"
            else:
                yield from iter_source_ids(v, p)
    elif isinstance(node, list):
        for i, x in enumerate(node):
            yield from iter_source_ids(x, f"{ptr}/{i}")


def check_integrity(repo: Repo, report: Report, report_stale: bool = False) -> None:
    index: dict[tuple[str, str], Item] = {}
    for it in repo.items:
        key = (it.type, it.id)
        if key in index:
            report.error(it.rel, f"duplicate {it.type} id '{it.id}' (also {index[key].rel})")
        index[key] = it
    tracked = repo.config.get("tracked_game_version")
    patch_versions = {it.data["game_version"]: it for it in repo.items if it.type == "patch"}

    names_seen: dict[tuple[str, str], list[str]] = defaultdict(list)
    for it in repo.items:
        d = it.data
        # sources exist
        for sid, ptr in iter_source_ids(d):
            if sid not in repo.sources:
                report.error(it.rel, f"{ptr}: unknown source id '{sid}' (add it to sources/sources.json first)")
        # official/datamined claims need a matching source class
        fc, status = d.get("fact_class"), d.get("record_status")
        if fc in ("official", "datamined") and status != "stub":
            classes = {repo.sources[s["source_id"]]["default_fact_class"] for s in d.get("sources", []) if s["source_id"] in repo.sources}
            allowed = {"official"} if fc == "official" else {"official", "datamined"}
            if not classes & allowed:
                report.error(it.rel, f"fact_class '{fc}' requires at least one source whose default_fact_class is {sorted(allowed)}")
        for p, spec in (d.get("field_provenance") or {}).items():
            if spec["fact_class"] == "official" and not any(
                    repo.sources.get(s, {}).get("default_fact_class") == "official" for s in spec["source_ids"]):
                report.error(it.rel, f"field_provenance {p}: 'official' requires an official source")
        # references resolve
        for rtype, rid, ptr in iter_refs(d):
            if (rtype, rid) not in index:
                report.error(it.rel, f"{ptr}: unresolved reference {rtype}:{rid} (create a stub record first)")
        # versions
        for key in ("introduced_in", "removed_in", "last_verified_version", "applies_from", "applies_to"):
            v = d.get(key)
            if v and tracked and vtuple(v) > vtuple(tracked):
                report.error(it.rel, f"{key} {v} is newer than tracked_game_version {tracked}")
        a, r = d.get("introduced_in") or d.get("applies_from"), d.get("removed_in") or d.get("applies_to")
        if a and r and vtuple(r) < vtuple(a):
            report.error(it.rel, f"removed/applies_to version {r} precedes introduction {a}")
        for v in {d.get("introduced_in"), d.get("last_verified_version")} - {None}:
            if patch_versions and v not in patch_versions:
                report.warn(it.rel, f"no patch record for referenced version {v}")
        # taxonomy values
        if it.type in ("character", "weapon"):
            _tax(repo, report, it, "weapon-type", d.get("weapon_type"))
        if it.type == "character":
            _tax(repo, report, it, "element", d.get("element"))
        if it.type == "enemy":
            for w in d.get("weaknesses", []):
                _tax(repo, report, it, "element", w)
        # patches
        if it.type == "patch":
            expect = "patch-" + d["game_version"].replace(".", "-")
            if d["id"] != expect:
                report.error(it.rel, f"patch id must be '{expect}'")
        if it.kind == "entity":
            names_seen[(it.type, d["names"]["en"].casefold())].append(it.id)
        if report_stale and tracked and d.get("last_verified_version") and status in ("draft", "verified") \
                and vtuple(d["last_verified_version"]) < vtuple(tracked):
            report.notes.append(f"STALE {it.rel}: last verified in {d['last_verified_version']}, tracked {tracked}")
    for (t, name), ids in names_seen.items():
        if len(ids) > 1:
            report.warn(f"data ({t})", f"possible duplicate/conflict: ids {ids} share the English name '{name}'")
    if tracked and tracked not in patch_versions:
        report.warn("knowledge.config.json", f"tracked_game_version {tracked} has no patch record")


def _tax(repo: Repo, report: Report, it: Item, taxonomy: str, value) -> None:
    if value is None or taxonomy not in repo.taxonomies:
        return
    if value not in repo.taxonomies[taxonomy]:
        report.error(it.rel, f"'{value}' is not a value of taxonomy '{taxonomy}' ({sorted(repo.taxonomies[taxonomy])})")


def run(root: Path, report_stale: bool = False) -> tuple[Report, Repo]:
    report = Report()
    repo = load_repo(root, report)
    check_integrity(repo, report, report_stale)
    return report, repo


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    ap.add_argument("--strict", action="store_true", help="treat warnings as errors (used in CI)")
    ap.add_argument("--report-stale", action="store_true")
    a = ap.parse_args()
    report, repo = run(a.root.resolve(), a.report_stale)
    for m in report.errors:
        print(f"ERROR   {m}")
    for m in report.warnings:
        print(f"WARNING {m}")
    for m in report.notes:
        print(f"NOTE    {m}")
    by = defaultdict(int)
    for it in repo.items:
        by[it.type] += 1
    print(f"\n{len(repo.items)} records ({dict(sorted(by.items())) or 'none yet'}), "
          f"{len(repo.sources)} sources, {len(repo.taxonomies)} taxonomies | "
          f"{len(report.errors)} errors, {len(report.warnings)} warnings")
    return 1 if report.errors or (a.strict and report.warnings) else 0


if __name__ == "__main__":
    sys.exit(main())
