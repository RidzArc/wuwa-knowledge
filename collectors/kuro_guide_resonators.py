"""Collect Resonator records from the official Kuro guide API.

Source of truth: guide-server.aki-game.net (registered as kuro-guide-server).
This collector is idempotent and only writes to inbox/data/characters/.
"""
from __future__ import annotations

import json
import re
import urllib.request
from datetime import date
from pathlib import Path

BASE = "https://guide-server.aki-game.net"
SOURCE_IDS = ["kuro-guide-server", "kuro-guide-res-cdn"]

ELEMENT_MAP = {
    "1": "glacio", "2": "fusion", "3": "electro", "4": "aero", "5": "spectro", "6": "havoc",
}

# Legacy manual overrides. /role/info does not expose weapon_type, so new
# resonators are resolved automatically from Kuro's guide endpoint first
# (see fetch_weapon_type_from_guide); this map is only a fast fallback.
KNOWN_WEAPON_BY_ID = {
    "1402":"sword","1404":"sword","1405":"sword","1202":"sword","1203":"sword","1204":"sword","1205":"sword","1206":"sword","1207":"sword","1208":"sword","1209":"sword","1210":"sword","1211":"sword","1212":"sword",
    "1102":"sword","1103":"rectifier","1104":"gauntlets","1105":"rectifier","1106":"gauntlets","1107":"pistols","1108":"sword","1109":"pistols","1110":"pistols",
    "1301":"broadblade","1302":"sword","1303":"rectifier","1304":"broadblade","1305":"gauntlets","1306":"broadblade","1307":"sword","1308":"sword","1309":"pistols","1310":"pistols","1311":"pistols","1312":"broadblade",
    "1501":"rectifier","1502":"sword","1503":"rectifier","1504":"pistols","1505":"rectifier","1506":"rectifier","1507":"rectifier","1508":"pistols","1509":"broadblade","1510":"rectifier","1511":"rectifier","1512":"pistols",
    "1601":"broadblade","1602":"broadblade","1603":"sword","1604":"sword","1605":"sword","1606":"broadblade","1607":"rectifier","1608":"broadblade","1609":"rectifier","1610":"gauntlets",
    "1410":"gauntlets","1411":"gauntlets","1412":"gauntlets","1413":"sword","1403":"pistols","1406":"pistols","1407":"pistols","1408":"pistols","1409":"broadblade",
}

WEAPON_TYPES = {"sword", "broadblade", "gauntlets", "pistols", "rectifier"}


def _get_json(url: str, timeout: int = 30) -> dict:
    req = urllib.request.Request(url, headers={"x-language": "en"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _slug(name: str) -> str:
    import unicodedata
    s = "".join(ch for ch in unicodedata.normalize("NFD", name) if unicodedata.category(ch) != "Mn")
    s = s.lower().replace(":", " ").replace("&", " and ")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


def _en_text(texts):
    if isinstance(texts, list):
        for t in texts:
            if isinstance(t, dict) and t.get("language") == "en":
                return t
        for t in texts:
            if isinstance(t, dict):
                return t
    return {}


def _clean_desc(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _skill_type_name(skill):
    st = skill.get("skillType")
    if isinstance(st, dict):
        texts = st.get("texts")
        if isinstance(texts, list):
            return _en_text(texts).get("name") or "Skill"
        if isinstance(texts, str):
            return texts or "Skill"
    return "Skill"


def fetch_role_ids(timeout: int = 30) -> list[str]:
    data = _get_json(f"{BASE}/role/avatar/list?_t=1", timeout=timeout)
    ids = []
    for it in data.get("data") or []:
        rid = it.get("roleGbId")
        if rid is not None:
            ids.append(str(rid))
    return sorted(set(ids), key=lambda x: int(x) if x.isdigit() else x)


def fetch_role(role_gb_id: str, timeout: int = 30) -> dict:
    data = _get_json(f"{BASE}/role/info?roleGbId={role_gb_id}&_t=1", timeout=timeout)
    if data.get("code") != 200 or not isinstance(data.get("data"), dict):
        raise RuntimeError(f"role/info failed for {role_gb_id}: {data.get('code')} {data.get('message')}")
    return data["data"]


def fetch_weapon_type_from_guide(role_gb_id: str, timeout: int = 30) -> str | None:
    """Infer weapon_type from official Kuro build guides for a resonator.

    /role/avatar/list and /role/info omit weapon_type, but /introduction/info
    includes weapon.items[].weaponType.texts, whose recommended weapons are
    always compatible with the resonator's weapon class.
    """
    try:
        listing = _get_json(f"{BASE}/introduction/list?roleGbId={role_gb_id}&_t=1", timeout=timeout)
        guides = sorted((listing.get("data") or []), key=lambda g: g.get("likeCount") or 0, reverse=True)
        for guide in guides[:3]:
            gid = guide.get("id")
            if gid is None:
                continue
            detail = _get_json(
                f"{BASE}/introduction/info?roleGbId={role_gb_id}&id={gid}&_t=1", timeout=timeout
            )
            items = ((detail.get("data") or {}).get("weapon") or {}).get("items") or []
            for item in items:
                wt = item.get("weaponType")
                texts = wt.get("texts") if isinstance(wt, dict) else None
                name = (_en_text(texts).get("name") or "").strip().lower()
                if name in WEAPON_TYPES:
                    return name
    except Exception as exc:
        print(f"WARNING: could not infer weapon_type from Kuro guide for {role_gb_id}: {exc}")
    return None


def _find_existing(root: Path, role_gb_id: str, slug: str):
    p = root / "data" / "characters" / f"{slug}.json"
    if p.exists():
        return p, json.loads(p.read_text("utf-8"))
    for fp in (root / "data" / "characters").glob("*.json"):
        try:
            obj = json.loads(fp.read_text("utf-8"))
        except Exception:
            continue
        if obj.get("id") == slug or f"roleGbId={role_gb_id}" in json.dumps(obj.get("sources", [])):
            return fp, obj
    return p, None


def build_candidate(role: dict, retrieved_at: str, existing: dict | None = None) -> dict:
    role_gb_id = str(role.get("roleGbId"))
    en = _en_text(role.get("texts"))
    name = (en.get("name") or (existing or {}).get("names", {}).get("en") or f"role-{role_gb_id}")
    slug = (existing or {}).get("id") or _slug(name)
    element = ELEMENT_MAP.get(str((role.get("element") or {}).get("gbId")), (existing or {}).get("element"))
    weapon_type = (
        (existing or {}).get("weapon_type")
        or KNOWN_WEAPON_BY_ID.get(role_gb_id)
        or fetch_weapon_type_from_guide(role_gb_id)
    )
    if not weapon_type:
        print(
            f"WARNING: Unknown weapon_type for roleGbId={role_gb_id} name={name}; "
            "skipping this character instead of failing the collector."
        )
        return None

    skills = []
    matched_existing_ids = set()
    for i, sk in enumerate(role.get("skills") or [], 1):
        en_sk = _en_text(sk.get("texts"))
        sk_name = en_sk.get("name") or f"Skill {i}"
        desc = _clean_desc(en_sk.get("description") or "")
        sk_type = _skill_type_name(sk)
        sk_id = f"{slug}-skill-{i}"
        if existing:
            for esk in existing.get("skills", []):
                if esk.get("names", {}).get("en") == sk_name and esk.get("type") == sk_type:
                    sk_id = esk.get("id", sk_id)
                    matched_existing_ids.add(sk_id)
                    break
        entry = {"id": sk_id, "type": sk_type, "names": {"en": sk_name}}
        if desc:
            entry["description"] = {"en": desc}
        skills.append(entry)
    # Preserve existing skills not returned by this endpoint (e.g. Inherent/Outro/Tune Break added manually).
    if existing:
        for esk in existing.get("skills", []):
            if esk.get("id") not in matched_existing_ids and esk.get("id") not in {s.get("id") for s in skills}:
                skills.append(esk)

    rec = {
        "schema_version": "1.0",
        "id": slug,
        "entity_type": "character",
        "names": {"en": name},
        "summary": {
            "en": ((existing or {}).get("summary", {}) or {}).get("en")
            or f"{name} is a {int(role.get('star') or 0)}-star {element.capitalize()} {weapon_type.capitalize()} Resonator in Wuthering Waves."
        },
        "record_status": "draft",
        "fact_class": "official",
        "last_verified_version": (existing or {}).get("last_verified_version") or "3.8",
        "last_verified_at": retrieved_at,
        "sources": [
            {
                "source_id": "kuro-guide-server",
                "locator": f"GET /role/info?roleGbId={role_gb_id} — official Kuro guide: identity, element, rarity, skill names/descriptions, artwork references",
                "retrieved_at": retrieved_at,
                "note": "Collected by collectors.kuro_guide_resonators from official Kuro guide endpoint.",
            },
            {
                "source_id": "kuro-guide-res-cdn",
                "locator": f"Splash art and card portrait URLs referenced by /role/info?roleGbId={role_gb_id}",
                "retrieved_at": retrieved_at,
                "note": "Artwork URLs only; images are not rehosted.",
            },
        ],
        "rarity": int(role.get("star") or 0),
        "element": element,
        "weapon_type": weapon_type,
        "role_tags": list((existing or {}).get("role_tags") or []),
        "artwork": {
            k: v for k, v in {
                "splash_art": role.get("illustrationPictureUrl"),
                "card_portrait": role.get("cardPictureUrl"),
            }.items() if isinstance(v, str) and v
        },
        "skills": skills,
    }

    for key in ["aliases", "profile", "stats", "sequence_nodes", "introduced_in"]:
        if existing and key in existing:
            rec[key] = existing[key]
    combo = _clean_desc(en.get("skillDisplay") or "")
    if combo:
        rec["combat_combo"] = {"en": combo}
    fp = dict((existing or {}).get("field_provenance") or {})
    if fp:
        rec["field_provenance"] = fp
    if existing:
        seen = {(s.get("source_id"), s.get("locator")) for s in rec["sources"]}
        for s in existing.get("sources", []):
            key = (s.get("source_id"), s.get("locator"))
            if key not in seen and s.get("source_id") in set(SOURCE_IDS) | {"senseos-wuwa", "kuro-official-patch-notes", "prydwen-wuwa"}:
                rec["sources"].append(s)
                seen.add(key)
        if existing.get("summary", {}).get("en") and len(existing["summary"]["en"]) > len(rec["summary"]["en"]):
            rec["summary"] = existing["summary"]
        if existing.get("record_status") == "verified":
            rec["record_status"] = "verified"
        if existing.get("fact_class"):
            rec["fact_class"] = existing["fact_class"]
    return rec


def collect(root: Path, dry_run: bool = False) -> dict:
    retrieved_at = date.today().isoformat()
    out_dir = root / "inbox" / "data" / "characters"
    out_dir.mkdir(parents=True, exist_ok=True)
    ids = fetch_role_ids()
    written = []
    skipped = []
    for rid in ids:
        role = fetch_role(rid)
        slug = _slug(_en_text(role.get("texts")).get("name") or rid)
        _, existing = _find_existing(root, rid, slug)
        rec = build_candidate(role, retrieved_at, existing)
        if rec is None:
            skipped.append(rid)
            continue
        target = out_dir / f"{rec['id']}.json"
        text = json.dumps(rec, indent=2, ensure_ascii=False) + "\n"
        old = target.read_text("utf-8") if target.exists() else None
        if old != text:
            written.append(target.relative_to(root).as_posix())
            if not dry_run:
                target.write_text(text, encoding="utf-8", newline="\n")
    return {
        "collector": "kuro-guide-resonators",
        "retrieved_at": retrieved_at,
        "roles_seen": len(ids),
        "written": written,
        "skipped": skipped,
    }
