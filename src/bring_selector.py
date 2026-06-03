"""
bring_selector.py

Velger hvilke 4 av 6 Pokémon som bør tas med i en VGC-kamp.

Logikk:
- Evaluerer alle 15 kombinasjoner av 4 fra ditt lag på 6.
- Evaluerer mot alle mulige antatte motstander-kombinasjoner på 4.
- Scorer hvor godt din bring-4 dekker motstanderens bring-4.
- Returnerer beste kombinasjon + forklaring.

Forventet input:
- team: liste med 6 Pokémon-profiler.
- opponent_team: liste med 1-6 Pokémon-profiler.
- type_chart: dict fra get_type_chart() i data-filen din.

Profilene kan være fra get_full_profile/get_pokemon:
{
    "name": "incineroar",
    "types": ["fire", "dark"],
    "stats": {"hp": 95, "attack": 115, ...},
    "moves": [...],
    "usage_percent": 12.3,
    ...
}
"""

from itertools import combinations
from typing import Any

try:
    from fetcher import get_move_profile
except Exception:
    get_move_profile = None


SPREAD_TARGETS = {"all-opponents", "all-other-pokemon", "entire-field"}
SPREAD_MOVES = {
    "earthquake", "surf", "discharge", "blizzard", "rock-slide", "heat-wave",
    "dazzling-gleam", "hyper-voice", "icy-wind", "muddy-water", "eruption",
    "water-spout", "make-it-rain", "bleakwind-storm", "wildbolt-storm",
    "sandsear-storm", "snarl", "electroweb",
}
PROTECTION_MOVES = {"protect", "detect", "wide-guard", "quick-guard", "spiky-shield", "king's-shield"}
SPEED_CONTROL_MOVES = {"tailwind", "trick-room", "icy-wind", "electroweb", "thunder-wave"}
REDIRECTION_MOVES = {"follow-me", "rage-powder"}
TEMPO_MOVES = {"fake-out", "feint", "taunt", "encore", "parting-shot", "will-o-wisp", "spore", "snarl"}
SETUP_MOVES = {"swords-dance", "nasty-plot", "calm-mind", "dragon-dance", "bulk-up", "iron-defense"}

CHOICE_ITEMS = {"choiceband", "choicespecs", "choicescarf"}
POWER_ITEMS = {"lifeorb", "expertbelt", "boosterenergy", "clearamulet", "blackglasses", "mysticwater"}
BULK_ITEMS = {"leftovers", "sitrusberry", "assaultvest", "rockyhelmet", "aguavberry", "figyberry"}
SAFETY_ITEMS = {"focussash", "covertcloak", "safetygoggles", "mentalherb", "whiteherb"}
SPEED_ITEMS = {"choicescarf", "boosterenergy"}

INTIMIDATE_USERS = {"incineroar", "landorus-therian", "arcanine", "arcanine-hisui", "gyarados", "salamence"}
PRIORITY_MOVES = {"fake-out", "sucker-punch", "extreme-speed", "bullet-punch", "mach-punch", "aqua-jet", "grassy-glide"}

COMMON_MOVE_PROFILES = {
    "protect": {"type": "normal", "category": "status", "power": 0, "accuracy": 100, "priority": 4, "target": "user"},
    "detect": {"type": "fighting", "category": "status", "power": 0, "accuracy": 100, "priority": 4, "target": "user"},
    "fake-out": {"type": "normal", "category": "physical", "power": 40, "accuracy": 100, "priority": 3, "target": "selected-pokemon"},
    "tailwind": {"type": "flying", "category": "status", "power": 0, "accuracy": 100, "priority": 0, "target": "users-field"},
    "trick-room": {"type": "psychic", "category": "status", "power": 0, "accuracy": 100, "priority": -7, "target": "entire-field"},
    "follow-me": {"type": "normal", "category": "status", "power": 0, "accuracy": 100, "priority": 2, "target": "user"},
    "rage-powder": {"type": "bug", "category": "status", "power": 0, "accuracy": 100, "priority": 2, "target": "user"},
    "spore": {"type": "grass", "category": "status", "power": 0, "accuracy": 100, "priority": 0, "target": "selected-pokemon"},
    "taunt": {"type": "dark", "category": "status", "power": 0, "accuracy": 100, "priority": 0, "target": "selected-pokemon"},
    "parting-shot": {"type": "dark", "category": "status", "power": 0, "accuracy": 100, "priority": 0, "target": "selected-pokemon"},
    "will-o-wisp": {"type": "fire", "category": "status", "power": 0, "accuracy": 85, "priority": 0, "target": "selected-pokemon"},
    "icy-wind": {"type": "ice", "category": "special", "power": 55, "accuracy": 95, "priority": 0, "target": "all-opponents"},
    "snarl": {"type": "dark", "category": "special", "power": 55, "accuracy": 95, "priority": 0, "target": "all-opponents"},
    "electroweb": {"type": "electric", "category": "special", "power": 55, "accuracy": 95, "priority": 0, "target": "all-opponents"},
    "earthquake": {"type": "ground", "category": "physical", "power": 100, "accuracy": 100, "priority": 0, "target": "all-other-pokemon"},
    "rock-slide": {"type": "rock", "category": "physical", "power": 75, "accuracy": 90, "priority": 0, "target": "all-opponents"},
    "heat-wave": {"type": "fire", "category": "special", "power": 95, "accuracy": 90, "priority": 0, "target": "all-opponents"},
    "dazzling-gleam": {"type": "fairy", "category": "special", "power": 80, "accuracy": 100, "priority": 0, "target": "all-opponents"},
    "hyper-voice": {"type": "normal", "category": "special", "power": 90, "accuracy": 100, "priority": 0, "target": "all-opponents"},
    "moonblast": {"type": "fairy", "category": "special", "power": 95, "accuracy": 100, "priority": 0, "target": "selected-pokemon"},
    "shadow-ball": {"type": "ghost", "category": "special", "power": 80, "accuracy": 100, "priority": 0, "target": "selected-pokemon"},
    "flare-blitz": {"type": "fire", "category": "physical", "power": 120, "accuracy": 100, "priority": 0, "target": "selected-pokemon"},
    "close-combat": {"type": "fighting", "category": "physical", "power": 120, "accuracy": 100, "priority": 0, "target": "selected-pokemon"},
    "headlong-rush": {"type": "ground", "category": "physical", "power": 120, "accuracy": 100, "priority": 0, "target": "selected-pokemon"},
    "rapid-spin": {"type": "normal", "category": "physical", "power": 50, "accuracy": 100, "priority": 0, "target": "selected-pokemon"},
    "stealth-rock": {"type": "rock", "category": "status", "power": 0, "accuracy": 100, "priority": 0, "target": "opponents-field"},
    "knock-off": {"type": "dark", "category": "physical", "power": 65, "accuracy": 100, "priority": 0, "target": "selected-pokemon"},
}
_MOVE_PROFILE_CACHE: dict[str, dict[str, Any]] = {}


def choose_best_bring4(
    team: list[dict[str, Any]],
    opponent_team: list[dict[str, Any]],
    type_chart: dict[str, dict[str, list[str]]],
) -> dict[str, Any]:
    """
    Velger beste 4 av 6 til VGC.

    Returnerer:
    {
        "selected": [pokemon, pokemon, pokemon, pokemon],
        "score": float,
        "wins": int,
        "total_matchups": int,
        "all_options": [...]
    }
    """
    if len(team) < 4:
        raise ValueError("Teamet må ha minst 4 Pokémon.")
    if len(opponent_team) < 1:
        raise ValueError("Motstanderlaget må ha minst 1 Pokémon.")

    own_options = list(combinations(team, 4))

    if len(opponent_team) >= 4:
        opponent_options = list(combinations(opponent_team, 4))
    else:
        # Hvis du bare kjenner 1-3 motstandere, bruk dem som antatt kjerne.
        opponent_options = [tuple(opponent_team)]

    scored_options = []

    for own_four in own_options:
        matchup_scores = []

        for opp_four in opponent_options:
            score = score_bring4_vs_bring4(
                own_four=list(own_four),
                opp_four=list(opp_four),
                type_chart=type_chart,
            )
            matchup_scores.append(score)

        avg_score = sum(matchup_scores) / len(matchup_scores)
        wins = sum(1 for s in matchup_scores if s > 0)

        scored_options.append({
            "selected": list(own_four),
            "score": round(avg_score, 2),
            "wins": wins,
            "total_matchups": len(matchup_scores),
            "win_rate": round(wins / len(matchup_scores), 3),
            "worst_matchup_score": round(min(matchup_scores), 2),
            "best_matchup_score": round(max(matchup_scores), 2),
        })

    # Prioritet:
    # 1. Slår flest mulige motstander-kombinasjoner
    # 2. Høyest gjennomsnittsscore
    # 3. Best dårligste matchup
    scored_options.sort(
        key=lambda x: (x["wins"], x["score"], x["worst_matchup_score"]),
        reverse=True,
    )

    best = scored_options[0]
    best["all_options"] = scored_options
    return best


def score_bring4_vs_bring4(
    own_four: list[dict[str, Any]],
    opp_four: list[dict[str, Any]],
    type_chart: dict[str, dict[str, list[str]]],
) -> float:
    """
    Positiv score betyr fordel til eget bring-4.
    Negativ score betyr ulempe.
    """
    score = 0.0

    # Direkte kamp-matchups. Bruker faktiske moves når de finnes.
    for own in own_four:
        for opp in opp_four:
            score += score_pokemon_vs_pokemon(own, opp, type_chart)

    # Doubles-kontekst: lead/par-synergi og teamplan.
    score += pair_synergy_score(own_four, type_chart)
    score -= pair_synergy_score(opp_four, type_chart) * 0.65

    # Bonus for balansert VGC-bring
    score += role_balance_score(own_four)

    # Straff for store felles svakheter
    score -= shared_weakness_penalty(own_four, type_chart)

    # Liten bonus for høy samlet BST
    score += stat_score(own_four)

    # Liten bonus for Smogon usage hvis finnes
    score += usage_score(own_four)

    return score


def _legacy_score_pokemon_vs_pokemon(
    own: dict[str, Any],
    opp: dict[str, Any],
    type_chart: dict[str, dict[str, list[str]]],
) -> float:
    """
    Scorer én Pokémon mot én annen basert på:
    - offensiv typefordel
    - defensiv typefordel
    - base stats
    """
    own_types = own.get("types", [])
    own_attack_types = own.get("optimized_move_types") or own.get("recommended_move_types") or own_types
    opp_types = opp.get("types", [])
    opp_attack_types = opp.get("optimized_move_types") or opp.get("recommended_move_types") or opp_types

    score = 0.0

    # Offensiv dekning: kan vår Pokémon treffe motstanderen super effektivt?
    best_offensive_multiplier = 1.0
    for own_type in own_attack_types:
        multiplier = offensive_multiplier(own_type, opp_types, type_chart)
        best_offensive_multiplier = max(best_offensive_multiplier, multiplier)

    if best_offensive_multiplier >= 4:
        score += 4.0
    elif best_offensive_multiplier >= 2:
        score += 2.0
    elif best_offensive_multiplier == 0:
        score -= 2.0
    elif best_offensive_multiplier <= 0.5:
        score -= 1.0

    # Defensiv risiko: hvor hardt kan motstanderen treffe vår Pokémon med STAB?
    worst_defensive_multiplier = 1.0
    for opp_type in opp_attack_types:
        multiplier = offensive_multiplier(opp_type, own_types, type_chart)
        worst_defensive_multiplier = max(worst_defensive_multiplier, multiplier)

    if worst_defensive_multiplier >= 4:
        score -= 4.0
    elif worst_defensive_multiplier >= 2:
        score -= 2.0
    elif worst_defensive_multiplier == 0:
        score += 2.0
    elif worst_defensive_multiplier <= 0.5:
        score += 1.0

    # Stats teller litt, men skal ikke dominere type-matchup.
    own_bst = own.get("base_stat_total", sum(own.get("stats", {}).values()))
    opp_bst = opp.get("base_stat_total", sum(opp.get("stats", {}).values()))
    score += max(min((own_bst - opp_bst) / 100.0, 1.5), -1.5)

    return score


def _norm(value: str) -> str:
    return str(value or "").lower().strip().replace(" ", "-")


def _moves(mon: dict[str, Any]) -> list[str]:
    moves = mon.get("optimized_moves") or mon.get("recommended_moves") or []
    return [_norm(move) for move in moves]


def _item(mon: dict[str, Any]) -> str:
    return _norm(mon.get("recommended_item", ""))


def _ability(mon: dict[str, Any]) -> str:
    return _norm(mon.get("recommended_ability", ""))


def _move_profile(move: str) -> dict[str, Any]:
    if move in _MOVE_PROFILE_CACHE:
        return _MOVE_PROFILE_CACHE[move]
    if move in COMMON_MOVE_PROFILES:
        profile = {"name": move, **COMMON_MOVE_PROFILES[move]}
        _MOVE_PROFILE_CACHE[move] = profile
        return profile
    if get_move_profile is None:
        return {"name": move, "type": None, "category": "physical", "power": 80, "accuracy": 100, "priority": 0, "target": ""}
    try:
        profile = get_move_profile(move)
        _MOVE_PROFILE_CACHE[move] = profile
        return profile
    except Exception:
        return {"name": move, "type": None, "category": "physical", "power": 80, "accuracy": 100, "priority": 0, "target": ""}


def _fallback_attack_types(mon: dict[str, Any]) -> list[str]:
    return mon.get("optimized_move_types") or mon.get("recommended_move_types") or mon.get("types", [])


def _stat(mon: dict[str, Any], name: str, default: int = 70) -> int:
    return int(mon.get("stats", {}).get(name, default))


def _offense_stat(mon: dict[str, Any], category: str) -> int:
    if category == "special":
        return _stat(mon, "special-attack")
    return _stat(mon, "attack")


def _defense_stat(mon: dict[str, Any], category: str) -> int:
    if category == "special":
        return _stat(mon, "special-defense")
    return _stat(mon, "defense")


def _bulk(mon: dict[str, Any]) -> float:
    base = (_stat(mon, "hp") * 0.45) + (_stat(mon, "defense") * 0.28) + (_stat(mon, "special-defense") * 0.28)
    return base * _item_bulk_modifier(mon)


def _item_power_modifier(mon: dict[str, Any], category: str) -> float:
    item = _item(mon)
    if item == "lifeorb":
        return 1.3
    if item == "expertbelt":
        return 1.15
    if item == "choiceband" and category == "physical":
        return 1.5
    if item == "choicespecs" and category == "special":
        return 1.5
    if item in POWER_ITEMS:
        return 1.08
    return 1.0


def _item_bulk_modifier(mon: dict[str, Any]) -> float:
    item = _item(mon)
    if item == "assaultvest":
        return 1.16
    if item in BULK_ITEMS:
        return 1.08
    if item == "focussash":
        return 1.05
    return 1.0


def _move_damage_score(attacker: dict[str, Any], defender: dict[str, Any], move: str, type_chart: dict) -> float:
    profile = _move_profile(move)
    category = profile.get("category") or "physical"
    move_type = profile.get("type")
    if category == "status" or not move_type:
        return 0.0

    power = profile.get("power") or 60
    accuracy = max(min(profile.get("accuracy") or 100, 100), 30) / 100
    multiplier = offensive_multiplier(move_type, defender.get("types", []), type_chart)
    if multiplier == 0:
        return -0.6

    stab = 1.5 if move_type in attacker.get("types", []) else 1.0
    spread = 0.75 if move in SPREAD_MOVES or profile.get("target") in SPREAD_TARGETS else 1.0
    stat_ratio = _offense_stat(attacker, category) / max(_defense_stat(defender, category), 1)
    item_mod = _item_power_modifier(attacker, category)

    raw = (power / 80) * multiplier * stab * accuracy * spread * stat_ratio * item_mod
    return max(min(raw, 7.0), -1.0)


def offensive_pressure(attacker: dict[str, Any], defender: dict[str, Any], type_chart: dict) -> float:
    moves = _moves(attacker)
    if moves:
        attack_scores = [_move_damage_score(attacker, defender, move, type_chart) for move in moves]
        best_attack = max(attack_scores) if attack_scores else 0.0
        if best_attack <= 0:
            attack_types = _fallback_attack_types(attacker) or attacker.get("types", []) or ["normal"]
            best_attack = max(offensive_multiplier(move_type, defender.get("types", []), type_chart) for move_type in attack_types)
            best_attack *= _offense_stat(attacker, "physical") / max(_bulk(defender), 1)
    else:
        attack_types = _fallback_attack_types(attacker) or attacker.get("types", []) or ["normal"]
        best_attack = max(offensive_multiplier(move_type, defender.get("types", []), type_chart) for move_type in attack_types)
        best_attack *= _offense_stat(attacker, "physical") / max(_bulk(defender), 1)

    bulk_pressure = _bulk(attacker) / max(_bulk(defender), 1) * 0.45
    priority_bonus = 0.35 if set(moves) & PRIORITY_MOVES else 0.0
    spread_bonus = 0.45 if set(moves) & SPREAD_MOVES else 0.0
    setup_bonus = 0.3 if set(moves) & SETUP_MOVES and _bulk(attacker) >= 95 else 0.0

    return best_attack + bulk_pressure + priority_bonus + spread_bonus + setup_bonus


def effective_speed(mon: dict[str, Any]) -> float:
    speed = _stat(mon, "speed", 50)
    item = _item(mon)
    moves = set(_moves(mon))
    if item == "choicescarf":
        speed *= 1.5
    if "tailwind" in moves:
        speed *= 1.18
    if "trick-room" in moves and speed <= 70:
        speed += 45
    return speed


def speed_pressure(own: dict[str, Any], opp: dict[str, Any]) -> float:
    own_speed = effective_speed(own)
    opp_speed = effective_speed(opp)
    if own_speed == opp_speed:
        return 0.0
    edge = (own_speed - opp_speed) / max(own_speed, opp_speed, 1)
    return max(min(edge * 1.2, 0.9), -0.9)


def utility_score(mon: dict[str, Any], opp: dict[str, Any]) -> float:
    moves = set(_moves(mon))
    score = 0.0
    if moves & PROTECTION_MOVES:
        score += 0.35
    if moves & SPEED_CONTROL_MOVES:
        score += 0.45
    if moves & REDIRECTION_MOVES:
        score += 0.35 + (_bulk(mon) / 250)
    if "fake-out" in moves and _item(opp) != "covertcloak":
        score += 0.35
    if moves & {"will-o-wisp", "intimidate"} and _stat(opp, "attack") > _stat(opp, "special-attack"):
        score += 0.25
    if "spore" in moves and _item(opp) != "safetygoggles" and "grass" not in opp.get("types", []):
        score += 0.35
    if moves & {"taunt", "encore"} and set(_moves(opp)) & (SETUP_MOVES | SPEED_CONTROL_MOVES | REDIRECTION_MOVES):
        score += 0.25
    if moves & {"parting-shot", "snarl", "icy-wind", "electroweb"}:
        score += 0.2
    return score


def item_score(mon: dict[str, Any]) -> float:
    item = _item(mon)
    if item in CHOICE_ITEMS:
        return 0.35
    if item in POWER_ITEMS:
        return 0.25
    if item in BULK_ITEMS:
        return 0.22
    if item in SAFETY_ITEMS:
        return 0.2
    if item in SPEED_ITEMS:
        return 0.2
    return 0.0


def ability_score(mon: dict[str, Any], opp: dict[str, Any]) -> float:
    ability = _ability(mon)
    name = _norm(mon.get("name", ""))
    score = 0.0
    if ability == "intimidate" or name in INTIMIDATE_USERS:
        if _stat(opp, "attack") >= _stat(opp, "special-attack"):
            score += 0.35
    if ability in {"prankster", "triage"} and set(_moves(mon)) & (SPEED_CONTROL_MOVES | TEMPO_MOVES):
        score += 0.25
    if ability in {"drizzle", "drought", "sand-stream", "snow-warning", "orichalcum-pulse", "hadron-engine"}:
        score += 0.2
    if ability in {"unseen-fist", "good-as-gold", "purifying-salt", "friend-guard"}:
        score += 0.22
    return score


def pair_synergy_score(team_four: list[dict[str, Any]], type_chart: dict[str, dict[str, list[str]]]) -> float:
    score = 0.0
    for mon_a, mon_b in combinations(team_four, 2):
        moves_a = set(_moves(mon_a))
        moves_b = set(_moves(mon_b))

        if moves_a & REDIRECTION_MOVES and offensive_pressure(mon_b, mon_a, type_chart) > 1.2:
            score += 0.35
        if moves_b & REDIRECTION_MOVES and offensive_pressure(mon_a, mon_b, type_chart) > 1.2:
            score += 0.35
        if moves_a & SPEED_CONTROL_MOVES and _stat(mon_b, "attack") + _stat(mon_b, "special-attack") >= 190:
            score += 0.3
        if moves_b & SPEED_CONTROL_MOVES and _stat(mon_a, "attack") + _stat(mon_a, "special-attack") >= 190:
            score += 0.3
        if "earthquake" in moves_a and ("flying" in mon_b.get("types", []) or _ability(mon_b) == "levitate"):
            score += 0.2
        if "earthquake" in moves_b and ("flying" in mon_a.get("types", []) or _ability(mon_a) == "levitate"):
            score += 0.2
        if "discharge" in moves_a and "ground" in mon_b.get("types", []):
            score += 0.2
        if "discharge" in moves_b and "ground" in mon_a.get("types", []):
            score += 0.2

    return score


def score_pokemon_vs_pokemon(
    own: dict[str, Any],
    opp: dict[str, Any],
    type_chart: dict[str, dict[str, list[str]]],
) -> float:
    """Scorer en 1v1-del av doubles-matchupen med moves, stats, item og utility."""
    own_pressure = offensive_pressure(own, opp, type_chart)
    opp_pressure = offensive_pressure(opp, own, type_chart)
    speed = speed_pressure(own, opp)
    utility = utility_score(own, opp) - utility_score(opp, own) * 0.8
    item_edge = item_score(own) - item_score(opp) * 0.6
    ability_edge = ability_score(own, opp) - ability_score(opp, own) * 0.7

    return own_pressure - (opp_pressure * 0.82) + speed + utility + item_edge + ability_edge


def offensive_multiplier(
    attack_type: str,
    defender_types: list[str],
    type_chart: dict[str, dict[str, list[str]]],
) -> float:
    """
    Returnerer typemultiplier for én angrepstype mot én/flere forsvarstyper.
    Eksempel: ice mot dragon/flying = 4.0
    """
    if attack_type not in type_chart:
        return 1.0

    multiplier = 1.0
    relations = type_chart[attack_type]

    for defender_type in defender_types:
        if defender_type in relations.get("double_damage_to", []):
            multiplier *= 2.0
        elif defender_type in relations.get("half_damage_to", []):
            multiplier *= 0.5
        elif defender_type in relations.get("no_damage_to", []):
            multiplier *= 0.0

    return multiplier


def shared_weakness_penalty(
    own_four: list[dict[str, Any]],
    type_chart: dict[str, dict[str, list[str]]],
) -> float:
    """
    Straffer bring-4 som deler for mange svakheter.
    I VGC er det farlig å ta med 3-4 Pokémon som taper til samme type.
    """
    weakness_count: dict[str, int] = {}

    for mon in own_four:
        mon_types = mon.get("types", [])

        for attack_type in type_chart.keys():
            multiplier = offensive_multiplier(attack_type, mon_types, type_chart)
            if multiplier >= 2:
                weakness_count[attack_type] = weakness_count.get(attack_type, 0) + 1

    penalty = 0.0
    for count in weakness_count.values():
        if count >= 3:
            penalty += 2.0
        elif count == 2:
            penalty += 0.5

    return penalty


def role_balance_score(own_four: list[dict[str, Any]]) -> float:
    """
    Enkel VGC-rollelogikk.
    Gir bonus for fart, bulk og offensive threats.
    Dette bruker kun stats, så det fungerer uten movesets.
    """
    fast_count = 0
    bulky_count = 0
    physical_attackers = 0
    special_attackers = 0
    protect_users = 0
    speed_control_users = 0

    for mon in own_four:
        stats = mon.get("stats", {})
        moves = {
            str(move).lower().replace(" ", "-")
            for move in (mon.get("optimized_moves") or mon.get("recommended_moves") or [])
        }

        hp = stats.get("hp", 0)
        defense = stats.get("defense", 0)
        sp_def = stats.get("special-defense", 0)
        attack = stats.get("attack", 0)
        sp_attack = stats.get("special-attack", 0)
        speed = stats.get("speed", 0)

        if speed >= 100:
            fast_count += 1
        if hp + defense + sp_def >= 280:
            bulky_count += 1
        if attack >= 100:
            physical_attackers += 1
        if sp_attack >= 100:
            special_attackers += 1
        if moves & {"protect", "detect", "wide-guard", "quick-guard"}:
            protect_users += 1
        if moves & {"tailwind", "trick-room", "icy-wind", "electroweb", "thunder-wave"}:
            speed_control_users += 1

    score = 0.0

    if fast_count >= 1:
        score += 1.0
    if bulky_count >= 1:
        score += 1.0
    if physical_attackers >= 1:
        score += 0.75
    if special_attackers >= 1:
        score += 0.75
    if physical_attackers >= 1 and special_attackers >= 1:
        score += 1.0
    if protect_users >= 2:
        score += 1.0
    elif protect_users == 0:
        score -= 1.0
    if speed_control_users >= 1:
        score += 1.0

    # Litt straff hvis alle fire er veldig like offensivt
    if physical_attackers >= 3 and special_attackers == 0:
        score -= 1.0
    if special_attackers >= 3 and physical_attackers == 0:
        score -= 1.0

    return score


def stat_score(own_four: list[dict[str, Any]]) -> float:
    """
    Liten bonus for høy samlet base stat total.
    """
    total = 0
    for mon in own_four:
        total += mon.get("base_stat_total", sum(mon.get("stats", {}).values()))

    return total / 1000.0


def usage_score(own_four: list[dict[str, Any]]) -> float:
    """
    Liten bonus for Pokémon som faktisk brukes mye.
    """
    total_usage = sum(mon.get("usage_percent", 0.0) for mon in own_four)
    return total_usage / 50.0


def format_bring_result(result: dict[str, Any]) -> str:
    """
    Lager pen tekst til terminalen.
    """
    selected = result["selected"]

    lines = []
    lines.append("=======================================================")
    lines.append("  VGC BRING-4 ANBEFALING")
    lines.append("=======================================================")
    lines.append("")
    lines.append("TA MED:")
    for mon in selected:
        types = " / ".join(t.upper() for t in mon.get("types", []))
        lines.append(f"  {mon.get('name', 'unknown'):20} [{types}]")

    lines.append("")
    lines.append(f"SCORE: {result['score']}")
    lines.append(f"VINNER MOT: {result['wins']} / {result['total_matchups']} mulige motstander-bring4")
    lines.append(f"WINRATE: {round(result['win_rate'] * 100, 1)}%")
    lines.append(f"VERSTE MATCHUP-SCORE: {result['worst_matchup_score']}")
    lines.append(f"BESTE MATCHUP-SCORE: {result['best_matchup_score']}")
    lines.append("=======================================================")

    return "\n".join(lines)


def print_top_bring_options(result: dict[str, Any], top_n: int = 5) -> None:
    """
    Printer de beste bring-4 alternativene.
    """
    print("")
    print("TOPP BRING-4 ALTERNATIVER:")
    for i, option in enumerate(result["all_options"][:top_n], start=1):
        names = ", ".join(mon.get("name", "unknown") for mon in option["selected"])
        print(
            f"{i}. {names} | "
            f"score={option['score']} | "
            f"wins={option['wins']}/{option['total_matchups']} | "
            f"worst={option['worst_matchup_score']}"
        )
