from fetcher import get_smogon_usage, get_full_profile, get_type_chart
from analyzer import analyze_team, print_team_report
from set_optimizer import optimize_pokemon_set
from legality import filter_legal_candidates, validate_team
from strategy import (
    annotate_strategy_tags,
    build_team_strategy_greedy,
    explain_strategy,
    infer_strategy,
    STRATEGIES,
)


# ---------------------------------------------------------------------------
# Roller vi ønsker på et balansert lag
# ---------------------------------------------------------------------------

ROLES = {
    "sweeper":  lambda m: (m["stats"]["attack"] + m["stats"]["speed"]) > 280,
    "tank":     lambda m: (m["stats"]["hp"] + m["stats"]["defense"]) > 240,
    "sp_sweeper": lambda m: (m["stats"]["special-attack"] + m["stats"]["speed"]) > 280,
    "sp_wall":  lambda m: (m["stats"]["hp"] + m["stats"]["special-defense"]) > 240,
    "fast":     lambda m: m["stats"]["speed"] >= 100,
    "bulky":    lambda m: m["stats"]["hp"] >= 90,
}

def assign_role(mon: dict) -> str:
    """Tildeler primærrollen til en Pokémon basert på stats."""
    for role, check in ROLES.items():
        if check(mon):
            return role
    return "generalist"


def ensure_role_balance(team: list[dict]) -> list[str]:
    """
    Sjekker om laget har en ok rollefordeling.
    Returnerer liste med advarsler.
    """
    warnings = []
    roles = [assign_role(m) for m in team]

    has_speed = any(m["stats"].get("speed", 0) >= 100 for m in team)
    has_bulk = any(
        (m["stats"].get("hp", 0) + m["stats"].get("defense", 0)) > 220
        for m in team
    )
    has_sp_attack = any(m["stats"].get("special-attack", 0) >= 90 for m in team)
    has_attack = any(m["stats"].get("attack", 0) >= 90 for m in team)

    if not has_speed:
        warnings.append("Ingen raske Pokémon (speed ≥ 100) — laget kan bli outspeeded")
    if not has_bulk:
        warnings.append("Ingen skikkelig tank — laget kan være skjørt")
    if not has_sp_attack:
        warnings.append("Mangler special attacker — lett å walle med høy Def")
    if not has_attack:
        warnings.append("Mangler fysisk attacker — lett å walle med høy SpDef")

    return warnings


# ---------------------------------------------------------------------------
# Hoved-builder
# ---------------------------------------------------------------------------

def build_team(
    format_: str = "ou",
    top_n: int = 60,
    team_size: int = 6,
    banned: list[str] = None,
    required: list[str] = None,
    strategy: str = None,
) -> dict:
    """
    Bygger et kompetitivt Pokémon-lag for et gitt format.

    format_:  ou, uu, ru, nu, vgc, ubers
    top_n:    hvor mange Smogon-kandidater å vurdere
    banned:   Pokémon du ikke vil ha med (f.eks. ["garchomp"])
    required: Pokémon som MÅ være med (f.eks. ["dragonite"])

    Returnerer dict med ferdig lag + analyse.
    """
    banned = [b.lower() for b in (banned or [])]
    required = [r.lower() for r in (required or [])]

    print(f"\n[1/4] Henter Smogon usage-data for {format_.upper()}...")
    smogon_list = get_smogon_usage(format_, top_n=top_n)

    print(f"[2/4] Laster Pokémon-profiler ({len(smogon_list)} kandidater)...")
    candidates = []
    for entry in smogon_list:
        name = entry["name"]
        if name in banned:
            print(f"  Hopper over (banned): {name}")
            continue
        try:
            profile = get_full_profile(name, entry)
            profile = optimize_pokemon_set(profile, format_=format_)
            profile = annotate_strategy_tags(profile)
            profile["role"] = assign_role(profile)
            candidates.append(profile)
        except Exception as e:
            print(f"  Kunne ikke hente {name}: {e}")

    print(f"[3/4] Laster type-chart...")
    chart = get_type_chart()

    candidates, rejected = filter_legal_candidates(candidates, format_)
    if rejected:
        print(f"  Legalitet: filtrerte bort {len(rejected)} ulovlige kandidater")
        for name, problems in rejected[:5]:
            print(f"    - {name}: {problems[0]}")

    # Legg til påkrevde Pokémon først
    pre_team = []
    remaining_candidates = []
    for mon in candidates:
        if mon["name"] in required:
            pre_team.append(mon)
            print(f"  Låser inn (required): {mon['name']}")
        else:
            remaining_candidates.append(mon)

    slots_left = team_size - len(pre_team)

    strategy_name = strategy or infer_strategy(remaining_candidates, format_, required_team=pre_team)
    if strategy_name not in STRATEGIES:
        print(f"  Ukjent strategi '{strategy_name}', bruker balance")
        strategy_name = "balance"

    print(f"[4/4] Bygger lag rundt strategi: {STRATEGIES[strategy_name]['label']} ({slots_left} plasser igjen)...")
    final_team = build_team_strategy_greedy(
        remaining_candidates,
        chart,
        size=team_size,
        strategy_name=strategy_name,
        pre_team=pre_team,
    )
    legality_warnings = validate_team(final_team, format_)

    # Analyser ferdig lag
    analysis = analyze_team(final_team, chart)

    # Rollesjekk
    role_warnings = ensure_role_balance(final_team)

    return {
        "format": format_.upper(),
        "team": final_team,
        "analysis": analysis,
        "role_warnings": role_warnings,
        "legality_warnings": legality_warnings,
        "strategy": strategy_name,
        "strategy_report": explain_strategy(final_team, strategy_name),
    }


def format_team_for_llm(result: dict) -> str:
    """
    Lager en kompakt tekstoppsummering av laget — klar til å sende til Claude.
    """
    team = result["team"]
    analysis = result["analysis"]
    fmt = result["format"]

    lines = [f"Format: {fmt}", "", "Lag:"]
    if result.get("strategy_report"):
        lines.extend(["", *result["strategy_report"]])
    for mon in team:
        types = " / ".join(mon["types"]).upper()
        role = mon.get("role", "?")
        usage = mon.get("usage_percent", 0)
        item = mon.get("recommended_item", "?")
        nature = mon.get("recommended_nature", "?")
        moves = ", ".join(mon.get("recommended_moves", [])[:4]) or "ukjent"
        stats = mon.get("stats", {})
        bst = mon.get("base_stat_total", 0)

        lines.append(f"\n  {mon['name'].upper()} [{types}]")
        lines.append(f"    Rolle: {role} | Usage: {usage}% | BST: {bst}")
        if mon.get("strategy_tags"):
            lines.append(f"    Strategi-tags: {', '.join(mon['strategy_tags'][:6])}")
        lines.append(f"    Item: {item} | Nature: {nature}")
        lines.append(f"    Moves: {moves}")
        lines.append(f"    Forsvar: 4x={analysis['members'][team.index(mon)]['defense']['4x']} "
                     f"2x={analysis['members'][team.index(mon)]['defense']['2x'][:3]}")

    lines.append(f"\nOffensiv dekning: {', '.join(analysis['offensive_coverage'])}")
    lines.append(f"Udekte typer: {', '.join(analysis['uncovered_types'])}")

    if analysis["critical_weaknesses"]:
        crit = ", ".join(f"{t}({c})" for t, c in analysis["critical_weaknesses"].items())
        lines.append(f"Kritiske svakheter: {crit}")

    if result["role_warnings"]:
        lines.append(f"\nAdvarsler:")
        for w in result["role_warnings"]:
            lines.append(f"  - {w}")

    if result.get("legality_warnings"):
        lines.append(f"\nLegalitet:")
        for warning in result["legality_warnings"]:
            lines.append(f"  - {warning}")

    lines.append(f"\nTeam score: {analysis['team_score']} / 100")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Kjapp test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    result = build_team(
        format_="ou",
        top_n=40,
        banned=[],
        required=[],
    )

    print_team_report(result["analysis"])

    if result["role_warnings"]:
        print("\nROLLEADVARSLER:")
        for w in result["role_warnings"]:
            print(f"  - {w}")

    print("\n--- Tekst klar for Claude ---")
    print(format_team_for_llm(result))
