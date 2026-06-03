from collections import Counter
from fetcher import get_type_chart


# ---------------------------------------------------------------------------
# Svakhetsanalyse for én Pokémon
# ---------------------------------------------------------------------------

def get_defensive_profile(types: list[str], chart: dict) -> dict:
    """
    Regner ut hva en Pokémon med gitte typer tar x2, x0.5 og x0 skade fra.
    Håndterer doble typer korrekt (multiplikasjon av effekter).
    """
    all_types = [t for t in chart.keys()]
    multipliers = {t: 1.0 for t in all_types}

    for poke_type in types:
        type_data = chart.get(poke_type, {})
        for attacker in type_data.get("double_damage_from", []):
            multipliers[attacker] *= 2.0
        for attacker in type_data.get("half_damage_from", []):
            multipliers[attacker] *= 0.5
        for attacker in type_data.get("no_damage_from", []):
            multipliers[attacker] *= 0.0

    return {
        "4x": [t for t, m in multipliers.items() if m == 4.0],
        "2x": [t for t, m in multipliers.items() if m == 2.0],
        "1x": [t for t, m in multipliers.items() if m == 1.0],
        "0.5x": [t for t, m in multipliers.items() if m == 0.5],
        "0.25x": [t for t, m in multipliers.items() if m == 0.25],
        "0x": [t for t, m in multipliers.items() if m == 0.0],
    }


def get_offensive_coverage(types: list[str], chart: dict) -> dict:
    """
    Hvilke typer treffer en Pokémon med gitte STAB-typer supereffektivt?
    """
    hits_super = set()
    hits_not_very = set()
    hits_immune = set()

    for poke_type in types:
        type_data = chart.get(poke_type, {})
        hits_super.update(type_data.get("double_damage_to", []))
        hits_not_very.update(type_data.get("half_damage_to", []))
        hits_immune.update(type_data.get("no_damage_to", []))

    return {
        "super_effective": sorted(hits_super),
        "not_very_effective": sorted(hits_not_very - hits_super),
        "immune": sorted(hits_immune),
    }


def _offensive_types(mon: dict) -> list[str]:
    """Bruker optimaliserte move-typer når de finnes, ellers PokÃ©mon-typene."""
    move_types = mon.get("optimized_move_types") or mon.get("recommended_move_types") or []
    return move_types or mon.get("types", [])


# ---------------------------------------------------------------------------
# Lagsanalyse
# ---------------------------------------------------------------------------

def analyze_team(team: list[dict], chart: dict = None) -> dict:
    """
    Analyserer et helt lag på 6 Pokémon.

    team: liste med Pokémon-profiler fra fetcher.get_full_profile()
    Returnerer en detaljert rapport med svakheter, dekkning og score.
    """
    if chart is None:
        print("Laster type-chart...")
        chart = get_type_chart()

    team_weaknesses = Counter()
    team_resistances = Counter()
    team_immunities = Counter()
    team_coverage = set()
    member_profiles = []

    for mon in team:
        types = mon["types"]
        defense = get_defensive_profile(types, chart)
        offense = get_offensive_coverage(_offensive_types(mon), chart)

        # Tell opp svakheter på lagnivå
        for t in defense["4x"]:
            team_weaknesses[t] += 2   # teller dobbelt — svært kritisk
        for t in defense["2x"]:
            team_weaknesses[t] += 1
        for t in defense["0.5x"]:
            team_resistances[t] += 1
        for t in defense["0.25x"]:
            team_resistances[t] += 2
        for t in defense["0x"]:
            team_immunities[t] += 1

        team_coverage.update(offense["super_effective"])

        member_profiles.append({
            "name": mon["name"],
            "types": types,
            "moves": mon.get("optimized_moves") or mon.get("recommended_moves", []),
            "item": mon.get("recommended_item", ""),
            "defense": defense,
            "offense": offense,
            "bst": mon.get("base_stat_total", 0),
        })

    # Finn kritiske svakheter (3+ Pokémon på laget tar x2 eller verre)
    critical_weaknesses = {t: count for t, count in team_weaknesses.items() if count >= 3}

    # Typer laget ikke dekker offensivt
    all_types = set(chart.keys())
    uncovered_types = sorted(all_types - team_coverage)

    # Scorer laget (høyere = bedre)
    coverage_score = len(team_coverage) / len(all_types) * 100
    weakness_penalty = sum(critical_weaknesses.values()) * 5
    immunity_bonus = len(team_immunities) * 3
    team_score = round(coverage_score - weakness_penalty + immunity_bonus, 1)

    return {
        "members": member_profiles,
        "team_weaknesses": dict(team_weaknesses.most_common()),
        "team_resistances": dict(team_resistances.most_common()),
        "team_immunities": dict(team_immunities),
        "critical_weaknesses": critical_weaknesses,
        "offensive_coverage": sorted(team_coverage),
        "uncovered_types": uncovered_types,
        "coverage_score": round(coverage_score, 1),
        "team_score": team_score,
    }



# ---------------------------------------------------------------------------
# VGC-analyse
# ---------------------------------------------------------------------------

def _has_any(mon: dict, fields: list[str]) -> bool:
    """Returnerer True hvis Pokémon-profilen har minst ett av feltene satt til True."""
    return any(bool(mon.get(field, False)) for field in fields)


def _move_in_profile(mon: dict, move_names: list[str]) -> bool:
    """
    Fallback hvis fetcher.py ikke har egne has_* felt.
    Sjekker både moves og recommended_moves.
    """
    wanted = {m.lower().replace(" ", "-") for m in move_names}
    moves = {m.lower().replace(" ", "-") for m in mon.get("moves", [])}
    recommended = {m.lower().replace(" ", "-") for m in mon.get("recommended_moves", [])}
    return bool(wanted & (moves | recommended))


def _has_protect(mon: dict) -> bool:
    return bool(mon.get("has_protect")) or _move_in_profile(mon, ["protect"])


def _has_tailwind(mon: dict) -> bool:
    return bool(mon.get("has_tailwind")) or _move_in_profile(mon, ["tailwind"])


def _has_trick_room(mon: dict) -> bool:
    return bool(mon.get("has_trick_room")) or _move_in_profile(mon, ["trick-room", "trick room"])


def _has_redirection(mon: dict) -> bool:
    return (
        bool(mon.get("has_follow_me"))
        or bool(mon.get("has_rage_powder"))
        or _move_in_profile(mon, ["follow-me", "follow me", "rage-powder", "rage powder"])
    )


def _has_fake_out(mon: dict) -> bool:
    return bool(mon.get("has_fake_out")) or _move_in_profile(mon, ["fake-out", "fake out"])


def _has_weather(mon: dict) -> bool:
    return _has_any(mon, ["has_sunny_day", "has_rain_dance", "has_snow_scape", "has_sandstorm"]) or _move_in_profile(
        mon,
        ["sunny-day", "sunny day", "rain-dance", "rain dance", "snow-scape", "snowscape", "sandstorm"],
    )


def _is_bulky(mon: dict) -> bool:
    stats = mon.get("stats", {})
    return (
        stats.get("hp", 0)
        + stats.get("defense", 0)
        + stats.get("special-defense", 0)
    ) >= 280


def _is_fast(mon: dict) -> bool:
    return mon.get("stats", {}).get("speed", 0) >= 100


def _is_slow_tr_candidate(mon: dict) -> bool:
    return mon.get("stats", {}).get("speed", 999) <= 60


def _is_offensive_threat(mon: dict) -> bool:
    stats = mon.get("stats", {})
    return stats.get("attack", 0) >= 110 or stats.get("special-attack", 0) >= 110


def _pair_type_synergy(mon_a: dict, mon_b: dict, chart: dict) -> float:
    """
    Enkel 2v2-synergi:
    - bonus hvis en dekker svakheter til den andre
    - straff hvis begge deler mange svakheter
    """
    def_a = get_defensive_profile(mon_a.get("types", []), chart)
    def_b = get_defensive_profile(mon_b.get("types", []), chart)

    weak_a = set(def_a["4x"] + def_a["2x"])
    weak_b = set(def_b["4x"] + def_b["2x"])
    resist_a = set(def_a["0.5x"] + def_a["0.25x"] + def_a["0x"])
    resist_b = set(def_b["0.5x"] + def_b["0.25x"] + def_b["0x"])

    shared_weaknesses = weak_a & weak_b
    covered_a_by_b = weak_a & resist_b
    covered_b_by_a = weak_b & resist_a

    score = 0.0
    score += len(covered_a_by_b) * 1.0
    score += len(covered_b_by_a) * 1.0
    score -= len(shared_weaknesses) * 1.5

    return score


def _pair_role_synergy(mon_a: dict, mon_b: dict) -> float:
    """
    VGC-spesifikk par-synergi.
    Eksempler:
    - Tailwind + offensiv trussel
    - Trick Room + treg offensiv trussel
    - Redirection + setup/support
    - Fake Out + offensiv partner
    """
    score = 0.0

    mons = [mon_a, mon_b]

    has_tailwind = any(_has_tailwind(m) for m in mons)
    has_tr = any(_has_trick_room(m) for m in mons)
    has_redirect = any(_has_redirection(m) for m in mons)
    has_fake_out = any(_has_fake_out(m) for m in mons)
    has_weather = any(_has_weather(m) for m in mons)
    has_threat = any(_is_offensive_threat(m) for m in mons)
    has_bulky = any(_is_bulky(m) for m in mons)
    has_fast = any(_is_fast(m) for m in mons)
    has_slow_threat = any(_is_slow_tr_candidate(m) and _is_offensive_threat(m) for m in mons)

    if has_tailwind and has_threat:
        score += 2.0
    if has_tailwind and has_fast:
        score += 0.75
    if has_tr and has_slow_threat:
        score += 2.0
    if has_redirect and has_threat:
        score += 1.5
    if has_fake_out and has_threat:
        score += 1.25
    if has_weather and has_threat:
        score += 0.75
    if has_bulky and has_threat:
        score += 0.75

    # Litt straff for anti-synergi: Tailwind og ren Trick Room-plan i samme lead-par
    if has_tailwind and has_tr:
        score -= 0.5

    return score


def analyze_vgc_team(team: list[dict], chart: dict = None) -> dict:
    """
    VGC-spesifikk analyse av et lag.

    Vurderer:
    - 2v2 lead/par-synergier
    - Protect-tilgang
    - speed-kontroll: Tailwind eller Trick Room
    - redirection: Follow Me eller Rage Powder
    - Fake Out og weather-support
    """
    if chart is None:
        print("Laster type-chart...")
        chart = get_type_chart()

    base_analysis = analyze_team(team, chart)

    protect_users = [m["name"] for m in team if _has_protect(m)]
    tailwind_users = [m["name"] for m in team if _has_tailwind(m)]
    trick_room_users = [m["name"] for m in team if _has_trick_room(m)]
    redirection_users = [m["name"] for m in team if _has_redirection(m)]
    fake_out_users = [m["name"] for m in team if _has_fake_out(m)]
    weather_users = [m["name"] for m in team if _has_weather(m)]
    restricted = [m["name"] for m in team if m.get("is_restricted")]

    pair_scores = []
    for i in range(len(team)):
        for j in range(i + 1, len(team)):
            mon_a = team[i]
            mon_b = team[j]
            type_score = _pair_type_synergy(mon_a, mon_b, chart)
            role_score = _pair_role_synergy(mon_a, mon_b)
            total_score = round(type_score + role_score, 2)

            pair_scores.append({
                "pair": [mon_a["name"], mon_b["name"]],
                "score": total_score,
                "type_synergy": round(type_score, 2),
                "role_synergy": round(role_score, 2),
            })

    pair_scores.sort(key=lambda x: x["score"], reverse=True)

    warnings = []

    if len(protect_users) < max(2, len(team) // 2):
        warnings.append("Få Protect-brukere — Protect er nesten obligatorisk i VGC.")

    if not tailwind_users and not trick_room_users:
        warnings.append("Ingen speed-kontroll — legg til Tailwind eller Trick Room.")

    if not redirection_users:
        warnings.append("Ingen redirection — Follow Me/Rage Powder kan gjøre setup og posisjonering tryggere.")

    if not fake_out_users:
        warnings.append("Ingen Fake Out — laget kan mangle tidlig tempo/lead-pressure.")

    if len(restricted) > 2:
        warnings.append("Mer enn 2 Restricted Pokémon — ulovlig i mange VGC-regelsett.")

    # Enkel VGC-score
    score = base_analysis["team_score"]
    score += min(len(protect_users), 4) * 2
    score += 8 if tailwind_users or trick_room_users else -12
    score += 5 if redirection_users else -4
    score += 3 if fake_out_users else 0
    score += 2 if weather_users else 0
    score += sum(p["score"] for p in pair_scores[:3]) if pair_scores else 0
    score -= len(warnings) * 2

    return {
        "base_analysis": base_analysis,
        "vgc_score": round(score, 1),
        "protect_users": protect_users,
        "tailwind_users": tailwind_users,
        "trick_room_users": trick_room_users,
        "speed_control_users": sorted(set(tailwind_users + trick_room_users)),
        "redirection_users": redirection_users,
        "fake_out_users": fake_out_users,
        "weather_users": weather_users,
        "restricted": restricted,
        "best_pairs": pair_scores[:10],
        "warnings": warnings,
    }


def print_vgc_report(vgc_analysis: dict):
    """Pretty-print for analyze_vgc_team()."""
    print("\n" + "=" * 55)
    print("  VGC-RAPPORT")
    print("=" * 55)

    print(f"\nVGC SCORE: {vgc_analysis['vgc_score']}")

    print("\nROLLER:")
    print(f"  Protect:       {', '.join(vgc_analysis['protect_users']) or 'Ingen'}")
    print(f"  Tailwind:      {', '.join(vgc_analysis['tailwind_users']) or 'Ingen'}")
    print(f"  Trick Room:    {', '.join(vgc_analysis['trick_room_users']) or 'Ingen'}")
    print(f"  Redirection:   {', '.join(vgc_analysis['redirection_users']) or 'Ingen'}")
    print(f"  Fake Out:      {', '.join(vgc_analysis['fake_out_users']) or 'Ingen'}")
    print(f"  Weather:       {', '.join(vgc_analysis['weather_users']) or 'Ingen'}")
    print(f"  Restricted:    {', '.join(vgc_analysis['restricted']) or 'Ingen'}")

    print("\nBESTE 2v2-PAR:")
    for pair in vgc_analysis["best_pairs"][:5]:
        print(
            f"  {pair['pair'][0]} + {pair['pair'][1]} "
            f"| score={pair['score']} "
            f"(type={pair['type_synergy']}, rolle={pair['role_synergy']})"
        )

    if vgc_analysis["warnings"]:
        print("\nVGC-ADVARSLER:")
        for warning in vgc_analysis["warnings"]:
            print(f"  - {warning}")

    print("=" * 55)



# ---------------------------------------------------------------------------
# Greedy team-builder
# ---------------------------------------------------------------------------

def build_team_greedy(candidates: list[dict], chart: dict = None, size: int = 6) -> list[dict]:
    """
    Bygger et lag ved å plukke Pokémon én etter én.
    Velger alltid den som forbedrer type-dekning mest og legger til færrest nye svakheter.

    candidates: liste med Pokémon-profiler (fra fetcher)
    """
    if chart is None:
        chart = get_type_chart()

    team = []
    remaining = list(candidates)

    while len(team) < size and remaining:
        best_mon = None
        best_delta = -float("inf")

        current_analysis = analyze_team(team, chart) if team else None
        current_coverage = set(current_analysis["offensive_coverage"]) if current_analysis else set()
        current_weaknesses = sum(current_analysis["critical_weaknesses"].values()) if current_analysis else 0

        for mon in remaining:
            trial_team = team + [mon]
            trial = analyze_team(trial_team, chart)

            new_coverage = len(set(trial["offensive_coverage"]) - current_coverage)
            new_weaknesses = sum(trial["critical_weaknesses"].values()) - current_weaknesses

            # Prioriter ny dekning, straff nye kritiske svakheter
            delta = (new_coverage * 2) - (new_weaknesses * 3) + (mon.get("usage_percent", 0) * 0.1)

            if delta > best_delta:
                best_delta = delta
                best_mon = mon

        if best_mon:
            team.append(best_mon)
            remaining.remove(best_mon)
            print(f"  Valgte: {best_mon['name']:20} (delta: {best_delta:.1f})")

    return team


# ---------------------------------------------------------------------------
# Pretty-print rapport
# ---------------------------------------------------------------------------

def print_team_report(analysis: dict):
    print("\n" + "=" * 55)
    print("  LAGRAPPORT")
    print("=" * 55)

    print("\nMEDLEMMER:")
    for m in analysis["members"]:
        types_str = " / ".join(m["types"]).upper()
        moves = ", ".join(m.get("moves", [])[:4]) or "ukjent moveset"
        item = m.get("item") or "ukjent item"
        weaknesses_4x = m["defense"]["4x"]
        weaknesses_2x = m["defense"]["2x"]
        weak_str = ""
        if weaknesses_4x:
            weak_str += f"  !!4x: {', '.join(weaknesses_4x)}"
        if weaknesses_2x:
            weak_str += f"  2x: {', '.join(weaknesses_2x[:3])}"
        print(f"  {m['name']:20} [{types_str}]{weak_str}")
        print(f"    Item: {item} | Moves: {moves}")

    print(f"\nOFFENSIV DEKNING ({len(analysis['offensive_coverage'])}/18 typer):")
    print(f"  {', '.join(analysis['offensive_coverage'])}")

    if analysis["uncovered_types"]:
        print(f"\nUDEKKEDE TYPER:")
        print(f"  {', '.join(analysis['uncovered_types'])}")

    if analysis["critical_weaknesses"]:
        print(f"\n⚠ KRITISKE SVAKHETER (3+ Pokémon sårbare):")
        for t, count in sorted(analysis["critical_weaknesses"].items(), key=lambda x: -x[1]):
            print(f"  {t:12} — {count} Pokémon sårbare")

    print(f"\nSCORE: {analysis['team_score']} / 100")
    print(f"  Dekningsscore:   {analysis['coverage_score']}%")
    print("=" * 55)


# ---------------------------------------------------------------------------
# Kjapp test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    from fetcher import get_pokemon

    print("Laster type-chart (caches etter første gang)...")
    chart = get_type_chart()

    # Testlag — klassisk OU-kjerne
    test_names = ["garchomp", "corviknight", "heatran", "clefable", "urshifu", "weavile"]
    print(f"\nHenter data for: {', '.join(test_names)}")
    team = [get_pokemon(name) for name in test_names]

    analysis = analyze_team(team, chart)
    print_team_report(analysis)

    
