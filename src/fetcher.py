import requests
import json
import time
import os
from pathlib import Path

CACHE_DIR = Path("data/cache")
CACHE_DIR.mkdir(parents=True, exist_ok=True)

POKEAPI_BASE = "https://pokeapi.co/api/v2"
SMOGON_BASE = "https://raw.githubusercontent.com/smogon/pokemon-showdown/master/data"

POKEMON_NAME_ALIASES = {
    # Smogon often reports the base display name while PokeAPI requires a form.
    "basculegion": "basculegion-male",
    "indeedee": "indeedee-male",
    "urshifu": "urshifu-single-strike",
    "keldeo": "keldeo-ordinary",
    "landorus": "landorus-incarnate",
    "thundurus": "thundurus-incarnate",
    "tornadus": "tornadus-incarnate",
    "enamorus": "enamorus-incarnate",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _cache_path(key: str) -> Path:
    safe = key.replace("/", "_").replace(" ", "_")
    return CACHE_DIR / f"{safe}.json"


def _load_cache(key: str):
    p = _cache_path(key)
    if p.exists():
        with open(p) as f:
            return json.load(f)
    return None


def _save_cache(key: str, data):
    with open(_cache_path(key), "w") as f:
        json.dump(data, f)


def _get(url: str, cache_key: str = None, retries: int = 2):
    if cache_key:
        cached = _load_cache(cache_key)
        if cached is not None:
            return cached

    for attempt in range(retries):
        try:
            r = requests.get(url, timeout=6)
            if 400 <= r.status_code < 500:
                r.raise_for_status()
            r.raise_for_status()
            data = r.json()
            if cache_key:
                _save_cache(cache_key, data)
            return data
        except requests.RequestException as e:
            if attempt == retries - 1:
                raise
            time.sleep(1.5 ** attempt)


# ---------------------------------------------------------------------------
# PokéAPI
# ---------------------------------------------------------------------------

def _pokemon_api_name(name: str) -> str:
    normalized = name.lower().strip().replace(" ", "-")
    return POKEMON_NAME_ALIASES.get(normalized, normalized)


def get_pokemon(name: str) -> dict:
    """
    Henter grunndata for én Pokémon fra PokéAPI.
    Returnerer navn, typer, stats og moves.
    """
    requested_name = name.lower().strip().replace(" ", "-")
    api_name = _pokemon_api_name(requested_name)
    data = _get(f"{POKEAPI_BASE}/pokemon/{api_name}", cache_key=f"pokemon_{api_name}")

    types = [t["type"]["name"] for t in data["types"]]
    stats = {s["stat"]["name"]: s["base_stat"] for s in data["stats"]}
    moves = [m["move"]["name"] for m in data["moves"]]

    return {
        "name": requested_name,
        "api_name": data["name"],
        "id": data["id"],
        "types": types,
        "stats": stats,
        "moves": moves,
        "base_stat_total": sum(stats.values()),
    }


def get_move_type(move_name: str) -> str | None:
    """
    Henter typen til et move fra PokeAPI.
    Returnerer None hvis movet ikke finnes eller ikke har type.
    """
    move_name = move_name.lower().strip().replace(" ", "-")
    data = _get(f"{POKEAPI_BASE}/move/{move_name}", cache_key=f"move_{move_name}")
    move_type = data.get("type", {})
    return move_type.get("name")


def get_move_profile(move_name: str) -> dict:
    """
    Henter kamprelevant move-data fra PokeAPI.
    Brukes av den forenklede kampmodellen til type, kategori, power og priority.
    """
    move_name = move_name.lower().strip().replace(" ", "-")
    data = _get(f"{POKEAPI_BASE}/move/{move_name}", cache_key=f"move_{move_name}")
    return {
        "name": data.get("name", move_name),
        "type": data.get("type", {}).get("name"),
        "category": data.get("damage_class", {}).get("name"),
        "power": data.get("power") or 0,
        "accuracy": data.get("accuracy") or 100,
        "priority": data.get("priority") or 0,
        "target": data.get("target", {}).get("name", ""),
    }


def get_type_chart() -> dict:
    """
    Henter komplett type-effektivitetstabell fra PokéAPI.
    Returnerer dict: {type -> {double_damage_to, half_damage_to, no_damage_to,
                               double_damage_from, half_damage_from, no_damage_from}}
    """
    cached = _load_cache("type_chart")
    if cached:
        return cached

    all_types_data = _get(f"{POKEAPI_BASE}/type?limit=20", cache_key="all_types")
    chart = {}

    for entry in all_types_data["results"]:
        type_name = entry["name"]
        if type_name in ("unknown", "shadow"):
            continue
        data = _get(f"{POKEAPI_BASE}/type/{type_name}", cache_key=f"type_{type_name}")
        dr = data["damage_relations"]
        chart[type_name] = {
            "double_damage_to":   [t["name"] for t in dr["double_damage_to"]],
            "half_damage_to":     [t["name"] for t in dr["half_damage_to"]],
            "no_damage_to":       [t["name"] for t in dr["no_damage_to"]],
            "double_damage_from": [t["name"] for t in dr["double_damage_from"]],
            "half_damage_from":   [t["name"] for t in dr["half_damage_from"]],
            "no_damage_from":     [t["name"] for t in dr["no_damage_from"]],
        }
        time.sleep(0.2)  # vær snill mot APIet

    _save_cache("type_chart", chart)
    return chart


# ---------------------------------------------------------------------------
# Smogon usage-data
# ---------------------------------------------------------------------------

SMOGON_FORMAT_MAP = {
    "ou":  "gen9ou",
    "uu":  "gen9uu",
    "ru":  "gen9ru",
    "nu":  "gen9nu",
    "vgc": "gen9championsvgc2026regma",
    "vgcbo3": "gen9championsvgc2026regmabo3",
    "doubles": "gen9doublesou",
    "doublesubers": "gen9doublesubers",
    "ubers": "gen9ubers",
}


RESTRICTED_NAMES = {
    "mewtwo", "lugia", "ho-oh", "kyogre", "groudon", "rayquaza",
    "dialga", "palkia", "giratina-altered", "giratina-origin",
    "reshiram", "zekrom", "kyurem", "kyurem-black", "kyurem-white",
    "xerneas", "yveltal", "zygarde", "cosmog", "cosmoem", "solgaleo", "lunala",
    "necrozma", "necrozma-dusk", "necrozma-dawn", "necrozma-ultra",
    "zacian", "zacian-crowned", "zamazenta", "zamazenta-crowned", "eternatus",
    "koraidon", "miraidon", "terapagos",
}

VGC_ROLE_MOVES = {
    "protect": "has_protect",
    "tailwind": "has_tailwind",
    "trick-room": "has_trick_room",
    "follow-me": "has_follow_me",
    "rage-powder": "has_rage_powder",
    "wide-guard": "has_wide_guard",
    "fake-out": "has_fake_out",
    "spore": "has_spore",
    "sunny-day": "has_sunny_day",
    "rain-dance": "has_rain_dance",
    "snow-scape": "has_snow_scape",
    "sandstorm": "has_sandstorm",
}


def _norm_move(move_name: str) -> str:
    return move_name.lower().strip().replace(" ", "-")


def _detect_restricted(name: str, bst: int, smogon_entry: dict | None = None) -> bool:
    """
    Grov restricted-deteksjon:
    - Navn er i kjent restricted-liste
    - Smogon tier/rank indikerer restricted/uber
    - Svært høy BST brukes som fallback-signal
    """
    normalized = name.lower().strip().replace(" ", "-")

    if normalized in RESTRICTED_NAMES:
        return True

    if smogon_entry:
        tier = str(
            smogon_entry.get("tier")
            or smogon_entry.get("smogon_tier")
            or smogon_entry.get("format")
            or ""
        ).lower()

        if "restricted" in tier:
            return True

        # Ikke alle Ubers er restricted, men i VGC-kontekst er dette et nyttig signal.
        if "uber" in tier and bst >= 670:
            return True

    return bst >= 670


def _extract_vgc_move_flags(all_moves: list[str], recommended_moves: list[str] | None = None) -> dict:
    """
    Lager egne felt for VGC-relevante moves.
    Bruker både PokéAPI-moves og Smogon-anbefalte moves.
    """
    move_set = {_norm_move(m) for m in all_moves}
    recommended_set = {_norm_move(m) for m in (recommended_moves or [])}
    combined = move_set | recommended_set

    flags = {}
    for move, field in VGC_ROLE_MOVES.items():
        flags[field] = move in combined
        flags[f"recommended_{field}"] = move in recommended_set

    flags["vgc_support_moves"] = sorted(move for move in VGC_ROLE_MOVES if move in combined)
    flags["recommended_vgc_support_moves"] = sorted(move for move in VGC_ROLE_MOVES if move in recommended_set)
    return flags


def get_smogon_usage(format_: str = "ou", top_n: int = 50) -> list[dict]:
    """
    Henter de mest brukte Pokémon for et gitt format fra Smogon.
    Returnerer liste med {name, usage_percent, item, ability, moves, nature}.

    format_ kan være: ou, uu, ru, nu, vgc, ubers
    """
    fmt = SMOGON_FORMAT_MAP.get(format_.lower(), f"gen9{format_.lower()}")

    # Smogon usage-data ligger per måned under /stats/YYYY-MM/chaos/.
    # Prøv noen nyere måneder og ratings før fallback.
    months = ["2026-04", "2026-03", "2026-02", "2026-01", "2025-12"]
    ratings = ["1760", "1630", "1500", "0"]

    cached = None
    for month in months:
        for rating in ratings:
            url = f"https://www.smogon.com/stats/{month}/chaos/{fmt}-{rating}.json"
            cache_key = f"smogon_usage_{fmt}_{month}_{rating}"
            try:
                cached = _get(url, cache_key=cache_key)
                break
            except requests.RequestException:
                continue
        if cached is not None:
            break

    if cached is None:
        print(f"[!] Kunne ikke hente Smogon-data for {fmt}, faller tilbake til PokéAPI-liste")
        return _fallback_top_pokemon(top_n)

    # Smogon usage-format: {"data": {"PokemonName": {"usage": 0.xx, ...}}}
    data = cached.get("data", {})
    sorted_mons = sorted(data.items(), key=lambda x: x[1].get("usage", 0), reverse=True)

    results = []
    for name, info in sorted_mons[:top_n]:
        entry = {
            "name": name.lower().replace(" ", "-"),
            "usage_percent": round(info.get("usage", 0) * 100, 2),
            "tier": info.get("tier", info.get("Tier", "")),
            "smogon_tier": info.get("tier", info.get("Tier", "")),
        }
        # Hent anbefalte sets hvis tilgjengelig
        moves_counter = info.get("Moves", {})
        items_counter = info.get("Items", {})
        abilities_counter = info.get("Abilities", {})
        natures_counter = info.get("Natures", {})

        entry["move_options"] = _top_weighted_options(moves_counter, limit=12)
        entry["item_options"] = _top_weighted_options(items_counter, limit=8)
        entry["ability_options"] = _top_weighted_options(abilities_counter, limit=5)
        entry["nature_options"] = _top_weighted_options(natures_counter, limit=5)
        entry["spread_options"] = _top_weighted_options(info.get("Spreads", {}), limit=5)

        entry["top_moves"] = [m["name"] for m in entry["move_options"][:4]]
        entry["top_item"] = entry["item_options"][0]["name"] if entry["item_options"] else "Unknown"
        entry["top_ability"] = entry["ability_options"][0]["name"] if entry["ability_options"] else "Unknown"
        entry["top_nature"] = entry["nature_options"][0]["name"] if entry["nature_options"] else "Unknown"
        results.append(entry)

    return results


def _top_weighted_options(counter: dict, limit: int = 8) -> list[dict]:
    """Konverterer Smogon counter-dict til sorterte alternativer med vekter."""
    if not counter:
        return []
    sorted_items = sorted(counter.items(), key=lambda item: item[1], reverse=True)
    return [
        {"name": str(name).lower().replace(" ", "-"), "weight": weight}
        for name, weight in sorted_items[:limit]
    ]


def _fallback_top_pokemon(n: int) -> list[dict]:
    """Enkel fallback: returnerer kjente OU-Pokémon hardkodet."""
    names = [
        "garchomp", "dragonite", "tyranitar", "ferrothorn", "toxapex",
        "landorus-therian", "clefable", "corviknight", "heatran", "volcarona",
        "urshifu-single-strike", "weavile", "kartana", "tapu-koko", "tapu-lele",
    ]
    return [{
        "name": n,
        "usage_percent": 0.0,
        "top_moves": [],
        "top_item": "",
        "top_ability": "",
        "top_nature": "",
        "move_options": [],
        "item_options": [],
        "ability_options": [],
        "nature_options": [],
        "spread_options": [],
        "tier": "",
        "smogon_tier": "",
    } for n in names[:n]]


# ---------------------------------------------------------------------------
# Hent full Pokémon-profil (PokéAPI + Smogon kombinert)
# ---------------------------------------------------------------------------

def get_full_profile(name: str, smogon_entry: dict = None) -> dict:
    """
    Kombinerer PokéAPI-data med Smogon-anbefalinger for én Pokémon.
    """
    profile = get_pokemon(name)

    recommended_moves = []
    if smogon_entry:
        recommended_moves = smogon_entry.get("top_moves", [])
        profile["usage_percent"] = smogon_entry.get("usage_percent", 0)
        profile["recommended_moves"] = recommended_moves
        profile["recommended_item"] = smogon_entry.get("top_item", "")
        profile["recommended_ability"] = smogon_entry.get("top_ability", "")
        profile["recommended_nature"] = smogon_entry.get("top_nature", "")
        profile["move_options"] = smogon_entry.get("move_options", [])
        profile["item_options"] = smogon_entry.get("item_options", [])
        profile["ability_options"] = smogon_entry.get("ability_options", [])
        profile["nature_options"] = smogon_entry.get("nature_options", [])
        profile["spread_options"] = smogon_entry.get("spread_options", [])
        profile["tier"] = smogon_entry.get("tier", "")
        profile["smogon_tier"] = smogon_entry.get("smogon_tier", smogon_entry.get("tier", ""))
    else:
        profile["usage_percent"] = 0
        profile["recommended_moves"] = []
        profile["recommended_item"] = ""
        profile["recommended_ability"] = ""
        profile["recommended_nature"] = ""
        profile["move_options"] = []
        profile["item_options"] = []
        profile["ability_options"] = []
        profile["nature_options"] = []
        profile["spread_options"] = []
        profile["tier"] = ""
        profile["smogon_tier"] = ""

    profile["is_restricted"] = _detect_restricted(
        profile["name"],
        profile["base_stat_total"],
        smogon_entry,
    )

    profile.update(_extract_vgc_move_flags(profile.get("moves", []), recommended_moves))

    return profile


# ---------------------------------------------------------------------------
# Kjapp test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    print("=== Tester PokéAPI ===")
    mon = get_pokemon("garchomp")
    print(f"{mon['name']} | Typer: {mon['types']} | BST: {mon['base_stat_total']}")

    print("\n=== Henter Smogon OU top 10 ===")
    top = get_smogon_usage("ou", top_n=10)
    for p in top:
        print(f"  {p['name']:20} {p['usage_percent']}%  |  Item: {p['top_item']}")

    print("\n=== Full profil: Corviknight ===")
    smogon_entry = next((p for p in top if p["name"] == "corviknight"), None)
    profile = get_full_profile("corviknight", smogon_entry)
    print(json.dumps(profile, indent=2))
