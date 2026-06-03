import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from bring_selector import choose_best_bring4, score_pokemon_vs_pokemon
from fetcher import _pokemon_api_name
from legality import is_legal_team, validate_team
from optimizer import load_frozen_dataset, run_genetic_algorithm, save_frozen_dataset
from set_optimizer import optimize_pokemon_set
from showdown_io import export_showdown_team, parse_showdown_team
from strategy import annotate_strategy_tags, build_team_strategy_greedy, strategy_completion


TYPE_CHART = {
    "normal": {
        "double_damage_to": [],
        "half_damage_to": ["rock", "steel"],
        "no_damage_to": ["ghost"],
    },
    "fire": {
        "double_damage_to": ["grass", "ice", "bug", "steel"],
        "half_damage_to": ["fire", "water", "rock", "dragon"],
        "no_damage_to": [],
    },
    "water": {
        "double_damage_to": ["fire", "ground", "rock"],
        "half_damage_to": ["water", "grass", "dragon"],
        "no_damage_to": [],
    },
    "grass": {
        "double_damage_to": ["water", "ground", "rock"],
        "half_damage_to": ["fire", "grass", "poison", "flying", "bug", "dragon", "steel"],
        "no_damage_to": [],
    },
    "electric": {
        "double_damage_to": ["water", "flying"],
        "half_damage_to": ["electric", "grass", "dragon"],
        "no_damage_to": ["ground"],
    },
    "ground": {
        "double_damage_to": ["fire", "electric", "poison", "rock", "steel"],
        "half_damage_to": ["grass", "bug"],
        "no_damage_to": ["flying"],
    },
    "rock": {
        "double_damage_to": ["fire", "ice", "flying", "bug"],
        "half_damage_to": ["fighting", "ground", "steel"],
        "no_damage_to": [],
    },
    "fighting": {
        "double_damage_to": ["normal", "ice", "rock", "dark", "steel"],
        "half_damage_to": ["poison", "flying", "psychic", "bug", "fairy"],
        "no_damage_to": ["ghost"],
    },
    "dark": {
        "double_damage_to": ["psychic", "ghost"],
        "half_damage_to": ["fighting", "dark", "fairy"],
        "no_damage_to": [],
    },
    "ghost": {
        "double_damage_to": ["psychic", "ghost"],
        "half_damage_to": ["dark"],
        "no_damage_to": ["normal"],
    },
    "fairy": {
        "double_damage_to": ["fighting", "dragon", "dark"],
        "half_damage_to": ["fire", "poison", "steel"],
        "no_damage_to": [],
    },
    "flying": {
        "double_damage_to": ["grass", "fighting", "bug"],
        "half_damage_to": ["electric", "rock", "steel"],
        "no_damage_to": [],
    },
    "ice": {
        "double_damage_to": ["grass", "ground", "flying", "dragon"],
        "half_damage_to": ["fire", "water", "ice", "steel"],
        "no_damage_to": [],
    },
    "steel": {
        "double_damage_to": ["ice", "rock", "fairy"],
        "half_damage_to": ["fire", "water", "electric", "steel"],
        "no_damage_to": [],
    },
}


def mon(name, types, stats, moves, item="", ability=""):
    return {
        "name": name,
        "types": types,
        "stats": stats,
        "base_stat_total": sum(stats.values()),
        "recommended_moves": moves,
        "optimized_moves": moves,
        "recommended_item": item,
        "recommended_ability": ability,
        "usage_percent": 10,
    }


def main():
    assert _pokemon_api_name("basculegion") == "basculegion-male"

    incineroar = mon(
        "incineroar",
        ["fire", "dark"],
        {"hp": 95, "attack": 115, "defense": 90, "special-attack": 80, "special-defense": 90, "speed": 60},
        ["fake-out", "flare-blitz", "parting-shot", "knock-off"],
        "sitrusberry",
        "intimidate",
    )
    flutter = mon(
        "flutter-mane",
        ["ghost", "fairy"],
        {"hp": 55, "attack": 55, "defense": 55, "special-attack": 135, "special-defense": 135, "speed": 135},
        ["moonblast", "shadow-ball", "dazzling-gleam", "protect"],
        "boosterenergy",
        "protosynthesis",
    )
    amoonguss = mon(
        "amoonguss",
        ["grass"],
        {"hp": 114, "attack": 85, "defense": 70, "special-attack": 85, "special-defense": 80, "speed": 30},
        ["spore", "rage-powder", "protect", "grass-knot"],
        "safetygoggles",
        "regenerator",
    )
    great_tusk = mon(
        "great-tusk",
        ["ground", "fighting"],
        {"hp": 115, "attack": 131, "defense": 131, "special-attack": 53, "special-defense": 53, "speed": 87},
        ["headlong-rush", "close-combat", "rapid-spin", "stealth-rock"],
        "clearamulet",
        "protosynthesis",
    )
    pelipper = mon(
        "pelipper",
        ["water", "flying"],
        {"hp": 60, "attack": 50, "defense": 100, "special-attack": 95, "special-defense": 70, "speed": 65},
        ["tailwind", "hydro-pump", "hurricane", "protect"],
        "focussash",
        "drizzle",
    )
    arcanine = mon(
        "arcanine",
        ["fire"],
        {"hp": 90, "attack": 110, "defense": 80, "special-attack": 100, "special-defense": 80, "speed": 95},
        ["flare-blitz", "will-o-wisp", "snarl", "protect"],
        "sitrusberry",
        "intimidate",
    )
    ludicolo = mon(
        "ludicolo",
        ["water", "grass"],
        {"hp": 80, "attack": 70, "defense": 70, "special-attack": 100, "special-defense": 100, "speed": 70},
        ["hydro-pump", "grass-knot", "fake-out", "protect"],
        "lifeorb",
        "swift-swim",
    )

    sample = {
        **great_tusk,
        "move_options": [
            {"name": "headlong-rush", "weight": 100},
            {"name": "close-combat", "weight": 90},
            {"name": "rapid-spin", "weight": 70},
            {"name": "stealth-rock", "weight": 40},
        ],
        "item_options": [
            {"name": "boosterenergy", "weight": 100},
            {"name": "leftovers", "weight": 50},
        ],
        "spread_options": [
            {"name": "Jolly:0/252/4/0/0/252", "weight": 100},
            {"name": "Impish:252/0/252/0/4/0", "weight": 35},
        ],
    }
    optimized = optimize_pokemon_set(sample, format_="ou")
    assert optimized["recommended_item"] == "boosterenergy"
    assert len(optimized["optimized_moves"]) == 4
    assert optimized["optimized_nature"] == "jolly"
    assert optimized["optimized_evs"]["attack"] == 252
    assert optimized["optimized_evs_text"] == "252 Atk / 4 Def / 252 Spe"

    overloaded = optimize_pokemon_set(
        {
            **sample,
            "spread_options": [{"name": "Jolly:252/252/252/0/0/252", "weight": 100}],
        },
        format_="ou",
    )
    assert sum(overloaded["optimized_evs"].values()) <= 510
    assert max(overloaded["optimized_evs"].values()) <= 252

    duplicate_species = [flutter, {**flutter, "recommended_item": "focussash"}]
    assert not is_legal_team(duplicate_species, "vgc")
    assert any("species clause" in warning for warning in validate_team(duplicate_species, "vgc"))

    duplicate_items = [flutter, {**incineroar, "recommended_item": "boosterenergy"}]
    assert not is_legal_team(duplicate_items, "vgc")
    assert any("item clause" in warning for warning in validate_team(duplicate_items, "vgc"))

    restricted = {**flutter, "name": "kyogre", "is_restricted": True, "recommended_item": "mysticwater"}
    assert not is_legal_team([restricted, incineroar, amoonguss, great_tusk, pelipper, ludicolo], "vgc")
    assert is_legal_team([restricted, incineroar, amoonguss, great_tusk, pelipper, ludicolo], "vgc", max_restricted=1)

    showdown_text = export_showdown_team([flutter, incineroar])
    parsed = parse_showdown_team(showdown_text)
    assert parsed[0]["name"] == "flutter-mane"
    assert parsed[0]["recommended_item"] == "boosterenergy"
    assert "moonblast" in parsed[0]["recommended_moves"]
    optimized_showdown_text = export_showdown_team([optimized])
    assert "EVs: 252 Atk / 4 Def / 252 Spe" in optimized_showdown_text
    assert "Jolly Nature" in optimized_showdown_text

    assert score_pokemon_vs_pokemon(flutter, great_tusk, TYPE_CHART) > 0

    team = [incineroar, flutter, amoonguss, great_tusk, pelipper, ludicolo]
    opp = [great_tusk, pelipper, arcanine, amoonguss]
    result = choose_best_bring4(team, opp, TYPE_CHART)
    assert len(result["selected"]) == 4
    assert result["total_matchups"] == 1
    assert "score" in result

    rain_team = build_team_strategy_greedy(
        [annotate_strategy_tags(m) for m in team],
        TYPE_CHART,
        size=4,
        strategy_name="vgc_rain",
    )
    rain_names = {m["name"] for m in rain_team}
    assert "pelipper" in rain_names
    assert strategy_completion(rain_team, "vgc_rain") >= 0.75

    with tempfile.TemporaryDirectory() as tmp:
        dataset_path = Path(tmp) / "frozen.json"
        checkpoint_dir = Path(tmp) / "checkpoints"
        save_frozen_dataset(
            str(dataset_path),
            candidates=team,
            meta_teams=[opp],
            chart=TYPE_CHART,
            config={"format": "vgc", "seed": 7},
        )
        frozen_candidates, frozen_meta, frozen_chart, frozen_config = load_frozen_dataset(str(dataset_path))
        assert frozen_config["format"] == "vgc"
        assert len(frozen_candidates) == len(team)
        assert len(frozen_meta) == 1

        top = run_genetic_algorithm(
            candidates=frozen_candidates,
            meta_teams=frozen_meta,
            chart=frozen_chart,
            population_size=6,
            generations=1,
            mutation_rate=0.2,
            elite_size=2,
            n_workers=1,
            max_restricted=0,
            checkpoint_dir=str(checkpoint_dir),
            checkpoint_every=1,
            seed=7,
            dataset_path=str(dataset_path),
        )
        assert len(top) > 0
        assert len(top[0].team) == 6

        resumed = run_genetic_algorithm(
            candidates=frozen_candidates,
            meta_teams=frozen_meta,
            chart=frozen_chart,
            population_size=6,
            generations=2,
            mutation_rate=0.2,
            elite_size=2,
            n_workers=1,
            max_restricted=0,
            checkpoint_dir=str(checkpoint_dir),
            checkpoint_every=1,
            seed=7,
            resume_checkpoint=str(checkpoint_dir / "checkpoint_gen_0001.json"),
            dataset_path=str(dataset_path),
        )
        assert len(resumed) > 0
        assert (checkpoint_dir / "checkpoint_gen_0002.json").exists()
    print("runtime smoke ok")


if __name__ == "__main__":
    main()
