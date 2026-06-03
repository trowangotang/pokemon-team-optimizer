"""
optimizer.py — Genetisk algoritme + VGC bring-4 fitness for Pokémon-teambuilding.

Kjør lokalt:
    python src/optimizer.py --format vgc --generations 50 --population 200 --no-ai

Kjør på supercomputer (SLURM-eksempel):
    sbatch slurm_optimizer.sh
"""

import random
import argparse
import multiprocessing as mp
from dataclasses import dataclass
from itertools import combinations
import json
import time
from pathlib import Path

from fetcher import get_smogon_usage, get_full_profile, get_type_chart
from analyzer import analyze_team
from bring_selector import (
    choose_best_bring4,
    pair_synergy_score,
    role_balance_score as bring_role_balance_score,
    score_pokemon_vs_pokemon,
    shared_weakness_penalty,
    stat_score,
    usage_score,
)
from set_optimizer import optimize_pokemon_set
from showdown_io import export_showdown_team
from legality import is_legal_team as legality_is_legal_team
from legality import validate_team


# ---------------------------------------------------------------------------
# Datastrukturer
# ---------------------------------------------------------------------------

@dataclass
class Individual:
    """Ett lag = ett individ i den genetiske algoritmen."""
    team: list[dict]
    fitness: float = 0.0


@dataclass
class IdIndividual:
    """HPC-vennlig individ: et lag er bare kandidat-ID-er."""
    team: tuple[int, ...]
    fitness: float = 0.0


@dataclass
class FitnessContext:
    candidates: list[dict]
    meta_teams: list[tuple[int, ...]]
    chart: dict
    pair_scores: list[list[float]]
    pair_synergy: list[list[float]]
    max_restricted: int = 0
    format_: str = "vgc"


_FITNESS_CONTEXT: FitnessContext | None = None


# ---------------------------------------------------------------------------
# VGC roller / kandidatmerking
# ---------------------------------------------------------------------------

TAILWIND_SETTERS = {
    "tornadus", "tornadus-incarnate", "tornadus-therian",
    "whimsicott", "talonflame", "murkrow", "pelipper",
    "corviknight", "braviary", "braviary-hisui", "suicune",
}

TRICK_ROOM_SETTERS = {
    "indeedee-f", "indeedee", "farigiraf", "cresselia", "porygon2",
    "dusclops", "hatterene", "bronzong", "gothitelle", "armarouge",
    "mimikyu", "oranguru", "lunala", "calyrex-ice", "calyrex-shadow",
}

REDIRECTION_USERS = {
    "amoonguss", "indeedee-f", "indeedee", "clefairy", "clefable",
    "togekiss", "maushold", "ogerpon-wellspring", "ogerpon-cornerstone",
    "ogerpon-hearthflame", "ogerpon",
}

WEATHER_SETTERS = {
    "pelipper", "torkoal", "tyranitar", "hippowdon",
    "abomasnow", "ninetales-alola", "kyogre", "groudon", "koraidon",
}

# Typiske Restricted Legendaries i moderne VGC-regler.
# Ikke alle er lovlige i alle regler, derfor brukes dette kun som flagg.
RESTRICTED_LEGENDARIES = {
    "mewtwo", "lugia", "ho-oh",
    "kyogre", "groudon", "rayquaza",
    "dialga", "dialga-origin", "palkia", "palkia-origin", "giratina", "giratina-origin",
    "reshiram", "zekrom", "kyurem", "kyurem-black", "kyurem-white",
    "xerneas", "yveltal", "zygarde", "zygarde-10", "zygarde-50", "zygarde-complete",
    "cosmog", "cosmoem", "solgaleo", "lunala", "necrozma",
    "necrozma-dusk", "necrozma-dawn", "necrozma-ultra",
    "zacian", "zacian-crowned", "zamazenta", "zamazenta-crowned", "eternatus",
    "calyrex", "calyrex-ice", "calyrex-shadow",
    "koraidon", "miraidon", "terapagos", "terapagos-terastal", "terapagos-stellar",
}


def _all_known_moves(mon: dict) -> set[str]:
    """Samler moves fra PokéAPI + Smogon-anbefalinger hvis de finnes."""
    moves = set()
    for key in ("moves", "recommended_moves", "top_moves"):
        for move in mon.get(key, []) or []:
            moves.add(str(move).lower().replace(" ", "-"))
    return moves


def add_vgc_roles(mon: dict) -> dict:
    """
    Legger til VGC-spesifikke flags i Pokémon-profilen.

    Flags:
      is_tailwind_setter
      is_trick_room_setter
      is_redirection_user
      is_weather_setter
      is_lead_candidate
      is_restricted
      roles
    """
    mon = dict(mon)
    name = mon.get("name", "").lower()
    moves = _all_known_moves(mon)
    stats = mon.get("stats", {})

    speed = stats.get("speed", 0)
    attack = stats.get("attack", 0)
    sp_attack = stats.get("special-attack", 0)
    bulk = stats.get("hp", 0) + stats.get("defense", 0) + stats.get("special-defense", 0)

    is_tailwind = name in TAILWIND_SETTERS or "tailwind" in moves
    is_tr = name in TRICK_ROOM_SETTERS or "trick-room" in moves
    is_redirect = (
        name in REDIRECTION_USERS
        or "follow-me" in moves
        or "rage-powder" in moves
    )
    is_weather = (
        name in WEATHER_SETTERS
        or mon.get("recommended_ability", "").lower().replace(" ", "-") in {
            "drizzle", "drought", "sand-stream", "snow-warning", "orichalcum-pulse",
        }
    )
    is_restricted = name in RESTRICTED_LEGENDARIES

    # Enkel lead-heuristikk:
    # god lead hvis den setter speed/weather, redirecter, er rask, eller har fake out.
    is_lead = (
        is_tailwind
        or is_tr
        or is_redirect
        or is_weather
        or speed >= 100
        or "fake-out" in moves
        or (bulk >= 280 and (attack >= 95 or sp_attack >= 95))
    )

    roles = []
    if is_tailwind:
        roles.append("Tailwind-setter")
    if is_tr:
        roles.append("TR-setter")
    if is_redirect:
        roles.append("Redirection")
    if is_weather:
        roles.append("Weather-setter")
    if is_lead:
        roles.append("Lead")
    if is_restricted:
        roles.append("Restricted")

    mon["is_tailwind_setter"] = is_tailwind
    mon["is_trick_room_setter"] = is_tr
    mon["is_redirection_user"] = is_redirect
    mon["is_weather_setter"] = is_weather
    mon["is_lead_candidate"] = is_lead
    mon["is_restricted"] = is_restricted
    mon["roles"] = sorted(set(mon.get("roles", []) + roles))

    return mon


def annotate_candidates(candidates: list[dict]) -> list[dict]:
    """Legger VGC-roller på hele kandidatlisten."""
    return [add_vgc_roles(c) for c in candidates]


def team_role_score(team: list[dict], max_restricted: int = 0) -> float:
    """
    VGC-rollebonus/straff.
    Viktigst: laget må ha speed control: Tailwind eller Trick Room.
    """
    has_tailwind = any(m.get("is_tailwind_setter") for m in team)
    has_tr = any(m.get("is_trick_room_setter") for m in team)
    has_speed_control = has_tailwind or has_tr
    has_redirect = any(m.get("is_redirection_user") for m in team)
    has_weather = any(m.get("is_weather_setter") for m in team)
    lead_count = sum(1 for m in team if m.get("is_lead_candidate"))
    restricted_count = sum(1 for m in team if m.get("is_restricted"))

    score = 0.0

    # Hard VGC-prioritet: minst én form for speed control.
    if has_speed_control:
        score += 0.12
    else:
        score -= 0.25

    if has_tailwind and has_tr:
        score += 0.04  # fleksibel speed plan, men ikke for stor bonus

    if has_redirect:
        score += 0.06

    if has_weather:
        score += 0.03

    if lead_count >= 2:
        score += 0.05
    elif lead_count == 0:
        score -= 0.08

    # Restricted-støtte.
    if max_restricted >= 0 and restricted_count > max_restricted:
        score -= 0.35 * (restricted_count - max_restricted)

    # Hvis formatet tillater restricted, gi liten bonus for å faktisk bruke én.
    if max_restricted > 0 and 1 <= restricted_count <= max_restricted:
        score += 0.05 * restricted_count

    return score


def is_legal_team(team: list[dict], max_restricted: int = 0, format_: str = "vgc") -> bool:
    """Sjekker formatlegalitet via legality-motoren."""
    return legality_is_legal_team(team, format_, max_restricted=max_restricted)


# ---------------------------------------------------------------------------
# Forenklet kampmotor
# ---------------------------------------------------------------------------
# Beholdes for eventuell testing, men fitness bruker nå bring_selector.

TYPE_MULTIPLIER = {4.0: 2, 2.0: 1.5, 1.0: 1.0, 0.5: 0.7, 0.25: 0.5, 0.0: 0}

def _effective_multiplier(attacker_types: list[str], defender_types: list[str], chart: dict) -> float:
    """Beregner høyeste type-effektivitet attacker kan oppnå mot defender."""
    best = 0.0
    for atk_type in attacker_types:
        mult = 1.0
        for def_type in defender_types:
            if atk_type in chart.get(def_type, {}).get("double_damage_from", []):
                mult *= 2.0
            elif atk_type in chart.get(def_type, {}).get("half_damage_from", []):
                mult *= 0.5
            elif atk_type in chart.get(def_type, {}).get("no_damage_from", []):
                mult *= 0.0
        best = max(best, mult)
    return best


def simulate_battle(team_a: list[dict], team_b: list[dict], chart: dict) -> float:
    """
    Gammel forenklet kampmotor — beholdes for debugging.
    Fitness bruker choose_best_bring4(...) lenger ned.
    """
    if len(team_a) >= 4 and len(team_b) >= 4:
        result_a = choose_best_bring4(team_a, team_b, chart)
        result_b = choose_best_bring4(team_b, team_a, chart)
        return max(0.0, min(1.0, 0.5 + (result_a["score"] - result_b["score"]) / 80.0))

    score_a = 0.0
    score_b = 0.0

    for mon_a in team_a:
        for mon_b in team_b:
            atk_a_mult = _effective_multiplier(mon_a["types"], mon_b["types"], chart)
            atk_b_mult = _effective_multiplier(mon_b["types"], mon_a["types"], chart)

            spd_a = mon_a["stats"].get("speed", 50)
            spd_b = mon_b["stats"].get("speed", 50)
            speed_bonus_a = 0.15 if spd_a > spd_b else (-0.1 if spd_a < spd_b else 0)

            bst_ratio = mon_a.get("base_stat_total", 400) / max(mon_b.get("base_stat_total", 400), 1)
            bst_bonus = (bst_ratio - 1.0) * 0.1

            matchup_a = (atk_a_mult * TYPE_MULTIPLIER.get(atk_a_mult, 1.0)) + speed_bonus_a + bst_bonus
            matchup_b = (atk_b_mult * TYPE_MULTIPLIER.get(atk_b_mult, 1.0)) - speed_bonus_a - bst_bonus

            score_a += max(matchup_a, 0)
            score_b += max(matchup_b, 0)

    total = score_a + score_b
    if total == 0:
        return 0.5
    return score_a / total


# ---------------------------------------------------------------------------
# Fitness-funksjon
# ---------------------------------------------------------------------------

def _normalize_bring_score(score: float) -> float:
    """
    bring_selector-score er ikke 0-1.
    Vi komprimerer den til ca. 0-1 slik at den fungerer som fitness-komponent.
    """
    return max(0.0, min(1.0, 0.5 + score / 40.0))


def compute_fitness(
    team: list[dict],
    meta_teams: list[list[dict]],
    chart: dict,
    max_restricted: int = 0,
    format_: str = "vgc",
) -> float:
    """
    Fitness = VGC bring-4 styrke mot meta-lag + VGC-rollebonus.

    Viktig endring:
    - Evaluerer ikke lenger hele 6v6-laget direkte.
    - For hvert meta-lag bruker den bring_selector til å finne beste 4 av 6.
    - bring_selector vurderer alle 15 egne bring-4 mot alle mulige motstander-bring-4.
    """
    if not team:
        return 0.0

    if not is_legal_team(team, max_restricted=max_restricted, format_=format_):
        return -1.0

    bring_scores = []
    for opp in meta_teams:
        result = choose_best_bring4(team, opp, chart)

        normalized_score = _normalize_bring_score(result["score"])
        win_rate = result.get("win_rate", 0.0)

        # Kombiner kvaliteten på beste bring-4 med hvor mange opp-bring4 den slår.
        bring_scores.append((normalized_score * 0.65) + (win_rate * 0.35))

    avg_bring_score = sum(bring_scores) / len(bring_scores)

    # Bonuser fra statisk analyse
    analysis = analyze_team(team, chart)
    coverage_bonus = analysis["coverage_score"] / 100 * 0.10
    crit_weakness_penalty = len(analysis["critical_weaknesses"]) * 0.04
    set_bonus = sum(mon.get("set_score", 0.0) for mon in team) / max(len(team), 1)

    role_bonus = team_role_score(team, max_restricted=max_restricted)

    return avg_bring_score + coverage_bonus + role_bonus + set_bonus - crit_weakness_penalty


def _fitness_worker(args):
    """Wrapper for multiprocessing."""
    team, meta_teams, chart, max_restricted, format_ = args
    return compute_fitness(team, meta_teams, chart, max_restricted=max_restricted, format_=format_)


# ---------------------------------------------------------------------------
# Genetiske operatorer
# ---------------------------------------------------------------------------

def random_team(candidates: list[dict], size: int = 6, max_restricted: int = 0, format_: str = "vgc") -> list[dict]:
    """Lager tilfeldig lovlig lag med restricted-limit."""
    for _ in range(100):
        team = random.sample(candidates, min(size, len(candidates)))
        if is_legal_team(team, max_restricted=max_restricted, format_=format_):
            return team

    # Fallback: bygg manuelt hvis kandidatlisten har mange restricted.
    non_restricted = [c for c in candidates if not c.get("is_restricted")]
    restricted = [c for c in candidates if c.get("is_restricted")]

    team = []
    if max_restricted > 0 and restricted:
        team.extend(random.sample(restricted, min(max_restricted, len(restricted), size)))

    remaining_pool = [c for c in non_restricted if c["name"] not in {m["name"] for m in team}]
    team.extend(random.sample(remaining_pool, min(size - len(team), len(remaining_pool))))
    return team


def crossover(parent_a: list[dict], parent_b: list[dict], size: int = 6, max_restricted: int = 0, format_: str = "vgc") -> list[dict]:
    """
    Krysser to foreldrelag. Starter med tilfeldig subset fra A,
    fyller opp med unike Pokémon fra B.
    """
    cut = random.randint(2, size - 2)
    child = parent_a[:cut]
    seen = {m["name"] for m in child}

    for mon in parent_b:
        if mon["name"] not in seen:
            child.append(mon)
            seen.add(mon["name"])
        if len(child) == size:
            break

    # Hvis barnet bryter restricted-limit, fjern overskytende restricted.
    while not is_legal_team(child, max_restricted=max_restricted, format_=format_):
        restricted_indices = [i for i, m in enumerate(child) if m.get("is_restricted")]
        if not restricted_indices:
            break
        child.pop(random.choice(restricted_indices))

    return child


def mutate(
    team: list[dict],
    candidates: list[dict],
    mutation_rate: float = 0.2,
    max_restricted: int = 0,
    format_: str = "vgc",
) -> list[dict]:
    """
    Bytter ut én tilfeldig Pokémon med en kandidat som ikke allerede er på laget.
    Respekterer restricted-limit.
    """
    if random.random() > mutation_rate:
        return team

    team = list(team)
    idx = random.randint(0, len(team) - 1)
    team_names = {m["name"] for m in team}

    pool = []
    for c in candidates:
        if c["name"] in team_names:
            continue
        test_team = list(team)
        test_team[idx] = c
        if is_legal_team(test_team, max_restricted=max_restricted, format_=format_):
            pool.append(c)

    if pool:
        team[idx] = random.choice(pool)

    return team


def repair_team(team: list[dict], candidates: list[dict], size: int = 6, max_restricted: int = 0, format_: str = "vgc") -> list[dict]:
    """Sikrer riktig størrelse, unike Pokémon og restricted-limit."""
    fixed = []
    seen = set()

    for mon in team:
        if mon["name"] not in seen:
            fixed.append(mon)
            seen.add(mon["name"])
        if len(fixed) == size:
            break

    while not is_legal_team(fixed, max_restricted=max_restricted, format_=format_):
        restricted_indices = [i for i, m in enumerate(fixed) if m.get("is_restricted")]
        if not restricted_indices:
            break
        removed = fixed.pop(random.choice(restricted_indices))
        seen.remove(removed["name"])

    while len(fixed) < size:
        pool = [c for c in candidates if c["name"] not in seen]
        if not pool:
            break
        mon = random.choice(pool)
        test = fixed + [mon]
        if is_legal_team(test, max_restricted=max_restricted, format_=format_):
            fixed.append(mon)
            seen.add(mon["name"])

    return fixed


def tournament_select(population: list[Individual], k: int = 5) -> Individual:
    """Velger det beste individet fra k tilfeldige."""
    contestants = random.sample(population, min(k, len(population)))
    return max(contestants, key=lambda x: x.fitness)


def _init_fitness_worker(context: FitnessContext) -> None:
    global _FITNESS_CONTEXT
    _FITNESS_CONTEXT = context


def _team_from_ids(ids: tuple[int, ...], candidates: list[dict]) -> list[dict]:
    return [candidates[i] for i in ids]


def _is_legal_id_team(team: tuple[int, ...], candidates: list[dict], max_restricted: int = 0, format_: str = "vgc") -> bool:
    if len(set(team)) != len(team):
        return False
    return is_legal_team(_team_from_ids(team, candidates), max_restricted=max_restricted, format_=format_)


def _precompute_fitness_context(
    candidates: list[dict],
    meta_teams: list[list[dict]],
    chart: dict,
    max_restricted: int = 0,
    format_: str = "vgc",
) -> FitnessContext:
    name_to_id = {mon["name"]: i for i, mon in enumerate(candidates)}
    n = len(candidates)

    print("Precomputer matchup-matriser...")
    pair_scores = [[0.0 for _ in range(n)] for _ in range(n)]
    for i, own in enumerate(candidates):
        for j, opp in enumerate(candidates):
            pair_scores[i][j] = score_pokemon_vs_pokemon(own, opp, chart)

    pair_synergy = [[0.0 for _ in range(n)] for _ in range(n)]
    for i in range(n):
        pair_synergy[i][i] = 0.0
        for j in range(i + 1, n):
            score = pair_synergy_score([candidates[i], candidates[j]], chart)
            pair_synergy[i][j] = score
            pair_synergy[j][i] = score

    meta_ids = []
    for team in meta_teams:
        ids = tuple(name_to_id[m["name"]] for m in team if m["name"] in name_to_id)
        if ids:
            meta_ids.append(ids)

    return FitnessContext(
        candidates=candidates,
        meta_teams=meta_ids,
        chart=chart,
        pair_scores=pair_scores,
        pair_synergy=pair_synergy,
        max_restricted=max_restricted,
        format_=format_,
    )


def _combo_pair_synergy(ids: tuple[int, ...], context: FitnessContext) -> float:
    score = 0.0
    for a, b in combinations(ids, 2):
        score += context.pair_synergy[a][b]
    return score


def _score_bring_ids(
    own_ids: tuple[int, ...],
    opp_ids: tuple[int, ...],
    context: FitnessContext,
) -> float:
    own_team = _team_from_ids(own_ids, context.candidates)
    score = 0.0
    for own in own_ids:
        for opp in opp_ids:
            score += context.pair_scores[own][opp]

    score += _combo_pair_synergy(own_ids, context)
    score -= _combo_pair_synergy(opp_ids, context) * 0.65
    score += bring_role_balance_score(own_team)
    score -= shared_weakness_penalty(own_team, context.chart)
    score += stat_score(own_team)
    score += usage_score(own_team)
    return score


def _choose_best_bring_ids(
    team_ids: tuple[int, ...],
    opp_ids: tuple[int, ...],
    context: FitnessContext,
) -> dict:
    own_options = list(combinations(team_ids, min(4, len(team_ids))))
    opp_options = list(combinations(opp_ids, 4)) if len(opp_ids) >= 4 else [opp_ids]

    best = None
    all_scores = []
    for own_four in own_options:
        matchup_scores = [_score_bring_ids(own_four, opp_four, context) for opp_four in opp_options]
        avg_score = sum(matchup_scores) / len(matchup_scores)
        wins = sum(1 for score in matchup_scores if score > 0)
        result = {
            "selected": own_four,
            "score": avg_score,
            "wins": wins,
            "total_matchups": len(matchup_scores),
            "win_rate": wins / len(matchup_scores),
            "worst_matchup_score": min(matchup_scores),
        }
        all_scores.append(result)
        if best is None or (
            result["wins"],
            result["score"],
            result["worst_matchup_score"],
        ) > (
            best["wins"],
            best["score"],
            best["worst_matchup_score"],
        ):
            best = result

    return best or {"score": 0.0, "win_rate": 0.0, "selected": tuple()}


def _compute_fitness_ids(team_ids: tuple[int, ...], context: FitnessContext) -> float:
    if not team_ids:
        return 0.0
    if not _is_legal_id_team(team_ids, context.candidates, context.max_restricted, context.format_):
        return -1.0

    bring_scores = []
    for opp_ids in context.meta_teams:
        result = _choose_best_bring_ids(team_ids, opp_ids, context)
        normalized_score = _normalize_bring_score(result["score"])
        win_rate = result.get("win_rate", 0.0)
        bring_scores.append((normalized_score * 0.65) + (win_rate * 0.35))

    avg_bring_score = sum(bring_scores) / len(bring_scores) if bring_scores else 0.0
    team = _team_from_ids(team_ids, context.candidates)
    analysis = analyze_team(team, context.chart)
    coverage_bonus = analysis["coverage_score"] / 100 * 0.10
    crit_weakness_penalty = len(analysis["critical_weaknesses"]) * 0.04
    set_bonus = sum(mon.get("set_score", 0.0) for mon in team) / max(len(team), 1)
    role_bonus = team_role_score(team, max_restricted=context.max_restricted)
    return avg_bring_score + coverage_bonus + role_bonus + set_bonus - crit_weakness_penalty


def _fitness_worker_ids(team_ids: tuple[int, ...]) -> float:
    if _FITNESS_CONTEXT is None:
        raise RuntimeError("Fitness context is not initialized")
    return _compute_fitness_ids(team_ids, _FITNESS_CONTEXT)


def _random_team_ids(candidate_ids: list[int], candidates: list[dict], size: int = 6, max_restricted: int = 0, format_: str = "vgc") -> tuple[int, ...]:
    for _ in range(100):
        team = tuple(random.sample(candidate_ids, min(size, len(candidate_ids))))
        if _is_legal_id_team(team, candidates, max_restricted, format_):
            return team

    non_restricted = [idx for idx in candidate_ids if not candidates[idx].get("is_restricted")]
    restricted = [idx for idx in candidate_ids if candidates[idx].get("is_restricted")]
    team = []
    if max_restricted > 0 and restricted:
        team.extend(random.sample(restricted, min(max_restricted, len(restricted), size)))
    pool = [idx for idx in non_restricted if idx not in team]
    team.extend(random.sample(pool, min(size - len(team), len(pool))))
    return tuple(team)


def _repair_team_ids(
    team: tuple[int, ...] | list[int],
    candidate_ids: list[int],
    candidates: list[dict],
    size: int = 6,
    max_restricted: int = 0,
    format_: str = "vgc",
) -> tuple[int, ...]:
    fixed = []
    seen = set()
    for idx in team:
        if idx not in seen:
            fixed.append(idx)
            seen.add(idx)
        if len(fixed) == size:
            break

    while not _is_legal_id_team(tuple(fixed), candidates, max_restricted, format_):
        restricted_indices = [i for i, idx in enumerate(fixed) if candidates[idx].get("is_restricted")]
        if not restricted_indices:
            break
        removed = fixed.pop(random.choice(restricted_indices))
        seen.remove(removed)

    while len(fixed) < size:
        pool = [idx for idx in candidate_ids if idx not in seen]
        if not pool:
            break
        idx = random.choice(pool)
        test = tuple(fixed + [idx])
        if _is_legal_id_team(test, candidates, max_restricted, format_):
            fixed.append(idx)
            seen.add(idx)

    return tuple(fixed)


def _crossover_ids(parent_a: tuple[int, ...], parent_b: tuple[int, ...], size: int = 6) -> tuple[int, ...]:
    cut = random.randint(2, max(2, size - 2))
    child = list(parent_a[:cut])
    seen = set(child)
    for idx in parent_b:
        if idx not in seen:
            child.append(idx)
            seen.add(idx)
        if len(child) == size:
            break
    return tuple(child)


def _mutate_ids(
    team: tuple[int, ...],
    candidate_ids: list[int],
    candidates: list[dict],
    mutation_rate: float,
    max_restricted: int,
    format_: str = "vgc",
) -> tuple[int, ...]:
    if random.random() > mutation_rate:
        return team

    team_list = list(team)
    idx = random.randrange(len(team_list))
    current = set(team_list)
    pool = []
    for candidate_id in candidate_ids:
        if candidate_id in current:
            continue
        test = list(team_list)
        test[idx] = candidate_id
        if _is_legal_id_team(tuple(test), candidates, max_restricted, format_):
            pool.append(candidate_id)
    if pool:
        team_list[idx] = random.choice(pool)
    return tuple(team_list)


def _tournament_select_ids(population: list[IdIndividual], k: int = 5) -> IdIndividual:
    contestants = random.sample(population, min(k, len(population)))
    return max(contestants, key=lambda x: x.fitness)


def _select_diverse_elites(population: list[IdIndividual], count: int, min_diff: int = 2) -> list[IdIndividual]:
    selected = []
    for ind in population:
        if all(len(set(ind.team) ^ set(other.team)) >= min_diff for other in selected):
            selected.append(ind)
        if len(selected) == count:
            break
    if len(selected) < count:
        for ind in population:
            if ind not in selected:
                selected.append(ind)
            if len(selected) == count:
                break
    return selected


def _save_checkpoint(
    checkpoint_dir: str | None,
    generation: int,
    population: list[IdIndividual],
    candidates: list[dict],
    config: dict,
) -> None:
    if not checkpoint_dir:
        return
    path = Path(checkpoint_dir)
    path.mkdir(parents=True, exist_ok=True)
    payload = {
        "generation": generation,
        "saved_at": time.time(),
        "config": config,
        "candidate_names": [mon["name"] for mon in candidates],
        "population": [
            {
                "team": list(ind.team),
                "names": [candidates[idx]["name"] for idx in ind.team],
                "fitness": ind.fitness,
            }
            for ind in population
        ],
    }
    with open(path / f"checkpoint_gen_{generation:04}.json", "w") as f:
        json.dump(payload, f, indent=2)


def _load_checkpoint(path: str | None) -> dict | None:
    if not path:
        return None
    with open(path) as f:
        return json.load(f)


def _population_from_checkpoint(
    payload: dict,
    candidates: list[dict],
    candidate_ids: list[int],
    population_size: int,
    max_restricted: int,
    format_: str,
) -> list[IdIndividual]:
    name_to_id = {mon["name"]: i for i, mon in enumerate(candidates)}
    checkpoint_names = payload.get("candidate_names") or []
    same_order = checkpoint_names == [mon["name"] for mon in candidates]
    population = []

    for saved in payload.get("population", []):
        if same_order and saved.get("team"):
            team = tuple(int(idx) for idx in saved["team"])
        else:
            team = tuple(name_to_id[name] for name in saved.get("names", []) if name in name_to_id)

        team = _repair_team_ids(team, candidate_ids, candidates, max_restricted=max_restricted, format_=format_)
        if team and _is_legal_id_team(team, candidates, max_restricted, format_):
            population.append(IdIndividual(team=team, fitness=float(saved.get("fitness", 0.0))))
        if len(population) == population_size:
            break

    while len(population) < population_size:
        population.append(IdIndividual(
            team=_random_team_ids(candidate_ids, candidates, max_restricted=max_restricted, format_=format_)
        ))

    return population


def save_frozen_dataset(
    path: str,
    *,
    candidates: list[dict],
    meta_teams: list[list[dict]],
    chart: dict,
    config: dict,
) -> None:
    payload = {
        "version": 1,
        "saved_at": time.time(),
        "config": config,
        "candidate_names": [mon["name"] for mon in candidates],
        "candidates": candidates,
        "meta_team_names": [[mon["name"] for mon in team] for team in meta_teams],
        "meta_teams": meta_teams,
        "chart": chart,
    }
    frozen_path = Path(path)
    frozen_path.parent.mkdir(parents=True, exist_ok=True)
    with open(frozen_path, "w") as f:
        json.dump(payload, f, indent=2)


def load_frozen_dataset(path: str) -> tuple[list[dict], list[list[dict]], dict, dict]:
    with open(path) as f:
        payload = json.load(f)
    return (
        payload["candidates"],
        payload["meta_teams"],
        payload["chart"],
        payload.get("config", {}),
    )


# ---------------------------------------------------------------------------
# Hoved-loop: genetisk algoritme
# ---------------------------------------------------------------------------

def run_genetic_algorithm_legacy(
    candidates: list[dict],
    meta_teams: list[list[dict]],
    chart: dict,
    population_size: int = 100,
    generations: int = 50,
    mutation_rate: float = 0.2,
    elite_size: int = 10,
    n_workers: int = None,
    max_restricted: int = 0,
    format_: str = "vgc",
) -> list[Individual]:
    """
    Kjører den genetiske algoritmen og returnerer de beste lagene.
    """
    if n_workers is None:
        n_workers = mp.cpu_count()

    print(f"\nStarter genetisk algoritme")
    print(f"  Populasjon:      {population_size}")
    print(f"  Generasjoner:    {generations}")
    print(f"  CPU-kjerner:     {n_workers}")
    print(f"  Kandidater:      {len(candidates)}")
    print(f"  Meta-lag:        {len(meta_teams)}")
    print(f"  Max restricted:  {max_restricted}\n")

    # Initialiser tilfeldig populasjon
    population = [
        Individual(team=random_team(candidates, max_restricted=max_restricted, format_=format_))
        for _ in range(population_size)
    ]

    for gen in range(generations):
        # Beregn fitness parallelt
        with mp.Pool(n_workers) as pool:
            args = [(ind.team, meta_teams, chart, max_restricted, format_) for ind in population]
            fitness_scores = pool.map(_fitness_worker, args)

        for ind, score in zip(population, fitness_scores):
            ind.fitness = score

        population.sort(key=lambda x: x.fitness, reverse=True)
        best = population[0]

        roles = sorted({role for mon in best.team for role in mon.get("roles", [])})
        print(f"Gen {gen+1:3}/{generations} | "
              f"Best: {best.fitness:.4f} | "
              f"Avg: {sum(f for f in fitness_scores)/len(fitness_scores):.4f} | "
              f"Lag: {', '.join(m['name'] for m in best.team)} | "
              f"Roller: {', '.join(roles) if roles else 'ingen'}")

        # Elitisme — behold de beste uendret
        new_population = population[:elite_size]

        # Fyll opp med crossover + mutasjon
        while len(new_population) < population_size:
            parent_a = tournament_select(population)
            parent_b = tournament_select(population)
            child_team = crossover(parent_a.team, parent_b.team, max_restricted=max_restricted, format_=format_)
            child_team = repair_team(child_team, candidates, max_restricted=max_restricted, format_=format_)
            child_team = mutate(
                child_team,
                candidates,
                mutation_rate,
                max_restricted=max_restricted,
                format_=format_,
            )
            child_team = repair_team(child_team, candidates, max_restricted=max_restricted, format_=format_)
            new_population.append(Individual(team=child_team))

        population = new_population

    # Siste fitness-beregning
    with mp.Pool(n_workers) as pool:
        args = [(ind.team, meta_teams, chart, max_restricted, format_) for ind in population]
        fitness_scores = pool.map(_fitness_worker, args)

    for ind, score in zip(population, fitness_scores):
        ind.fitness = score

    population.sort(key=lambda x: x.fitness, reverse=True)

    return population[:10]


# ---------------------------------------------------------------------------
# Bygg meta-lag (motstandere fitness måles mot)
# ---------------------------------------------------------------------------

def run_genetic_algorithm(
    candidates: list[dict],
    meta_teams: list[list[dict]],
    chart: dict,
    population_size: int = 100,
    generations: int = 50,
    mutation_rate: float = 0.2,
    elite_size: int = 10,
    n_workers: int = None,
    max_restricted: int = 0,
    checkpoint_dir: str = None,
    checkpoint_every: int = 0,
    diversity_min_diff: int = 2,
    seed: int = None,
    format_: str = "vgc",
    resume_checkpoint: str = None,
    dataset_path: str = None,
) -> list[Individual]:
    """
    HPC-vennlig genetisk algoritme.

    Internt brukes tuple[int, ...], precomputede matchup-matriser, én worker-pool
    og diversity-aware elitisme.
    """
    if seed is not None:
        random.seed(seed)
    if n_workers is None:
        n_workers = mp.cpu_count()

    print(f"\nStarter genetisk algoritme")
    print(f"  Populasjon:      {population_size}")
    print(f"  Generasjoner:    {generations}")
    print(f"  CPU-kjerner:     {n_workers}")
    print(f"  Kandidater:      {len(candidates)}")
    print(f"  Meta-lag:        {len(meta_teams)}")
    print(f"  Max restricted:  {max_restricted}")
    print(f"  Checkpoints:     {checkpoint_dir or 'av'}")
    print(f"  Resume:          {resume_checkpoint or 'av'}")
    print(f"  Diversity diff:  {diversity_min_diff}\n")

    legal_candidates = [c for c in candidates if not validate_team([c], format_, max_restricted=max_restricted)]
    if not legal_candidates:
        raise ValueError(f"Ingen legale kandidater for {format_}")
    if len(legal_candidates) < len(candidates):
        print(f"  Legalitet: filtrerte bort {len(candidates) - len(legal_candidates)} ulovlige kandidater")
    candidates = legal_candidates

    context = _precompute_fitness_context(candidates, meta_teams, chart, max_restricted=max_restricted, format_=format_)
    candidate_ids = list(range(len(candidates)))
    checkpoint = _load_checkpoint(resume_checkpoint)
    start_generation = int(checkpoint.get("generation", 0)) if checkpoint else 0
    if checkpoint:
        population = _population_from_checkpoint(
            checkpoint,
            candidates,
            candidate_ids,
            population_size,
            max_restricted,
            format_,
        )
        print(f"  Gjenopptar fra generasjon {start_generation} med {len(population)} individer")
    else:
        population = [
            IdIndividual(team=_random_team_ids(candidate_ids, candidates, max_restricted=max_restricted, format_=format_))
            for _ in range(population_size)
        ]
    config = {
        "population_size": population_size,
        "generations": generations,
        "mutation_rate": mutation_rate,
        "elite_size": elite_size,
        "max_restricted": max_restricted,
        "format": format_,
        "dataset_path": dataset_path,
        "seed": seed,
    }

    use_pool = bool(n_workers and n_workers > 1)
    pool = mp.Pool(n_workers, initializer=_init_fitness_worker, initargs=(context,)) if use_pool else None
    if not use_pool:
        _init_fitness_worker(context)

    try:
        for gen in range(start_generation, generations):
            teams = [ind.team for ind in population]
            fitness_scores = pool.map(_fitness_worker_ids, teams) if pool else [_fitness_worker_ids(team) for team in teams]

            for ind, score in zip(population, fitness_scores):
                ind.fitness = score

            population.sort(key=lambda x: x.fitness, reverse=True)
            best = population[0]
            best_team = _team_from_ids(best.team, candidates)
            roles = sorted({role for mon in best_team for role in mon.get("roles", [])})
            print(f"Gen {gen+1:3}/{generations} | "
                  f"Best: {best.fitness:.4f} | "
                  f"Avg: {sum(fitness_scores)/len(fitness_scores):.4f} | "
                  f"Lag: {', '.join(m['name'] for m in best_team)} | "
                  f"Roller: {', '.join(roles) if roles else 'ingen'}")

            if checkpoint_every and (gen + 1) % checkpoint_every == 0:
                _save_checkpoint(checkpoint_dir, gen + 1, population, candidates, config)

            new_population = _select_diverse_elites(
                population,
                min(elite_size, len(population)),
                min_diff=diversity_min_diff,
            )

            while len(new_population) < population_size:
                parent_a = _tournament_select_ids(population)
                parent_b = _tournament_select_ids(population)
                child_team = _crossover_ids(parent_a.team, parent_b.team)
                child_team = _repair_team_ids(child_team, candidate_ids, candidates, max_restricted=max_restricted, format_=format_)
                child_team = _mutate_ids(child_team, candidate_ids, candidates, mutation_rate, max_restricted, format_)
                child_team = _repair_team_ids(child_team, candidate_ids, candidates, max_restricted=max_restricted, format_=format_)
                new_population.append(IdIndividual(team=child_team))

            population = new_population

        teams = [ind.team for ind in population]
        fitness_scores = pool.map(_fitness_worker_ids, teams) if pool else [_fitness_worker_ids(team) for team in teams]
    finally:
        if pool:
            pool.close()
            pool.join()

    for ind, score in zip(population, fitness_scores):
        ind.fitness = score

    population.sort(key=lambda x: x.fitness, reverse=True)
    diverse_top = _select_diverse_elites(population, min(10, len(population)), min_diff=diversity_min_diff)
    _save_checkpoint(checkpoint_dir, generations, population, candidates, config)

    return [
        Individual(team=_team_from_ids(ind.team, candidates), fitness=ind.fitness)
        for ind in diverse_top
    ]


def build_meta_teams(
    candidates: list[dict],
    n_teams: int = 50,
    team_size: int = 6,
    max_restricted: int = 0,
    format_: str = "vgc",
) -> list[list[dict]]:
    """
    Lager n_teams tilfeldige meta-lag fra de mest brukte kandidatene.
    Brukes som "motstandere" i fitness-funksjonen.
    """
    meta = []
    weights = [c.get("usage_percent", 1.0) + 0.1 for c in candidates]

    attempts = 0
    while len(meta) < n_teams and attempts < n_teams * 30:
        attempts += 1

        team = random.choices(candidates, weights=weights, k=team_size * 3)

        # Fjern duplikater
        seen = set()
        unique = []
        for mon in team:
            if mon["name"] not in seen:
                unique.append(mon)
                seen.add(mon["name"])
            if len(unique) == team_size:
                break

        if len(unique) == team_size and is_legal_team(unique, max_restricted=max_restricted, format_=format_):
            meta.append(unique)

    return meta


def print_team_roles(team: list[dict]) -> None:
    """Printer lagroller."""
    print("   Roller:")
    for mon in team:
        roles = ", ".join(mon.get("roles", [])) or "-"
        restricted = " [R]" if mon.get("is_restricted") else ""
        print(f"     {mon['name']:20} {roles}{restricted}")


def build_optimizer_dataset(
    format_: str,
    top_n: int,
    meta_team_count: int,
    max_restricted: int,
) -> tuple[list[dict], list[list[dict]], dict]:
    print(f"Henter kandidater for {format_.upper()}...")
    smogon_list = get_smogon_usage(format_, top_n=top_n)

    candidates = []
    for entry in smogon_list:
        try:
            profile = get_full_profile(entry["name"], entry)
            profile = optimize_pokemon_set(profile, format_=format_)
            profile = add_vgc_roles(profile)
            candidates.append(profile)
        except Exception as e:
            print(f"  Hopper over {entry['name']}: {e}")

    candidates = annotate_candidates(candidates)

    restricted_count = sum(1 for c in candidates if c.get("is_restricted"))
    speed_control_count = sum(
        1 for c in candidates
        if c.get("is_tailwind_setter") or c.get("is_trick_room_setter")
    )

    print(f"Kandidater lastet: {len(candidates)}")
    print(f"  Restricted-kandidater: {restricted_count}")
    print(f"  Speed-control-kandidater: {speed_control_count}")

    print(f"Laster type-chart...")
    chart = get_type_chart()

    print(f"Bygger {meta_team_count} meta-motstanderlag...")
    meta_teams = build_meta_teams(
        candidates,
        n_teams=meta_team_count,
        max_restricted=max_restricted,
        format_=format_,
    )
    return candidates, meta_teams, chart


# ---------------------------------------------------------------------------
# CLI-entry
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pokémon genetisk team-optimizer")
    parser.add_argument("--format", default="vgc")
    parser.add_argument("--top-n", type=int, default=80,
                        help="Antall Smogon-kandidater å vurdere")
    parser.add_argument("--population", type=int, default=100)
    parser.add_argument("--generations", type=int, default=50)
    parser.add_argument("--mutation-rate", type=float, default=0.2)
    parser.add_argument("--meta-teams", type=int, default=50,
                        help="Antall motstanderlag å måle fitness mot")
    parser.add_argument("--workers", type=int, default=None,
                        help="CPU-kjerner (default: alle)")
    parser.add_argument("--max-restricted", type=int, default=0,
                        help="Maks antall Restricted Legendaries på laget. Bruk 1 eller 2 for restricted-regler.")
    parser.add_argument("--seed", type=int, default=None,
                        help="Random seed for reproduserbare HPC-kjoringer")
    parser.add_argument("--checkpoint-dir", default=None,
                        help="Mappe for checkpoints, f.eks. runs/job_$SLURM_JOB_ID")
    parser.add_argument("--checkpoint-every", type=int, default=0,
                        help="Lagre checkpoint hver N generasjon (0 = av)")
    parser.add_argument("--diversity-min-diff", type=int, default=2,
                        help="Minimum symmetrisk forskjell mellom elite-lag")
    parser.add_argument("--export-dir", default=None,
                        help="Eksporter topp-lag som Pokemon Showdown-filer i denne mappen")
    parser.add_argument("--freeze-dataset", default=None,
                        help="Lagre kandidater, meta-lag og type-chart til en frozen JSON-fil")
    parser.add_argument("--dataset", default=None,
                        help="Last frozen dataset JSON i stedet for å hente/generere data")
    parser.add_argument("--build-dataset-only", action="store_true",
                        help="Bygg og lagre frozen dataset, men ikke kjør optimalisering")
    parser.add_argument("--resume-checkpoint", default=None,
                        help="Fortsett fra checkpoint_gen_XXXX.json")
    parser.add_argument("--no-ai", action="store_true",
                        help="Hopp over Claude/Ollama-analyse av beste lag")
    args = parser.parse_args()

    if args.build_dataset_only and not args.freeze_dataset:
        parser.error("--build-dataset-only krever --freeze-dataset")

    if args.seed is not None:
        random.seed(args.seed)

    if args.dataset:
        candidates, meta_teams, chart, dataset_config = load_frozen_dataset(args.dataset)
        print(f"Lastet frozen dataset: {args.dataset}")
        print(f"  Kandidater: {len(candidates)} | Meta-lag: {len(meta_teams)}")
        if dataset_config:
            print(f"  Dataset-format: {dataset_config.get('format', 'ukjent')}")
    else:
        candidates, meta_teams, chart = build_optimizer_dataset(
            args.format,
            args.top_n,
            args.meta_teams,
            args.max_restricted,
        )

    if args.freeze_dataset:
        save_frozen_dataset(
            args.freeze_dataset,
            candidates=candidates,
            meta_teams=meta_teams,
            chart=chart,
            config={
                "format": args.format,
                "top_n": args.top_n,
                "meta_teams": args.meta_teams,
                "max_restricted": args.max_restricted,
                "seed": args.seed,
            },
        )
        print(f"Frozen dataset lagret: {args.freeze_dataset}")
        if args.build_dataset_only:
            print("Avslutter etter dataset-bygging (--build-dataset-only)")
            raise SystemExit(0)

    top_teams = run_genetic_algorithm(
        candidates=candidates,
        meta_teams=meta_teams,
        chart=chart,
        population_size=args.population,
        generations=args.generations,
        mutation_rate=args.mutation_rate,
        n_workers=args.workers,
        max_restricted=args.max_restricted,
        checkpoint_dir=args.checkpoint_dir,
        checkpoint_every=args.checkpoint_every,
        diversity_min_diff=args.diversity_min_diff,
        seed=args.seed,
        format_=args.format,
        resume_checkpoint=args.resume_checkpoint,
        dataset_path=args.dataset or args.freeze_dataset,
    )

    print("\n" + "=" * 55)
    print("  TOPP 3 LAG")
    print("=" * 55)
    for i, ind in enumerate(top_teams[:3], 1):
        names = ", ".join(m["name"] for m in ind.team)
        print(f"\n#{i} Fitness: {ind.fitness:.4f}")
        print(f"   {names}")
        print_team_roles(ind.team)
        if args.export_dir:
            export_path = Path(args.export_dir)
            export_path.mkdir(parents=True, exist_ok=True)
            filename = export_path / f"team_{i}_fitness_{ind.fitness:.4f}.txt"
            with open(filename, "w") as f:
                f.write(export_showdown_team(ind.team))
            print(f"   Eksportert: {filename}")

        # Vis anbefalt bring-4 mot første meta-lag som eksempel
        if meta_teams:
            bring = choose_best_bring4(ind.team, meta_teams[0], chart)
            bring_names = ", ".join(m["name"] for m in bring["selected"])
            print(f"   Eksempel bring-4: {bring_names} | score={bring['score']}")

    if not args.no_ai:
        # Send beste laget til Claude/Ollama for analyse
        from builder import format_team_for_llm
        from llm import analyze_team_with_claude

        best = top_teams[0]
        analysis = analyze_team(best.team, chart)
        result = {
            "format": args.format.upper(),
            "team": best.team,
            "analysis": analysis,
            "role_warnings": [],
        }
        team_text = format_team_for_llm(result)

        print("\n" + "=" * 55)
        print("  KI-ANALYSE AV BESTE LAG")
        print("=" * 55)
        print(analyze_team_with_claude(team_text, args.format.upper()))
    else:
        print("\n[!] KI-analyse hoppet over (--no-ai)")
