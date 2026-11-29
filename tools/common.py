"""Shared helpers for the WuWa Knowledge Engine tooling."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from referencing.jsonschema import DRAFT202012

DEFAULT_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_URN = "urn:wuwa-kb:"

# entity_type -> directory under data/. Single source of truth for layout.
ENTITY_TYPES: dict[str, str] = {
    "character": "characters",
    "weapon": "weapons",
    "echo": "echoes",
    "sonata_effect": "sonata-effects",
    "enemy": "enemies",
    "material": "materials",
    "region": "regions",
    "quest": "quests",
    "event": "events",
    "achievement": "achievements",
    "team_composition": "team-compositions",
    "build": "builds",
    "endgame_content": "endgame",
    "patch": "patches",
}
FACT_CLASS_RANK = {"official": 0, "datamined": 1, "community_verified": 2, "community_theorycraft": 3}


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def error(self, where: str, msg: str) -> None:
        self.errors.append(f"{where}: {msg}")

    def warn(self, where: str, msg: str) -> None:
        self.warnings.append(f"{where}: {msg}")


@dataclass
class Item:
    kind: str  # "entity" | "document"
    type: str  # entity_type, or "document"
    id: str
    rel: str  # POSIX path relative to repo root
    data: dict
    body: str = ""


def canonical_json(data) -> str:
    return json.dumps(data, indent=2, ensure_ascii=False) + "\n"


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    return sha256_bytes(p.read_bytes())


def vtuple(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in version.split("."))


def load_registry(root: Path) -> Registry:
    reg = Registry()
    for p in sorted((root / "schemas").glob("*.schema.json")):
        schema = json.loads(p.read_text("utf-8"))
        reg = reg.with_resource(schema["$id"], Resource.from_contents(schema, default_specification=DRAFT202012))
    return reg


def validator_for(registry: Registry, name: str) -> Draft202012Validator:
    return Draft202012Validator(
        {"$ref": SCHEMA_URN + name}, registry=registry, format_checker=Draft202012Validator.FORMAT_CHECKER
    )


def schema_errors(validator: Draft202012Validator, instance) -> list[str]:
    out = []
    for e in sorted(validator.iter_errors(instance), key=lambda e: [str(x) for x in e.absolute_path]):
        ptr = "/" + "/".join(str(x) for x in e.absolute_path)
        out.append(f"{ptr}: {e.message[:300]}")
    return out


class _Loader(yaml.SafeLoader):
    """YAML loader that keeps ISO dates as strings (JSON Schema expects strings)."""


_Loader.yaml_implicit_resolvers = {
    k: [(t, r) for t, r in v if t != "tag:yaml.org,2002:timestamp"]
    for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
_FM_RE = re.compile(r"\A---\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|\Z)(.*)\Z", re.S)


def parse_front_matter(text: str) -> tuple[dict | None, str]:
    """Return (front_matter, body). front_matter is None when absent. Raises yaml.YAMLError."""
    m = _FM_RE.match(text)
    if not m:
        return None, text
    return yaml.load(m.group(1), Loader=_Loader), m.group(2)


def iter_headings(body: str) -> Iterator[tuple[int, str, int]]:
    """Yield (level, title, line_no) for ATX headings outside fenced code blocks."""
    fence = False
    for n, line in enumerate(body.splitlines(), 1):
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
            continue
        if fence:
            continue
        m = re.match(r"^(#{1,6})\s+(.+?)\s*#*\s*$", line)
        if m:
            yield len(m.group(1)), m.group(2), n
