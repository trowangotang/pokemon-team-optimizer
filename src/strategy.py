"""
Strategy-aware teambuilding.

This layer chooses a broad game plan first, then scores candidates by how well
they advance that plan. Type coverage still matters, but it is no longer the
primary reason a Pokemon is selected.
"""

from __future__ import annotations

from analyzer import analyze_team


WEATHER_ABILITIES = {
    "rain": {"drizzle"},
    "sun": {"drought", "orichalcum-pulse"},
    "sand": {"sand-stream"},
    "snow": {"snow-warning"},
}

WEATHER_MOVES = {
    "rain": {"rain-dance"},
    "sun": {"sunny-day"},
    "sand": {"sandstorm"},
    "snow": {"snowscape", "snow-scape", "hail"},
}

RAIN_ABUSERS = {"swift-swim", "rain-dish", "dry-skin"}
SUN_ABUSERS = {"chlorophyll", "solar-power", "protosynthesis"}
SAND_ABUSERS = {"sand-rush", "sand-force", "sand-veil"}
SNOW_ABUSERS = {"slush-rush", "ice-body"}

SPEED_CONTROL = {"tailwind", "trick-room", "icy-wind", "electroweb", "thunder-wave"}
TRICK_ROOM = {"trick-room"}
REDIRECTION = {"follow-me", "rage-powder"}
PROTECT = {"protect", "detect", "wide-guard", "quick-guard"}
PIVOT = {"u-turn", "volt-switch", "parting-shot", "flip-turn", "chilly-reception"}
HAZARDS = {"stealth-rock", "spikes", "toxic-spikes", "sticky-web"}
REMOVAL = {"rapid-spin", "defog", "mortal-spin", "tidy-up"}
SETUP = {"swords-dance", "nasty-plot", "calm-mind", "dragon-dance", "bulk-up", "iron-defense"}
DISRUPTION = {"taunt", "encore", "will-o-wisp", "spore", "snarl", "knock-off"}


STRATEGIES = {
    "vgc_tailwind_offense": {
        "label": "VGC Tailwind offense",
        "required": {"speed_control": 1, "protect": 2, "offense": 2},
        "preferred": {"tailwind", "fast_offense", "spread", "pivot", "disruption"},
    },
    "vgc_trick_room": {
        "label": "VGC Trick Room",
        "required": {"trick_room": 1, "slow_abuser": 2, "protect": 2},
        "preferred": {"redirection", "bulky", "slow_abuser", "disruption"},
    },
    "vgc_rain": {
        "label": "VGC rain offense",
        "required": {"rain_setter": 1, "rain_abuser": 1, "protect": 2},
        "preferred": {"water_pressure", "tailwind", "fast_offense", "pivot"},
    },
    "balance": {
        "label": "Balanced core",
        "required": {"offense": 2, "bulky": 1, "speed_control": 1},
        "preferred": {"pivot", "removal", "disruption", "setup"},
    },
    "bulky_offense": {
        "label": "Bulky offense",
        "required": {"offense": 2, "bulky": 2},
        "preferred": {"pivot", "setup", "disruption", "priority"},
    },
    "hazard_stack": {
        "label": "Hazard stack pressure",
        "required": {"hazard": 1, "offense": 2, "removal": 1},
        "preferred": {"pivot", "disruption", "bulky", "fast_offense"},
    },
    "rain": {
        "label": "Rain offense",
        "required": {"rain_setter": 1, "rain_abuser": 1, "offense": 2},
        "preferred": {"water_pressure", "pivot", "fast_offense", "removal"},
    },
    "sun": {
        "label": "Sun offense",
        "required": {"sun_setter": 1, "sun_abuser": 1, "offense": 2},
        "preferred": {"fire_pressure", "grass_pressure", "fast_offense", "setup"},
    },
}


def norm(value: str) -> str:
    return str(value or "").lower().strip().replace(" ", "-")


def moves(mon: dict) -> set[str]:
    return {norm(move) for move in (mon.get("optimized_moves") or mon.get("recommended_moves") or [])}


def ability(mon: dict) -> str:
    return norm(mon.get("recommended_ability", ""))


def item(mon: dict) -> str:
    return norm(mon.get("recommended_item", ""))


def stat(mon: dict, name: str) -> int:
    return int(mon.get("stats", {}).get(name, 0))


def tags_for(mon: dict) -> set[str]:
    mon_moves = moves(mon)
    mon_ability = ability(mon)
    types = set(mon.get("types", []))
    atk = stat(mon, "attack")
    spa = stat(mon, "special-attack")
    speed = stat(mon, "speed")
    bulk = stat(mon, "hp") + stat(mon, "defense") + stat(mon, "special-defense")
    move_types = set(mon.get("optimized_move_types") or mon.get("recommended_move_types") or types)

    tags = set()
    if atk >= 105 or spa >= 105:
        tags.add("offense")
    if speed >= 100:
        tags.add("fast_offense")
    if speed <= 60 and (atk >= 90 or spa >= 90):
        tags.add("slow_abuser")
    if bulk >= 280:
        tags.add("bulky")
    if mon_moves & SPEED_CONTROL:
        tags.add("speed_control")
    if mon_moves & TRICK_ROOM:
        tags.add("trick_room")
    if mon_moves & REDIRECTION:
        tags.add("redirection")
    if mon_moves & PROTECT:
        tags.add("protect")
    if mon_moves & PIVOT:
        tags.add("pivot")
    if mon_moves & HAZARDS:
        tags.add("hazard")
    if mon_moves & REMOVAL:
        tags.add("removal")
    if mon_moves & SETUP:
        tags.add("setup")
    if mon_moves & DISRUPTION:
        tags.add("disruption")
    if mon_moves & {"fake-out", "sucker-punch", "extreme-speed", "bullet-punch", "aqua-jet", "grassy-glide"}:
        tags.add("priority")
    if mon_moves & {"rock-slide", "heat-wave", "dazzling-gleam", "hyper-voice", "icy-wind", "snarl", "electroweb"}:
        tags.add("spread")

    for weather, abilities in WEATHER_ABILITIES.items():
        if mon_ability in abilities:
            tags.add(f"{weather}_setter")
    for weather, weather_moves in WEATHER_MOVES.items():
        if mon_moves & weather_moves:
            tags.add(f"{weather}_setter")

    if mon_ability in RAIN_ABUSERS or "water" in types and speed >= 80:
        tags.add("rain_abuser")
    if mon_ability in SUN_ABUSERS or ("fire" in types and (atk >= 100 or spa >= 100)):
        tags.add("sun_abuser")
    if mon_ability in SAND_ABUSERS:
        tags.add("sand_abuser")
    if mon_ability in SNOW_ABUSERS:
        tags.add("snow_abuser")

    if "water" in move_types:
        tags.add("water_pressure")
    if "fire" in move_types:
        tags.add("fire_pressure")
    if "grass" in move_types:
        tags.add("grass_pressure")

    return tags


def annotate_strategy_tags(mon: dict) -> dict:
    tagged = dict(mon)
    tagged["strategy_tags"] = sorted(tags_for(tagged))
    return tagged


def strategy_progress(team: list[dict]) -> dict[str, int]:
    progress: dict[str, int] = {}
    for mon in team:
        for tag in mon.get("strategy_tags") or tags_for(mon):
            progress[tag] = progress.get(tag, 0) + 1
    return progress


def strategy_completion(team: list[dict], strategy_name: str) -> float:
    strategy = STRATEGIES[strategy_name]
    progress = strategy_progress(team)
    required = strategy["required"]
    if not required:
        return 1.0
    score = 0.0
    for tag, needed in required.items():
        score += min(progress.get(tag, 0), needed) / needed
    return score / len(required)


def strategy_candidate_score(mon: dict, team: list[dict], strategy_name: str) -> float:
    strategy = STRATEGIES[strategy_name]
    tags = set(mon.get("strategy_tags") or tags_for(mon))
    progress = strategy_progress(team)

    score = 0.0
    for tag, needed in strategy["required"].items():
        if tag in tags and progress.get(tag, 0) < needed:
            score += 8.0
        elif tag in tags:
            score += 1.5

    preferred = set(strategy["preferred"])
    score += len(tags & preferred) * 2.0

    if team:
        existing_tags = set(progress)
        if "speed_control" in existing_tags and tags & {"offense", "fast_offense", "slow_abuser"}:
            score += 1.5
        if "redirection" in existing_tags and tags & {"setup", "offense", "slow_abuser"}:
            score += 1.4
        if "pivot" in existing_tags and tags & {"offense", "hazard", "disruption"}:
            score += 0.8
        if {"rain_setter", "rain_abuser"} <= (existing_tags | tags):
            score += 1.2
        if {"sun_setter", "sun_abuser"} <= (existing_tags | tags):
            score += 1.2

    return score


def infer_strategy(candidates: list[dict], format_: str, required_team: list[dict] | None = None) -> str:
    required_team = required_team or []
    pool = required_team + candidates[:30]
    counts = strategy_progress(pool)
    fmt = format_.lower()

    if fmt.startswith("vgc"):
        options = ["vgc_rain", "vgc_trick_room", "vgc_tailwind_offense", "balance"]
    else:
        options = ["rain", "sun", "hazard_stack", "bulky_offense", "balance"]

    best_name = options[-1]
    best_score = -1.0
    for name in options:
        strategy = STRATEGIES[name]
        required_score = sum(min(counts.get(tag, 0), needed) / needed for tag, needed in strategy["required"].items())
        preferred_score = sum(min(counts.get(tag, 0), 3) for tag in strategy["preferred"]) * 0.12
        required_bonus = strategy_completion(required_team, name) * 2.5 if required_team else 0.0
        score = required_score + preferred_score + required_bonus
        if score > best_score:
            best_name = name
            best_score = score
    return best_name


def build_team_strategy_greedy(
    candidates: list[dict],
    chart: dict,
    size: int = 6,
    strategy_name: str = "balance",
    pre_team: list[dict] | None = None,
) -> list[dict]:
    team = list(pre_team or [])
    remaining = [annotate_strategy_tags(c) for c in candidates if c.get("name") not in {m.get("name") for m in team}]

    while len(team) < size and remaining:
        best_mon = None
        best_score = -float("inf")

        current_analysis = analyze_team(team, chart) if team else None
        current_coverage = set(current_analysis["offensive_coverage"]) if current_analysis else set()
        current_weaknesses = sum(current_analysis["critical_weaknesses"].values()) if current_analysis else 0

        for mon in remaining:
            trial_team = team + [mon]
            trial = analyze_team(trial_team, chart)
            new_coverage = len(set(trial["offensive_coverage"]) - current_coverage)
            new_weaknesses = sum(trial["critical_weaknesses"].values()) - current_weaknesses
            completion_gain = strategy_completion(trial_team, strategy_name) - strategy_completion(team, strategy_name)

            score = 0.0
            score += strategy_candidate_score(mon, team, strategy_name)
            score += completion_gain * 14.0
            score += new_coverage * 0.9
            score -= new_weaknesses * 2.2
            score += mon.get("set_score", 0.0) * 4.0
            score += mon.get("usage_percent", 0.0) * 0.04

            if score > best_score:
                best_score = score
                best_mon = mon

        if best_mon is None:
            break

        team.append(best_mon)
        remaining.remove(best_mon)
        tags = ", ".join(best_mon.get("strategy_tags", [])[:4]) or "-"
        print(f"  Valgte: {best_mon['name']:20} strategy={best_score:.1f} tags={tags}")

    return team


def explain_strategy(team: list[dict], strategy_name: str) -> list[str]:
    strategy = STRATEGIES[strategy_name]
    progress = strategy_progress(team)
    lines = [f"Strategi: {strategy['label']}"]
    for tag, needed in strategy["required"].items():
        lines.append(f"  {tag}: {progress.get(tag, 0)}/{needed}")
    preferred_hits = sorted(set(progress) & set(strategy["preferred"]))
    if preferred_hits:
        lines.append(f"  Stotteroller: {', '.join(preferred_hits)}")
    return lines
