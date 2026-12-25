"""Collect Resonator candidate data & lore from SoraichCore/tag.

Source of truth: https://soraichcore.github.io/tag/ (registered as soraichcore-tag).
Contract (docs/AUTOMATION.md):
- Idempotent: writes candidate records into inbox/data/characters/<id>.json.
- Never sets record_status='verified' (always 'draft').
- Includes genuine sources[] with retrieved_at.
- Respects community_verified fact class.
"""
from __future__ import annotations

import json
import re
import urllib.request
from datetime import date
from pathlib import Path

SOURCE_ID = "soraichcore-tag"
INDEX_URL = "https://cdn.jsdelivr.net/gh/SoraichCore/tag@main/wuthering-waves/index.json"
RAW_INDEX_URL = "https://raw.githubusercontent.com/SoraichCore/tag/main/wuthering-waves/index.json"
NO_DATA = "no data yet"

SLUG_ALIASES = {
    "lucielle": "lucille",
}


def _get_json(url: str, fallback_url: str | None = None, timeout: int = 30) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "wuwa-knowledge-collector/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        if fallback_url:
            req_fb = urllib.request.Request(fallback_url, headers={"User-Agent": "wuwa-knowledge-collector/1.0"})
            with urllib.request.urlopen(req_fb, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        raise


def _clean_val(v):
    if v is None:
        return None
    if isinstance(v, str):
        s = v.strip()
        if not s or s.lower() == NO_DATA:
            return None
        return s
    return v


def _slug(name_or_slug: str) -> str:
    s = name_or_slug.lower().strip()
    s = SLUG_ALIASES.get(s, s)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


def collect(root: Path, dry_run: bool = False) -> dict:
    today = date.today().isoformat()
    index_data = _get_json(INDEX_URL, RAW_INDEX_URL)
    chars = index_data.get("characters") or []
    if not chars:
        return {"collector": "tag-resonators", "collected": 0, "status": "empty_index"}

    out_dir = root / "inbox" / "data" / "characters"
    if not dry_run:
        out_dir.mkdir(parents=True, exist_ok=True)

    written = 0
    skipped = 0

    for item in chars:
        raw_slug = item.get("slug") or ""
        char_slug = _slug(raw_slug)
        data_url = item.get("dataUrl")
        if not data_url or not char_slug:
            skipped += 1
            continue

        raw_url = f"https://raw.githubusercontent.com/SoraichCore/tag/main/wuthering-waves/character/{raw_slug}.json"
        try:
            char_data = _get_json(data_url, raw_url)
        except Exception:
            skipped += 1
            continue

        name = _clean_val(char_data.get("name")) or raw_slug.title()
        rarity = char_data.get("rarity")
        element = _clean_val(char_data.get("element"))
        weapon_type = _clean_val(char_data.get("weaponType"))
        role_tags_raw = char_data.get("roleTags") or []
        role_tags = [_slug(t) for t in role_tags_raw if _clean_val(t)]

        lore = char_data.get("lore") or {}
        intro = _clean_val(lore.get("Introduction"))
        personality = _clean_val(lore.get("Personality"))

        profile: dict[str, dict] = {}
        if intro:
            profile["introduction"] = {"en": intro}
        if personality:
            profile["personality"] = {"en": personality}

        # Build candidate record schema compliant with urn:wuwa-kb:character
        record: dict = {
            "schema_version": "1.0",
            "id": char_slug,
            "entity_type": "character",
            "names": {"en": name},
            "record_status": "draft",
            "fact_class": "community_verified",
            "sources": [
                {
                    "source_id": SOURCE_ID,
                    "url": data_url,
                    "locator": f"wuthering-waves/character/{raw_slug}.json",
                    "retrieved_at": today,
                    "note": f"Character dataset from TAG (status: {item.get('status') or 'unknown'})",
                }
            ],
        }

        if isinstance(rarity, int) and 1 <= rarity <= 5:
            record["rarity"] = rarity
        if element:
            record["element"] = element.lower()
        if weapon_type:
            record["weapon_type"] = weapon_type.lower()
        if role_tags:
            record["role_tags"] = role_tags
        if profile:
            record["profile"] = profile

        # Level 90 stats if available
        stats_list = char_data.get("stats") or []
        max_stat_row = None
        for row in stats_list:
            if row.get("level") == 90:
                max_stat_row = row
                break
        if not max_stat_row and stats_list:
            max_stat_row = stats_list[-1]

        if max_stat_row and max_stat_row.get("level"):
            record["stats"] = {
                "base_hp": max_stat_row.get("hp", 0),
                "base_atk": max_stat_row.get("atk", 0),
                "base_def": max_stat_row.get("def", 0),
            }

        # Related weapon if listed
        weapon_name = _clean_val(char_data.get("weaponName"))
        if weapon_name:
            weapon_id = _slug(weapon_name)
            record["related"] = [{"type": "weapon", "id": weapon_id, "relation": "signature_weapon"}]

        if not dry_run:
            target_path = out_dir / f"{char_slug}.json"
            target_path.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        written += 1

    return {
        "collector": "tag-resonators",
        "collected": written,
        "skipped": skipped,
        "status": "ok",
    }
