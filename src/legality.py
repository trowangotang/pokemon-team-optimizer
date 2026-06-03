"""
Format legality checks for generated and imported teams.

The engine is deliberately data-light: it enforces stable structural rules
locally and uses fetched Pokemon profiles when they are available. It returns
actionable reasons instead of just true/false so the builder and optimizer can
filter, repair, and explain legality problems.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


def normalize_name(value: str) -> str:
    return str(value or "").strip().lower().replace(" ", "-")


RESTRICTED_SPECIES = {
    "mewtwo", "lugia", "ho-oh", "kyogre", "groudon", "rayquaza",
    "dialga", "dialga-origin", "palkia", "palkia-origin",
    "giratina", "giratina-altered", "giratina-origin",
    "reshiram", "zekrom", "kyurem", "kyurem-black", "kyurem-white",
    "xerneas", "yveltal", "zygarde", "zygarde-10", "zygarde-50", "zygarde-complete",
    "cosmog", "cosmoem", "solgaleo", "lunala", "necrozma",
    "necrozma-dusk", "necrozma-dawn", "necrozma-ultra",
    "zacian", "zacian-crowned", "zamazenta", "zamazenta-crowned", "eternatus",
    "calyrex", "calyrex-ice", "calyrex-shadow",
    "koraidon", "miraidon", "terapagos", "terapagos-terastal", "terapagos-stellar",
}

OU_BANNED_SPECIES = RESTRICTED_SPECIES | {
    "arceus", "arceus-bug", "arceus-dark", "arceus-dragon", "arceus-electric",
    "arceus-fairy", "arceus-fighting", "arceus-fire", "arceus-flying",
    "arceus-ghost", "arceus-grass", "arceus-ground", "arceus-ice",
    "arceus-poison", "arceus-psychic", "arceus-rock", "arceus-steel", "arceus-water",
    "darkrai", "deoxys", "deoxys-attack", "deoxys-normal", "deoxys-speed",
    "flutter-mane", "magearna", "palafin", "palafin-hero", "shaymin-sky",
    "urshifu-single-strike", "ursaluna-bloodmoon",
}

STANDARD_BANNED_ITEMS = {
    "kingsrock", "razorfang", "brightpowder", "laxincense",
}

STANDARD_BANNED_MOVES = {
    "baton-pass", "last-respects", "shed-tail",
}

STANDARD_BANNED_ABILITIES = {
    "moody", "shadow-tag",
}


@dataclass(frozen=True)
class FormatRules:
    name: str
    team_size: int = 6
    max_moves: int = 4
    species_clause: bool = True
    item_clause: bool = False
    max_restricted: int = 0
    banned_species: set[str] = field(default_factory=set)
    banned_items: set[str] = field(default_factory=set)
    banned_moves: set[str] = field(default_factory=set)
    banned_abilities: set[str] = field(default_factory=set)
    strict_learnsets: bool = False


def rules_for_format(format_: str = "ou", max_restricted: int | None = None) -> FormatRules:
    fmt = normalize_name(format_)
    standard_items = set(STANDARD_BANNED_ITEMS)
    standard_moves = set(STANDARD_BANNED_MOVES)
    standard_abilities = set(STANDARD_BANNED_ABILITIES)

    if fmt in {"vgc", "vgcbo3", "champions-vgc", "championsvgc"}:
        restricted_limit = 0 if max_restricted is None else max_restricted
        return FormatRules(
            name=fmt,
            item_clause=True,
            max_restricted=restricted_limit,
            banned_items=standard_items,
            banned_moves=standard_moves,
            banned_abilities=standard_abilities,
        )

    if fmt == "ubers":
        return FormatRules(
            name=fmt,
            max_restricted=999 if max_restricted is None else max_restricted,
            banned_items=standard_items,
            banned_moves=standard_moves,
            banned_abilities=standard_abilities,
        )

    restricted_limit = 0 if max_restricted is None else max_restricted
    return FormatRules(
        name=fmt,
        max_restricted=restricted_limit,
        banned_species=set(OU_BANNED_SPECIES),
        banned_items=standard_items,
        banned_moves=standard_moves,
        banned_abilities=standard_abilities,
    )


def _species_key(mon: dict[str, Any]) -> str:
    return normalize_name(mon.get("base_species") or mon.get("species") or mon.get("name", ""))


def _item(mon: dict[str, Any]) -> str:
    return normalize_name(mon.get("recommended_item") or mon.get("item") or mon.get("showdown", {}).get("item", ""))


def _ability(mon: dict[str, Any]) -> str:
    return normalize_name(mon.get("recommended_ability") or mon.get("ability") or mon.get("showdown", {}).get("ability", ""))


def _moves(mon: dict[str, Any]) -> list[str]:
    return [normalize_name(move) for move in (mon.get("optimized_moves") or mon.get("recommended_moves") or [])]


def _evs(mon: dict[str, Any]) -> dict[str, int]:
    evs = mon.get("optimized_evs") or mon.get("evs") or {}
    if isinstance(evs, dict):
        return {normalize_name(k): int(v or 0) for k, v in evs.items()}
    return {}


def validate_set(mon: dict[str, Any], rules: FormatRules | None = None, *, strict_learnsets: bool | None = None) -> list[str]:
    rules = rules or rules_for_format("ou")
    strict = rules.strict_learnsets if strict_learnsets is None else strict_learnsets
    name = _species_key(mon)
    problems: list[str] = []

    if not name:
        problems.append("mangler species/navn")
    if name in rules.banned_species:
        problems.append(f"{name} er bannet i {rules.name}")
    if mon.get("is_restricted") or name in RESTRICTED_SPECIES:
        if rules.max_restricted <= 0 and rules.name != "ubers":
            problems.append(f"{name} er restricted og formatet tillater 0 restricted")

    item = _item(mon)
    if item in rules.banned_items:
        problems.append(f"{item} er bannet item")

    ability = _ability(mon)
    if ability in rules.banned_abilities:
        problems.append(f"{ability} er bannet ability")

    moves = _moves(mon)
    if len(moves) > rules.max_moves:
        problems.append(f"har {len(moves)} moves, maks {rules.max_moves}")
    duplicate_moves = sorted({move for move in moves if moves.count(move) > 1})
    if duplicate_moves:
        problems.append(f"dupliserte moves: {', '.join(duplicate_moves)}")
    banned_moves = sorted(set(moves) & rules.banned_moves)
    if banned_moves:
        problems.append(f"bannede moves: {', '.join(banned_moves)}")

    learnset = {normalize_name(move) for move in mon.get("moves", []) or []}
    if strict and learnset and moves:
        illegal_moves = sorted(move for move in moves if move not in learnset)
        if illegal_moves:
            problems.append(f"moves ikke funnet i learnset: {', '.join(illegal_moves)}")

    evs = _evs(mon)
    if evs:
        total = sum(evs.values())
        if total > 510:
            problems.append(f"EV total {total} overstiger 510")
        over_cap = sorted(f"{stat}={value}" for stat, value in evs.items() if value > 252)
        if over_cap:
            problems.append(f"EV over 252: {', '.join(over_cap)}")
        negative = sorted(f"{stat}={value}" for stat, value in evs.items() if value < 0)
        if negative:
            problems.append(f"negative EVs: {', '.join(negative)}")

    return problems


def validate_team(
    team: list[dict[str, Any]],
    format_: str = "ou",
    *,
    max_restricted: int | None = None,
    strict_learnsets: bool | None = None,
) -> list[str]:
    rules = rules_for_format(format_, max_restricted=max_restricted)
    problems: list[str] = []

    if len(team) > rules.team_size:
        problems.append(f"laget har {len(team)} Pokemon, maks {rules.team_size}")

    species = [_species_key(mon) for mon in team]
    if rules.species_clause:
        duplicates = sorted({name for name in species if name and species.count(name) > 1})
        if duplicates:
            problems.append(f"species clause brutt: {', '.join(duplicates)}")

    items = [_item(mon) for mon in team if _item(mon) and _item(mon) not in {"unknown", "nothing"}]
    if rules.item_clause:
        duplicate_items = sorted({item for item in items if items.count(item) > 1})
        if duplicate_items:
            problems.append(f"item clause brutt: {', '.join(duplicate_items)}")

    restricted_count = sum(1 for mon in team if mon.get("is_restricted") or _species_key(mon) in RESTRICTED_SPECIES)
    if restricted_count > rules.max_restricted:
        problems.append(f"{restricted_count} restricted, maks {rules.max_restricted}")

    for mon in team:
        for problem in validate_set(mon, rules, strict_learnsets=strict_learnsets):
            problems.append(f"{_species_key(mon) or 'ukjent'}: {problem}")

    return problems


def is_legal_team(
    team: list[dict[str, Any]],
    format_: str = "ou",
    *,
    max_restricted: int | None = None,
    strict_learnsets: bool | None = None,
) -> bool:
    return not validate_team(
        team,
        format_,
        max_restricted=max_restricted,
        strict_learnsets=strict_learnsets,
    )


def filter_legal_candidates(
    candidates: list[dict[str, Any]],
    format_: str = "ou",
    *,
    max_restricted: int | None = None,
) -> tuple[list[dict[str, Any]], list[tuple[str, list[str]]]]:
    rules = rules_for_format(format_, max_restricted=max_restricted)
    legal = []
    rejected = []
    for mon in candidates:
        problems = validate_set(mon, rules)
        if problems:
            rejected.append((_species_key(mon), problems))
        else:
            legal.append(mon)
    return legal, rejected
