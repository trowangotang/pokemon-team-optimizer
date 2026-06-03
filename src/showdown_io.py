"""
Pokemon Showdown import/export helpers.

The parser keeps Showdown-specific set fields under ``showdown`` while copying
the practical parts (item, ability, nature, moves) onto the profile shape used
by the rest of the project.
"""

from __future__ import annotations


def _norm(value: str) -> str:
    return str(value or "").strip().lower().replace(" ", "-")


def _display_name(name: str) -> str:
    return str(name or "").replace("-", " ").title()


def parse_showdown_team(text: str) -> list[dict]:
    team = []
    current: dict | None = None

    def finish_current() -> None:
        if current and current.get("name"):
            moves = current["showdown"].get("moves", [])
            current["recommended_moves"] = moves
            current["optimized_moves"] = moves
            current["recommended_item"] = current["showdown"].get("item", "")
            current["recommended_ability"] = current["showdown"].get("ability", "")
            current["recommended_nature"] = current["showdown"].get("nature", "")
            team.append(current)

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            finish_current()
            current = None
            continue

        if current is None:
            name_part, item = _parse_header(line)
            current = {
                "name": _norm(name_part),
                "showdown_name": name_part.strip(),
                "showdown": {
                    "item": item,
                    "ability": "",
                    "tera_type": "",
                    "evs": "",
                    "ivs": "",
                    "nature": "",
                    "moves": [],
                    "raw_header": line,
                },
            }
            continue

        lower = line.lower()
        if lower.startswith("ability:"):
            current["showdown"]["ability"] = line.split(":", 1)[1].strip()
        elif lower.startswith("tera type:"):
            current["showdown"]["tera_type"] = line.split(":", 1)[1].strip()
        elif lower.startswith("evs:"):
            current["showdown"]["evs"] = line.split(":", 1)[1].strip()
        elif lower.startswith("ivs:"):
            current["showdown"]["ivs"] = line.split(":", 1)[1].strip()
        elif lower.endswith(" nature"):
            current["showdown"]["nature"] = line[: -len(" nature")].strip()
        elif line.startswith("-"):
            move = line[1:].strip()
            if move:
                current["showdown"]["moves"].append(_norm(move))

    finish_current()
    return team


def _parse_header(line: str) -> tuple[str, str]:
    if " @ " not in line:
        return line, ""
    name, item = line.split(" @ ", 1)
    return name.strip(), _norm(item)


def merge_showdown_set(profile: dict, showdown_set: dict) -> dict:
    merged = dict(profile)
    merged["showdown"] = showdown_set.get("showdown", {})
    merged["showdown_name"] = showdown_set.get("showdown_name") or profile.get("name", "")

    moves = showdown_set.get("recommended_moves") or showdown_set.get("optimized_moves") or []
    if moves:
        merged["recommended_moves"] = moves
        merged["optimized_moves"] = moves
    if showdown_set.get("recommended_item"):
        merged["recommended_item"] = showdown_set["recommended_item"]
    if showdown_set.get("recommended_ability"):
        merged["recommended_ability"] = showdown_set["recommended_ability"]
    if showdown_set.get("recommended_nature"):
        merged["recommended_nature"] = showdown_set["recommended_nature"]
        merged["optimized_nature"] = showdown_set["recommended_nature"]
    if merged.get("showdown", {}).get("evs"):
        merged["optimized_evs_text"] = merged["showdown"]["evs"]
    return merged


def export_showdown_team(team: list[dict]) -> str:
    blocks = []
    for mon in team:
        name = mon.get("showdown_name") or _display_name(mon.get("name", "unknown"))
        item = _norm(mon.get("recommended_item", ""))
        header = f"{name} @ {_display_name(item)}" if item and item not in {"unknown", "nothing"} else name
        lines = [header]

        ability = mon.get("recommended_ability", "")
        if ability and _norm(ability) != "unknown":
            lines.append(f"Ability: {_display_name(ability)}")

        showdown = mon.get("showdown", {})
        if showdown.get("tera_type"):
            lines.append(f"Tera Type: {showdown['tera_type']}")
        evs = mon.get("optimized_evs_text") or showdown.get("evs")
        if evs:
            lines.append(f"EVs: {evs}")

        nature = mon.get("optimized_nature") or mon.get("recommended_nature") or showdown.get("nature", "")
        if nature and _norm(nature) != "unknown":
            lines.append(f"{_display_name(nature)} Nature")

        if showdown.get("ivs"):
            lines.append(f"IVs: {showdown['ivs']}")

        moves = mon.get("optimized_moves") or mon.get("recommended_moves") or []
        for move in moves[:4]:
            lines.append(f"- {_display_name(move)}")

        blocks.append("\n".join(lines))

    return "\n\n".join(blocks).strip() + "\n"
