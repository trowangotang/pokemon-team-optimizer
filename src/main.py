import argparse

from analyzer import print_team_report
from builder import build_team, format_team_for_llm
from fetcher import get_full_profile, get_type_chart
from legality import validate_team
from llm import analyze_team_with_claude
from showdown_io import export_showdown_team, merge_showdown_set, parse_showdown_team


def main() -> None:
    parser = argparse.ArgumentParser(description="Pokemon competitive team builder")
    parser.add_argument("--format", default="ou", help="Format: ou, uu, ru, nu, vgc, ubers")
    parser.add_argument("--banned", nargs="*", default=[], help="Pokemon to exclude")
    parser.add_argument("--required", nargs="*", default=[], help="Pokemon that must be included")
    parser.add_argument("--top-n", type=int, default=60, help="Number of Smogon candidates to evaluate")
    parser.add_argument("--import-team", default=None, help="Import and analyze a Pokemon Showdown team file")
    parser.add_argument("--export-team", default=None, help="Write the final team to a Pokemon Showdown text file")
    parser.add_argument(
        "--strategy",
        default=None,
        help="Strategy/archetype to build around: balance, bulky_offense, hazard_stack, rain, sun, vgc_tailwind_offense, vgc_trick_room, vgc_rain",
    )
    parser.add_argument(
        "--no-ai",
        action="store_true",
        help="Skip Ollama analysis",
    )
    args = parser.parse_args()

    if args.import_team:
        with open(args.import_team) as f:
            imported_sets = parse_showdown_team(f.read())
        chart = get_type_chart()
        team = []
        for imported in imported_sets:
            profile = get_full_profile(imported["name"])
            team.append(merge_showdown_set(profile, imported))
        from analyzer import analyze_team

        result = {
            "format": args.format.upper(),
            "team": team,
            "analysis": analyze_team(team, chart),
            "role_warnings": [],
            "legality_warnings": validate_team(team, args.format),
            "strategy_report": ["Strategi: importert Showdown-lag"],
        }
    else:
        result = build_team(
            format_=args.format,
            top_n=args.top_n,
            banned=args.banned,
            required=args.required,
            strategy=args.strategy,
        )

    print_team_report(result["analysis"])

    if result.get("strategy_report"):
        print("\nSTRATEGI:")
        for line in result["strategy_report"]:
            print(f"  {line}")

    if result["role_warnings"]:
        print("\nROLE WARNINGS:")
        for warning in result["role_warnings"]:
            print(f"  - {warning}")

    if result.get("legality_warnings"):
        print("\nLEGALITY WARNINGS:")
        for warning in result["legality_warnings"]:
            print(f"  - {warning}")

    if args.export_team:
        with open(args.export_team, "w") as f:
            f.write(export_showdown_team(result["team"]))
        print(f"\n[+] Exported Showdown team to {args.export_team}")

    if args.no_ai:
        print("\n[!] AI analysis skipped (--no-ai)")
        return

    team_text = format_team_for_llm(result)

    print("\n" + "=" * 55)
    print("  AI ANALYSIS")
    print("=" * 55)
    analysis = analyze_team_with_claude(team_text, args.format.upper())
    print(analysis)


if __name__ == "__main__":
    main()
