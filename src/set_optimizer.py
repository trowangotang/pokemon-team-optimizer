"""
Move and item optimization helpers.

The optimizer starts from Smogon usage options and nudges them toward the role
the current team needs. It is intentionally heuristic, but it makes the chosen
sets active input to coverage and matchup scoring instead of report-only data.
"""

from __future__ import annotations

from fetcher import get_move_type


SUPPORT_MOVES = {
    "protect", "detect", "wide-guard", "quick-guard", "tailwind", "trick-room",
    "follow-me", "rage-powder", "fake-out", "spore", "will-o-wisp",
    "thunder-wave", "taunt", "helping-hand", "parting-shot", "encore",
    "icy-wind", "snarl", "reflect", "light-screen", "aurora-veil",
    "stealth-rock", "spikes", "toxic-spikes", "rapid-spin", "defog",
    "roost", "recover", "slack-off", "synthesis", "wish", "calm-mind",
    "swords-dance", "nasty-plot", "dragon-dance", "bulk-up", "iron-defense",
}

SPEED_CONTROL_MOVES = {"tailwind", "trick-room", "icy-wind", "electroweb", "thunder-wave"}
PROTECTION_MOVES = {"protect", "detect", "wide-guard", "quick-guard"}
REDIRECTION_MOVES = {"follow-me", "rage-powder"}
HAZARD_MOVES = {"stealth-rock", "spikes", "toxic-spikes", "sticky-web"}
REMOVAL_MOVES = {"rapid-spin", "defog", "mortal-spin", "tidy-up"}

CHOICE_ITEMS = {"choiceband", "choicespecs", "choicescarf"}
PHYSICAL_ITEMS = {"choiceband", "lifeorb", "clearamulet", "muscleband", "loaded-dice", "loadeddice"}
SPECIAL_ITEMS = {"choicespecs", "lifeorb", "wiseglasses", "throatspray"}
BULKY_ITEMS = {"leftovers", "sitrusberry", "rockyhelmet", "assaultvest", "aguavberry", "figyberry"}
FAST_ITEMS = {"focussash", "boosterenergy", "choicescarf", "lifeorb"}
SUPPORT_ITEMS = {"covertcloak", "safetygoggles", "mentalherb", "lightclay", "ejectbutton"}
EV_FIELDS = ("hp", "attack", "defense", "special-attack", "special-defense", "speed")
EV_LABELS = {
    "hp": "HP",
    "attack": "Atk",
    "defense": "Def",
    "special-attack": "SpA",
    "special-defense": "SpD",
    "speed": "Spe",
}
PHYSICAL_NATURES = {"adamant", "jolly", "brave", "impish", "careful"}
SPECIAL_NATURES = {"modest", "timid", "quiet", "bold", "calm"}
BULKY_NATURES = {"bold", "calm", "impish", "careful", "relaxed", "sassy"}
TRICK_ROOM_NATURES = {"brave", "quiet", "relaxed", "sassy"}

COMMON_MOVE_TYPES = {
    "protect": "normal", "detect": "fighting", "fake-out": "normal",
    "tailwind": "flying", "trick-room": "psychic", "follow-me": "normal",
    "rage-powder": "bug", "spore": "grass", "taunt": "dark",
    "parting-shot": "dark", "will-o-wisp": "fire", "icy-wind": "ice",
    "snarl": "dark", "electroweb": "electric", "earthquake": "ground",
    "rock-slide": "rock", "heat-wave": "fire", "dazzling-gleam": "fairy",
    "hyper-voice": "normal", "moonblast": "fairy", "shadow-ball": "ghost",
    "flare-blitz": "fire", "close-combat": "fighting", "headlong-rush": "ground",
    "rapid-spin": "normal", "stealth-rock": "rock", "knock-off": "dark",
    "body-press": "fighting", "u-turn": "bug", "volt-switch": "electric",
    "thunderbolt": "electric", "ice-spinner": "ice", "draco-meteor": "dragon",
    "hydro-pump": "water", "surf": "water", "make-it-rain": "steel",
}
_MOVE_TYPE_CACHE: dict[str, str | None] = {}


def normalize_name(value: str) -> str:
    return str(value or "").lower().strip().replace(" ", "-")


def _weighted_options(mon: dict, key: str, fallback_key: str) -> list[tuple[str, float]]:
    options = mon.get(key) or []
    if options:
        return [(normalize_name(o["name"]), float(o.get("weight", 0.0))) for o in options]
    fallback = mon.get(fallback_key, []) or []
    if isinstance(fallback, str):
        fallback = [fallback]
    return [(normalize_name(v), 1.0) for v in fallback]


def _usage_score(weight: float, max_weight: float) -> float:
    if max_weight <= 0:
        return 0.0
    return min(weight / max_weight, 1.0)


def _stat_role(mon: dict) -> str:
    stats = mon.get("stats", {})
    atk = stats.get("attack", 0)
    spa = stats.get("special-attack", 0)
    speed = stats.get("speed", 0)
    bulk = stats.get("hp", 0) + stats.get("defense", 0) + stats.get("special-defense", 0)

    if bulk >= 285 and max(atk, spa) < 110:
        return "support"
    if atk >= spa + 15:
        return "physical"
    if spa >= atk + 15:
        return "special"
    if speed >= 100 and max(atk, spa) >= 95:
        return "fast_offense"
    return "mixed"


def _move_type(move: str) -> str | None:
    move = normalize_name(move)
    if move in _MOVE_TYPE_CACHE:
        return _MOVE_TYPE_CACHE[move]
    if move in COMMON_MOVE_TYPES:
        return COMMON_MOVE_TYPES[move]
    try:
        move_type = get_move_type(move)
        _MOVE_TYPE_CACHE[move] = move_type
        return move_type
    except Exception:
        return None


def _move_score(mon: dict, move: str, weight: float, max_weight: float, format_: str) -> float:
    stats = mon.get("stats", {})
    role = _stat_role(mon)
    normalized = normalize_name(move)
    move_type = _move_type(normalized)

    score = _usage_score(weight, max_weight) * 5.0

    if move_type in mon.get("types", []):
        score += 1.2
    if normalized in SUPPORT_MOVES:
        score += 0.4
    if format_.startswith("vgc"):
        if normalized in PROTECTION_MOVES:
            score += 2.0
        if normalized in SPEED_CONTROL_MOVES:
            score += 1.8
        if normalized in REDIRECTION_MOVES:
            score += 1.5
        if normalized == "fake-out":
            score += 1.4
    else:
        if normalized in HAZARD_MOVES or normalized in REMOVAL_MOVES:
            score += 1.2
        if normalized in PROTECTION_MOVES:
            score -= 0.5

    if role == "physical" and stats.get("attack", 0) >= 100 and normalized in {"swords-dance", "bulk-up"}:
        score += 0.7
    if role == "special" and stats.get("special-attack", 0) >= 100 and normalized in {"calm-mind", "nasty-plot"}:
        score += 0.7

    return score


def optimize_moves(mon: dict, format_: str = "ou", move_count: int = 4) -> tuple[list[str], list[str]]:
    """Pick a balanced four-move set and return names plus detected move types."""
    options = _weighted_options(mon, "move_options", "recommended_moves")
    if not options:
        return [], []

    max_weight = max(weight for _, weight in options) or 1.0
    scored = [
        (move, _move_score(mon, move, weight, max_weight, format_), weight)
        for move, weight in options
    ]
    scored.sort(key=lambda item: (item[1], item[2]), reverse=True)

    selected: list[str] = []
    selected_types: list[str] = []

    def add(move: str) -> None:
        if len(selected) >= move_count or move in selected:
            return
        selected.append(move)
        move_type = _move_type(move)
        if move_type and move_type not in selected_types:
            selected_types.append(move_type)

    # VGC almost always wants Protect-like positioning when it is common on the set.
    if format_.startswith("vgc"):
        for move, _, _ in scored:
            if move in PROTECTION_MOVES:
                add(move)
                break

    # Preserve at least one high-value utility move before filling attacks.
    for move, _, _ in scored:
        if move in SPEED_CONTROL_MOVES or move in REDIRECTION_MOVES or move in HAZARD_MOVES or move in REMOVAL_MOVES:
            add(move)
            break

    # Prefer type diversity among attacking moves, then fill by score.
    for move, _, _ in scored:
        move_type = _move_type(move)
        if move_type and move_type not in selected_types:
            add(move)
        if len(selected) >= move_count:
            break

    for move, _, _ in scored:
        add(move)
        if len(selected) >= move_count:
            break

    return selected, selected_types


def _item_score(mon: dict, item: str, weight: float, max_weight: float, format_: str) -> float:
    stats = mon.get("stats", {})
    role = _stat_role(mon)
    normalized = normalize_name(item)
    score = _usage_score(weight, max_weight) * 6.0

    if normalized in {"nothing", "unknown", ""}:
        return score - 4.0
    if role in {"physical", "fast_offense"} and normalized in PHYSICAL_ITEMS:
        score += 1.0
    if role == "special" and normalized in SPECIAL_ITEMS:
        score += 1.0
    if role == "support" and normalized in BULKY_ITEMS | SUPPORT_ITEMS:
        score += 1.0
    if stats.get("speed", 0) >= 100 and normalized in FAST_ITEMS:
        score += 0.8
    if format_.startswith("vgc") and normalized in SUPPORT_ITEMS:
        score += 0.6
    if normalized in CHOICE_ITEMS and any(normalize_name(m) in SUPPORT_MOVES for m in mon.get("optimized_moves", [])):
        score -= 1.2

    return score


def optimize_item(mon: dict, format_: str = "ou") -> str:
    options = _weighted_options(mon, "item_options", "recommended_item")
    if not options:
        return mon.get("recommended_item", "")

    max_weight = max(weight for _, weight in options) or 1.0
    best_item, _, _ = max(
        (
            (item, _item_score(mon, item, weight, max_weight, format_), weight)
            for item, weight in options
        ),
        key=lambda item: (item[1], item[2]),
    )
    return best_item


def _parse_spread(spread: str) -> dict | None:
    if ":" not in spread:
        return None
    nature, ev_text = spread.split(":", 1)
    parts = ev_text.split("/")
    if len(parts) != 6:
        return None
    try:
        raw_evs = [int(float(part)) for part in parts]
    except ValueError:
        return None

    # VGC chaos files often encode 0-32. Scale those back toward EV values.
    if max(raw_evs) <= 32:
        evs = [min(value * 8, 252) for value in raw_evs]
    else:
        evs = [min(value, 252) for value in raw_evs]
    ev_dict = _legalize_evs(dict(zip(EV_FIELDS, evs)))

    return {
        "nature": normalize_name(nature),
        "evs": ev_dict,
        "raw": spread,
    }


def _legalize_evs(evs: dict[str, int], max_total: int = 508) -> dict[str, int]:
    """Clamp EVs to legal Showdown-friendly values while preserving the spread shape."""
    cleaned = {
        field: max(0, min(int(evs.get(field, 0) or 0), 252))
        for field in EV_FIELDS
    }
    total = sum(cleaned.values())
    if total <= 510:
        return cleaned

    scale = max_total / max(total, 1)
    scaled = {
        field: min(252, int((value * scale) // 4) * 4)
        for field, value in cleaned.items()
    }

    remaining = max_total - sum(scaled.values())
    priority = sorted(EV_FIELDS, key=lambda field: cleaned[field], reverse=True)
    while remaining >= 4:
        changed = False
        for field in priority:
            if remaining < 4:
                break
            if scaled[field] + 4 <= min(cleaned[field], 252):
                scaled[field] += 4
                remaining -= 4
                changed = True
        if not changed:
            break
    return scaled


def _ev_line(evs: dict[str, int]) -> str:
    parts = []
    for field in EV_FIELDS:
        value = int(evs.get(field, 0))
        if value:
            parts.append(f"{value} {EV_LABELS[field]}")
    return " / ".join(parts)


def _spread_role_score(mon: dict, spread: dict, format_: str) -> float:
    role = _stat_role(mon)
    evs = spread["evs"]
    nature = spread["nature"]
    moves = {normalize_name(move) for move in mon.get("optimized_moves") or mon.get("recommended_moves", [])}

    score = 0.0
    hp_def_bulk = evs["hp"] + evs["defense"] + evs["special-defense"]
    physical_invest = evs["attack"]
    special_invest = evs["special-attack"]
    speed_invest = evs["speed"]

    if role in {"physical", "fast_offense"}:
        score += physical_invest / 252 * 2.0
        score += speed_invest / 252 * 1.4
        if nature in PHYSICAL_NATURES:
            score += 1.0
    if role == "special":
        score += special_invest / 252 * 2.0
        score += speed_invest / 252 * 1.4
        if nature in SPECIAL_NATURES:
            score += 1.0
    if role == "support":
        score += hp_def_bulk / 756 * 2.4
        if nature in BULKY_NATURES:
            score += 1.0

    if "trick-room" in moves or (format_.startswith("vgc") and mon.get("stats", {}).get("speed", 999) <= 60):
        score += (252 - speed_invest) / 252 * 1.4
        if nature in TRICK_ROOM_NATURES:
            score += 1.0
    elif format_.startswith("vgc"):
        score += min(speed_invest, 252) / 252 * 0.6

    if moves & PROTECTION_MOVES:
        score += hp_def_bulk / 756 * 0.4

    return score


def optimize_spread(mon: dict, format_: str = "ou") -> dict:
    options = _weighted_options(mon, "spread_options", "recommended_spread")
    parsed_options = []
    for spread_name, weight in options:
        parsed = _parse_spread(spread_name)
        if parsed:
            parsed_options.append((parsed, weight))

    if not parsed_options:
        nature = normalize_name(mon.get("recommended_nature", "")) or _default_nature(mon)
        evs = _legalize_evs(_default_evs(mon, format_))
        return {
            "nature": nature,
            "evs": evs,
            "ev_line": _ev_line(evs),
            "raw": "",
            "weight": 0.0,
        }

    max_weight = max(weight for _, weight in parsed_options) or 1.0
    best_spread, best_weight = max(
        parsed_options,
        key=lambda item: (_usage_score(item[1], max_weight) * 4.0 + _spread_role_score(mon, item[0], format_), item[1]),
    )
    return {
        **best_spread,
        "ev_line": _ev_line(best_spread["evs"]),
        "weight": best_weight,
    }


def _default_nature(mon: dict) -> str:
    role = _stat_role(mon)
    speed = mon.get("stats", {}).get("speed", 0)
    moves = {normalize_name(move) for move in mon.get("optimized_moves") or mon.get("recommended_moves", [])}
    if "trick-room" in moves:
        if role in {"physical", "fast_offense"}:
            return "brave"
        if role == "special":
            return "quiet"
        return "sassy"
    if role in {"physical", "fast_offense"}:
        return "jolly" if speed >= 80 else "adamant"
    if role == "special":
        return "timid" if speed >= 80 else "modest"
    return "careful"


def _default_evs(mon: dict, format_: str) -> dict[str, int]:
    role = _stat_role(mon)
    moves = {normalize_name(move) for move in mon.get("optimized_moves") or mon.get("recommended_moves", [])}
    wants_min_speed = "trick-room" in moves or (format_.startswith("vgc") and mon.get("stats", {}).get("speed", 999) <= 60)
    evs = {field: 0 for field in EV_FIELDS}
    if role == "physical":
        evs["attack"] = 252
        evs["speed"] = 0 if wants_min_speed else 252
        evs["hp"] = 4
    elif role in {"special", "fast_offense"}:
        attack_field = "special-attack" if mon.get("stats", {}).get("special-attack", 0) >= mon.get("stats", {}).get("attack", 0) else "attack"
        evs[attack_field] = 252
        evs["speed"] = 0 if wants_min_speed else 252
        evs["hp"] = 4
    else:
        evs["hp"] = 252
        evs["defense"] = 128
        evs["special-defense"] = 128
    return evs


def optimize_pokemon_set(mon: dict, format_: str = "ou") -> dict:
    """Return a copy with optimized moves/item fields populated."""
    optimized = dict(mon)
    moves, move_types = optimize_moves(optimized, format_=format_)
    optimized["optimized_moves"] = moves
    optimized["optimized_move_types"] = move_types
    optimized["recommended_moves"] = moves or optimized.get("recommended_moves", [])
    optimized["recommended_item"] = optimize_item(optimized, format_=format_)
    spread = optimize_spread(optimized, format_=format_)
    optimized["optimized_spread"] = spread
    optimized["optimized_evs"] = spread["evs"]
    optimized["optimized_evs_text"] = spread["ev_line"]
    optimized["optimized_nature"] = spread["nature"]
    optimized["recommended_nature"] = spread["nature"]
    optimized["set_score"] = score_optimized_set(optimized, format_=format_)
    return optimized


def optimize_team_sets(team: list[dict], format_: str = "ou") -> list[dict]:
    return [optimize_pokemon_set(mon, format_=format_) for mon in team]


def score_optimized_set(mon: dict, format_: str = "ou") -> float:
    """Small normalized quality signal for selected moves and item."""
    moves = {normalize_name(m) for m in mon.get("optimized_moves", [])}
    item = normalize_name(mon.get("recommended_item", ""))
    move_types = set(mon.get("optimized_move_types", []))
    role = _stat_role(mon)

    score = 0.0
    score += min(len(moves), 4) / 4 * 0.04
    score += min(len(move_types), 3) * 0.015
    if move_types & set(mon.get("types", [])):
        score += 0.02

    if format_.startswith("vgc"):
        if moves & PROTECTION_MOVES:
            score += 0.04
        if moves & SPEED_CONTROL_MOVES:
            score += 0.03
    else:
        if moves & (HAZARD_MOVES | REMOVAL_MOVES):
            score += 0.02

    if item and item not in {"nothing", "unknown"}:
        score += 0.03
    if role in {"physical", "fast_offense"} and item in PHYSICAL_ITEMS | FAST_ITEMS:
        score += 0.02
    if role == "special" and item in SPECIAL_ITEMS | FAST_ITEMS:
        score += 0.02
    if role == "support" and item in BULKY_ITEMS | SUPPORT_ITEMS:
        score += 0.02

    return round(score, 3)
