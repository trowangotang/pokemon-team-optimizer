"""
vgc_simulator.py — Forenklet VGC (doubles) kampmotor.

Håndterer:
- 2v2 kamp-dynamikk
- Spread moves
- Speed-kontroll (Tailwind, Trick Room)
- Redirection (Follow Me, Rage Powder)
- Synergi-bonuser mellom partnere
- Restricted Legendary-deteksjon
"""

from itertools import combinations


# ---------------------------------------------------------------------------
# Konstanter og lister
# ---------------------------------------------------------------------------

# Moves som treffer begge motstandere — gir ekstra verdi i doubles
SPREAD_MOVES = {
    "earthquake", "surf", "discharge", "blizzard", "rock-slide",
    "heat-wave", "dazzling-gleam", "hyper-voice", "petal-blizzard",
    "bulldoze", "explosion", "self-destruct", "icy-wind", "muddy-water",
}

# Tailwind-settere — dobler speed i 4 runder
TAILWIND_MOVES = {"tailwind"}

# Trick Room-settere — reverserer speed tier i 5 runder
TRICK_ROOM_MOVES = {"trick-room"}

# Redirection — omdirigerer single-target moves til seg selv
REDIRECTION_MOVES = {"follow-me", "rage-powder"}

# Protect er nesten obligatorisk i VGC
PROTECT_MOVES = {"protect", "detect", "wide-guard", "quick-guard", "crafty-shield"}

# Weather-settere
WEATHER_MOVES = {"sunny-day", "rain-dance", "sandstorm", "snowscape", "hail"}
WEATHER_ABILITIES = {
    "drought", "drizzle", "sand-stream", "snow-warning",
    "orichalcum-pulse", "hadron-engine",
}

# Restricted Legendaries (VGC 2024 Reg F — juster etter sesong)
RESTRICTED_LEGENDARIES = {
    "calyrex-shadow", "calyrex-ice", "zacian", "zamazenta", "eternatus",
    "kyogre", "groudon", "rayquaza", "dialga", "palkia", "giratina",
    "reshiram", "zekrom", "kyurem", "xerneas", "yveltal", "zygarde",
    "cosmog", "cosmoem", "solgaleo", "lunala", "necrozma",
    "zacian-crowned", "zamazenta-crowned", "flutter-mane", "iron-hands",
}

# BST-terskel for å flagge potensielle Restricteds
RESTRICTED_BST_THRESHOLD = 670


# ---------------------------------------------------------------------------
# Rolle-deteksjon
# ---------------------------------------------------------------------------

def detect_vgc_roles(mon: dict) -> list[str]:
    """
    Detekterer VGC-roller basert på moves, ability og stats.
    En Pokémon kan ha flere roller.
    """
    roles = []
    moves = set(mon.get("optimized_moves") or mon.get("recommended_moves", []) + mon.get("moves", [])[:20])
    ability = mon.get("recommended_ability", "").lower()
    stats = mon.get("stats", {})
    name = mon.get("name", "").lower()

    if moves & TAILWIND_MOVES:
        roles.append("tailwind_setter")
    if moves & TRICK_ROOM_MOVES:
        roles.append("tr_setter")
    if moves & REDIRECTION_MOVES:
        roles.append("redirection")
    if moves & PROTECT_MOVES:
        roles.append("protect_user")
    if moves & WEATHER_MOVES or ability in WEATHER_ABILITIES:
        roles.append("weather_setter")
    if moves & SPREAD_MOVES:
        roles.append("spread_attacker")

    # Speed-kategorier
    speed = stats.get("speed", 0)
    if speed >= 110:
        roles.append("fast_lead")
    elif speed <= 60:
        roles.append("tr_abuser")  # profitterer av Trick Room

    # Restricted
    bst = mon.get("base_stat_total", 0)
    if name in RESTRICTED_LEGENDARIES or bst >= RESTRICTED_BST_THRESHOLD:
        roles.append("restricted")

    if not roles:
        roles.append("generalist")

    return roles


def has_protect(mon: dict) -> bool:
    moves = set(mon.get("optimized_moves") or mon.get("recommended_moves", []) + mon.get("moves", [])[:20])
    return bool(moves & PROTECT_MOVES)


# ---------------------------------------------------------------------------
# Synergi mellom to partnere
# ---------------------------------------------------------------------------

def partner_synergy(mon_a: dict, mon_b: dict, chart: dict) -> float:
    """
    Scorer synergi mellom to Pokémon på samme side av banen.
    Høyere = bedre partnere.

    Vurderer:
    - Defensiv synergi (dekker hverandres svakheter)
    - Rolle-synergi (f.eks. redirection + sweeper)
    - Spread move-sikkerhet (ikke skade partner)
    - Speed-kontroll-kombinasjoner
    """
    score = 0.0

    roles_a = set(detect_vgc_roles(mon_a))
    roles_b = set(detect_vgc_roles(mon_b))

    # Rolle-synergi
    if "redirection" in roles_a and ("fast_lead" in roles_b or "restricted" in roles_b):
        score += 0.3   # klassisk redirection + sweeper kjerne
    if "redirection" in roles_b and ("fast_lead" in roles_a or "restricted" in roles_a):
        score += 0.3

    if "tailwind_setter" in roles_a and "fast_lead" in roles_b:
        score += 0.2
    if "tailwind_setter" in roles_b and "fast_lead" in roles_a:
        score += 0.2

    if "tr_setter" in roles_a and "tr_abuser" in roles_b:
        score += 0.25
    if "tr_setter" in roles_b and "tr_abuser" in roles_a:
        score += 0.25

    if "weather_setter" in roles_a | roles_b:
        score += 0.1   # weather gir generell fordel

    # Spread move-sikkerhet: Earthquake treffer partner med mindre de flyr/leviterer
    moves_a = set(mon_a.get("optimized_moves") or mon_a.get("recommended_moves", []))
    moves_b = set(mon_b.get("optimized_moves") or mon_b.get("recommended_moves", []))
    shared_spread = (moves_a | moves_b) & SPREAD_MOVES

    flying_types = {"flying", "ghost"}
    a_safe = bool(set(mon_a["types"]) & flying_types)
    b_safe = bool(set(mon_b["types"]) & flying_types)

    if "earthquake" in moves_a and not b_safe:
        score -= 0.15   # EQ treffer partner
    if "earthquake" in moves_b and not a_safe:
        score -= 0.15

    if "discharge" in moves_a and "ground" in mon_b["types"]:
        score += 0.1    # ground-type er immun mot discharge — trygt å bruke
    if "discharge" in moves_b and "ground" in mon_a["types"]:
        score += 0.1

    # Defensiv synergi: dekker hverandres svakheter
    from analyzer import get_defensive_profile
    profile_a = get_defensive_profile(mon_a["types"], chart)
    profile_b = get_defensive_profile(mon_b["types"], chart)

    weaknesses_a = set(profile_a["2x"] + profile_a["4x"])
    weaknesses_b = set(profile_b["2x"] + profile_b["4x"])
    resistances_a = set(profile_a["0.5x"] + profile_a["0.25x"] + profile_a["0x"])
    resistances_b = set(profile_b["0.5x"] + profile_b["0.25x"] + profile_b["0x"])

    # Hvor mange av As svakheter dekkes av Bs resistances?
    covered_a = weaknesses_a & resistances_b
    covered_b = weaknesses_b & resistances_a
    synergy_count = len(covered_a) + len(covered_b)
    score += synergy_count * 0.05

    # Straff hvis begge har samme svakheter
    shared_weaknesses = weaknesses_a & weaknesses_b
    score -= len(shared_weaknesses) * 0.04

    # Protect-bonus: begge bør helst ha Protect
    if has_protect(mon_a):
        score += 0.05
    if has_protect(mon_b):
        score += 0.05

    return score


# ---------------------------------------------------------------------------
# 2v2 matchup-evaluering
# ---------------------------------------------------------------------------

def evaluate_doubles_matchup(
    pair_a: tuple[dict, dict],
    pair_b: tuple[dict, dict],
    chart: dict,
) -> float:
    """
    Evaluerer ett 2v2-matchup mellom to par.
    Returnerer estimert vinnrate for pair_a (0.0–1.0).
    """
    mon_a1, mon_a2 = pair_a
    mon_b1, mon_b2 = pair_b

    score_a = 0.0
    score_b = 0.0

    # Evaluer alle 1v1-kombinasjoner på tvers
    for atk in [mon_a1, mon_a2]:
        for dfd in [mon_b1, mon_b2]:
            from optimizer import _effective_multiplier, TYPE_MULTIPLIER
            mult = _effective_multiplier(atk["types"], dfd["types"], chart)
            weight = TYPE_MULTIPLIER.get(mult, 1.0)
            spd_bonus = 0.1 if atk["stats"].get("speed", 0) > dfd["stats"].get("speed", 0) else 0
            score_a += mult * weight + spd_bonus

    for atk in [mon_b1, mon_b2]:
        for dfd in [mon_a1, mon_a2]:
            from optimizer import _effective_multiplier, TYPE_MULTIPLIER
            mult = _effective_multiplier(atk["types"], dfd["types"], chart)
            weight = TYPE_MULTIPLIER.get(mult, 1.0)
            spd_bonus = 0.1 if atk["stats"].get("speed", 0) > dfd["stats"].get("speed", 0) else 0
            score_b += mult * weight + spd_bonus

    # Spread move-bonus: treffer begge motstandere
    for atk in [mon_a1, mon_a2]:
        moves = set(atk.get("optimized_moves") or atk.get("recommended_moves", []))
        if moves & SPREAD_MOVES:
            score_a += 0.3

    for atk in [mon_b1, mon_b2]:
        moves = set(atk.get("optimized_moves") or atk.get("recommended_moves", []))
        if moves & SPREAD_MOVES:
            score_b += 0.3

    # Synergi-bonus
    score_a += partner_synergy(mon_a1, mon_a2, chart) * 0.5
    score_b += partner_synergy(mon_b1, mon_b2, chart) * 0.5

    # Speed-kontroll
    roles_a = set(detect_vgc_roles(mon_a1)) | set(detect_vgc_roles(mon_a2))
    roles_b = set(detect_vgc_roles(mon_b1)) | set(detect_vgc_roles(mon_b2))

    if "tailwind_setter" in roles_a or "tr_setter" in roles_a:
        score_a += 0.2
    if "tailwind_setter" in roles_b or "tr_setter" in roles_b:
        score_b += 0.2

    if "redirection" in roles_a:
        score_a += 0.15
    if "redirection" in roles_b:
        score_b += 0.15

    total = score_a + score_b
    if total == 0:
        return 0.5
    return score_a / total


# ---------------------------------------------------------------------------
# Simuler én full VGC-kamp (best av best pair vs best pair)
# ---------------------------------------------------------------------------

def simulate_vgc_battle(
    team_a: list[dict],
    team_b: list[dict],
    chart: dict,
    bring_n: int = 4,
) -> float:
    """
    Simulerer en VGC-kamp mellom to lag på 6.
    Begge velger sine beste 4, spiller optimalt lead-par.
    Returnerer estimert vinnrate for team_a.
    """
    # Velg beste 4 fra hvert lag (forenklet: bruk bring_selector hvis tilgjengelig)
    try:
        from bring_selector import choose_best_bring4
        bring_a = choose_best_bring4(team_a, team_b, chart)["selected"][:bring_n]
        bring_b = choose_best_bring4(team_b, team_a, chart)["selected"][:bring_n]
    except ImportError:
        # Fallback: velg 4 med høyest BST
        bring_a = sorted(team_a, key=lambda m: m.get("base_stat_total", 0), reverse=True)[:bring_n]
        bring_b = sorted(team_b, key=lambda m: m.get("base_stat_total", 0), reverse=True)[:bring_n]

    # Finn beste lead-par for hvert lag
    best_score_a = -1
    best_pair_a = (bring_a[0], bring_a[1])
    for pair in combinations(bring_a, 2):
        s = partner_synergy(pair[0], pair[1], chart)
        if s > best_score_a:
            best_score_a = s
            best_pair_a = pair

    best_score_b = -1
    best_pair_b = (bring_b[0], bring_b[1])
    for pair in combinations(bring_b, 2):
        s = partner_synergy(pair[0], pair[1], chart)
        if s > best_score_b:
            best_score_b = s
            best_pair_b = pair

    return evaluate_doubles_matchup(best_pair_a, best_pair_b, chart)


# ---------------------------------------------------------------------------
# VGC-spesifikk fitness-hjelper
# ---------------------------------------------------------------------------

def vgc_team_score(team: list[dict], chart: dict) -> dict:
    """
    Gir en detaljert VGC-rapport for ett lag.
    Brukes av analyzer og optimizer.
    """
    roles_all = []
    for mon in team:
        roles_all.extend(detect_vgc_roles(mon))
    roles_set = set(roles_all)

    has_speed_control = bool(
        {"tailwind_setter", "tr_setter"} & roles_set
    )
    has_redirection = "redirection" in roles_set
    has_spread = "spread_attacker" in roles_set
    protect_count = sum(1 for m in team if has_protect(m))
    restricted_count = roles_all.count("restricted")

    # Evaluer alle par-synergier
    pair_scores = []
    for a, b in combinations(team, 2):
        pair_scores.append(partner_synergy(a, b, chart))
    avg_synergy = sum(pair_scores) / len(pair_scores) if pair_scores else 0

    warnings = []
    if not has_speed_control:
        warnings.append("Ingen speed-kontroll (Tailwind eller Trick Room)")
    if not has_redirection:
        warnings.append("Ingen redirection (Follow Me / Rage Powder)")
    if protect_count < 4:
        warnings.append(f"Bare {protect_count}/6 har Protect — VGC-standard er minst 4")
    if restricted_count > 2:
        warnings.append(f"{restricted_count} Restricted Legendaries — maks 2 tillatt i de fleste formater")
    if not has_spread:
        warnings.append("Ingen spread attacker — mister mye doubles-verdi")

    return {
        "roles": list(roles_set),
        "has_speed_control": has_speed_control,
        "has_redirection": has_redirection,
        "has_spread": has_spread,
        "protect_count": protect_count,
        "restricted_count": restricted_count,
        "avg_pair_synergy": round(avg_synergy, 3),
        "warnings": warnings,
    }


# ---------------------------------------------------------------------------
# Kjapp test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    from fetcher import get_pokemon, get_type_chart

    print("Laster type-chart...")
    chart = get_type_chart()

    # Klassisk VGC-kjerne: Flutter Mane + Incineroar
    flutter = get_pokemon("flutter-mane")
    incin = get_pokemon("incineroar")
    incin["recommended_moves"] = ["fake-out", "flare-blitz", "parting-shot", "follow-me"]
    flutter["recommended_moves"] = ["moonblast", "shadow-ball", "dazzling-gleam", "protect"]

    print(f"\nSynergi Flutter Mane + Incineroar: {partner_synergy(flutter, incin, chart):.3f}")

    # Testlag
    names = ["flutter-mane", "incineroar", "rillaboom", "urshifu", "amoonguss", "tornadus"]
    team = [get_pokemon(n) for n in names]

    # Gi noen moves
    team[1]["recommended_moves"] = ["fake-out", "flare-blitz", "parting-shot", "follow-me"]
    team[0]["recommended_moves"] = ["moonblast", "shadow-ball", "dazzling-gleam", "protect"]
    team[4]["recommended_moves"] = ["spore", "rage-powder", "giga-drain", "protect"]
    team[5]["recommended_moves"] = ["tailwind", "bleakwind-storm", "taunt", "protect"]

    report = vgc_team_score(team, chart)
    print(f"\nVGC Lagrapport:")
    print(f"  Roller:          {', '.join(report['roles'])}")
    print(f"  Speed-kontroll:  {report['has_speed_control']}")
    print(f"  Redirection:     {report['has_redirection']}")
    print(f"  Spread attacker: {report['has_spread']}")
    print(f"  Protect-count:   {report['protect_count']}/6")
    print(f"  Avg par-synergi: {report['avg_pair_synergy']}")
    if report["warnings"]:
        print(f"\n  Advarsler:")
        for w in report["warnings"]:
            print(f"    - {w}")
