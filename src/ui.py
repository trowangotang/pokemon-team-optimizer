"""
Small local web UI for the Pokemon team builder.

Run:
    python src/ui.py
Then open:
    http://127.0.0.1:8765
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from analyzer import analyze_team
from builder import assign_role, build_team
from fetcher import SMOGON_FORMAT_MAP, get_full_profile, get_type_chart
from legality import validate_team
from set_optimizer import optimize_spread
from showdown_io import export_showdown_team, merge_showdown_set, parse_showdown_team
from strategy import STRATEGIES, annotate_strategy_tags, explain_strategy, infer_strategy, strategy_candidate_score


HTML = r"""<!doctype html>
<html lang="no">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>PTB Team Builder</title>
  <style>
    :root {
      --bg: #f6f7f9;
      --panel: #ffffff;
      --text: #141922;
      --muted: #5c6676;
      --line: #d9dee7;
      --accent: #0f766e;
      --accent-strong: #115e59;
      --bad: #b91c1c;
      --warn: #a16207;
      --good: #047857;
      --chip: #eef2f7;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font: 14px/1.45 system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }
    header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 16px;
      padding: 18px 24px;
      border-bottom: 1px solid var(--line);
      background: var(--panel);
      position: sticky;
      top: 0;
      z-index: 2;
    }
    h1 {
      font-size: 20px;
      margin: 0;
      letter-spacing: 0;
    }
    main {
      display: grid;
      grid-template-columns: minmax(300px, 380px) minmax(0, 1fr);
      gap: 18px;
      padding: 18px;
      max-width: 1480px;
      margin: 0 auto;
    }
    section, aside {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      min-width: 0;
    }
    aside { padding: 16px; align-self: start; }
    .workspace { padding: 16px; }
    .row { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
    label {
      display: grid;
      gap: 6px;
      color: var(--muted);
      font-size: 12px;
      font-weight: 650;
      text-transform: uppercase;
    }
    input, select, textarea {
      width: 100%;
      border: 1px solid var(--line);
      border-radius: 6px;
      background: #fff;
      color: var(--text);
      padding: 9px 10px;
      font: inherit;
      min-height: 38px;
    }
    textarea {
      min-height: 220px;
      resize: vertical;
      font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
      font-size: 12px;
    }
    button {
      border: 0;
      border-radius: 6px;
      background: var(--accent);
      color: white;
      min-height: 38px;
      padding: 0 14px;
      font-weight: 700;
      cursor: pointer;
    }
    button:hover { background: var(--accent-strong); }
    button.secondary {
      background: #e8edf3;
      color: var(--text);
    }
    button.secondary:hover { background: #dce3ec; }
    .tabs {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 6px;
      margin: 14px 0;
      padding: 4px;
      background: #edf1f5;
      border-radius: 8px;
    }
    .tabs button {
      background: transparent;
      color: var(--muted);
    }
    .tabs button.active {
      background: white;
      color: var(--text);
      box-shadow: 0 1px 2px rgba(15, 23, 42, .08);
    }
    .panel { display: none; }
    .panel.active { display: grid; gap: 12px; }
    .actions { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 4px; }
    .status {
      min-height: 22px;
      color: var(--muted);
      font-size: 13px;
      margin-top: 10px;
      white-space: pre-wrap;
    }
    .summary {
      display: grid;
      grid-template-columns: repeat(4, minmax(120px, 1fr));
      gap: 10px;
      margin-bottom: 14px;
    }
    .metric {
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 10px 12px;
      background: #fbfcfe;
    }
    .metric b {
      display: block;
      font-size: 20px;
      line-height: 1.1;
    }
    .metric span { color: var(--muted); font-size: 12px; }
    .team {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 10px;
    }
    .mon {
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 12px;
      background: #fff;
      min-height: 190px;
    }
    .mon h3 {
      margin: 0 0 8px;
      font-size: 16px;
      text-transform: capitalize;
    }
    .chips { display: flex; flex-wrap: wrap; gap: 5px; margin: 8px 0; }
    .chip {
      background: var(--chip);
      border-radius: 999px;
      padding: 3px 8px;
      font-size: 12px;
      color: #263244;
    }
    .moves {
      margin: 8px 0 0;
      padding-left: 18px;
    }
    .moves li { margin: 2px 0; }
    .grid2 {
      display: grid;
      grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
      gap: 12px;
      margin-top: 14px;
    }
    .box {
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 12px;
      background: #fbfcfe;
      min-width: 0;
    }
    .box h2 {
      margin: 0 0 8px;
      font-size: 15px;
    }
    .warnings {
      color: var(--warn);
      margin: 0;
      padding-left: 18px;
    }
    .warnings.bad { color: var(--bad); }
    pre {
      white-space: pre-wrap;
      overflow: auto;
      background: #111827;
      color: #e5e7eb;
      border-radius: 8px;
      padding: 12px;
      min-height: 260px;
      max-height: 520px;
      font-size: 12px;
    }
    .empty {
      color: var(--muted);
      border: 1px dashed var(--line);
      border-radius: 8px;
      padding: 28px;
      text-align: center;
      background: #fbfcfe;
    }
    @media (max-width: 900px) {
      main { grid-template-columns: 1fr; padding: 12px; }
      header { padding: 14px; align-items: flex-start; flex-direction: column; }
      .summary, .grid2, .row { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <header>
    <h1>PTB Team Builder</h1>
    <div id="headerStatus" class="status"></div>
  </header>
  <main>
    <aside>
      <div class="tabs">
        <button id="buildTab" class="active" onclick="showTab('build')">Bygg</button>
        <button id="importTab" onclick="showTab('import')">Importer</button>
      </div>

      <div id="buildPanel" class="panel active">
        <div class="row">
          <label>Format
            <select id="format">
              <option value="vgc">VGC</option>
              <option value="ou">OU</option>
              <option value="ubers">Ubers</option>
              <option value="uu">UU</option>
              <option value="ru">RU</option>
              <option value="nu">NU</option>
            </select>
          </label>
          <label>Top N
            <input id="topN" type="number" min="10" max="40" value="24">
          </label>
        </div>
        <label>Strategi
          <select id="strategy"></select>
        </label>
        <label>Required
          <input id="required" placeholder="incineroar, flutter-mane">
        </label>
        <label>Banned
          <input id="banned" placeholder="miraidon, koraidon">
        </label>
        <div class="actions">
          <button onclick="buildTeam()">Bygg lag</button>
          <button class="secondary" onclick="clearResult()">Nullstill</button>
        </div>
        <div id="buildStatus" class="status"></div>
      </div>

      <div id="importPanel" class="panel">
        <label>Showdown team
          <textarea id="showdownInput" placeholder="Flutter Mane @ Booster Energy&#10;Ability: Protosynthesis&#10;EVs: 252 SpA / 4 SpD / 252 Spe&#10;Timid Nature&#10;- Moonblast"></textarea>
        </label>
        <div class="actions">
          <button onclick="importTeam()">Analyser import</button>
          <button class="secondary" onclick="document.getElementById('showdownInput').value=''">Tøm</button>
        </div>
        <div id="importStatus" class="status"></div>
      </div>
    </aside>

    <section class="workspace">
      <div id="result" class="empty">Ingen lag lastet ennå.</div>
    </section>
  </main>

  <script>
    const strategies = __STRATEGIES__;
    const strategySelect = document.getElementById("strategy");
    strategySelect.innerHTML = '<option value="">Auto</option>' + Object.entries(strategies)
      .map(([key, value]) => `<option value="${key}">${value.label}</option>`)
      .join("");

    function showTab(name) {
      document.getElementById("buildTab").classList.toggle("active", name === "build");
      document.getElementById("importTab").classList.toggle("active", name === "import");
      document.getElementById("buildPanel").classList.toggle("active", name === "build");
      document.getElementById("importPanel").classList.toggle("active", name === "import");
    }

    function splitList(value) {
      return value.split(",").map(v => v.trim()).filter(Boolean);
    }

    async function postJson(path, payload) {
      const response = await fetch(path, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify(payload)
      });
      const data = await response.json();
      if (!response.ok || data.error) throw new Error(data.error || "Ukjent feil");
      return data;
    }

    async function buildTeam() {
      setStatus("Bygger lag. Dette kan ta litt tid første gang data caches.", "buildStatus");
      try {
        const data = await postJson("/api/build", {
          format: document.getElementById("format").value,
          top_n: Number(document.getElementById("topN").value || 60),
          strategy: document.getElementById("strategy").value || null,
          required: splitList(document.getElementById("required").value),
          banned: splitList(document.getElementById("banned").value)
        });
        renderResult(data);
        setStatus("Lag bygget.", "buildStatus");
      } catch (err) {
        setStatus(err.message, "buildStatus");
      }
    }

    async function importTeam() {
      setStatus("Analyserer import.", "importStatus");
      try {
        const data = await postJson("/api/import", {
          format: document.getElementById("format").value,
          showdown: document.getElementById("showdownInput").value
        });
        renderResult(data);
        setStatus("Import analysert.", "importStatus");
      } catch (err) {
        setStatus(err.message, "importStatus");
      }
    }

    function setStatus(message, id = "headerStatus") {
      document.getElementById(id).textContent = message || "";
    }

    function clearResult() {
      document.getElementById("result").className = "empty";
      document.getElementById("result").textContent = "Ingen lag lastet ennå.";
      setStatus("", "buildStatus");
      setStatus("", "importStatus");
    }

    function title(value) {
      return String(value || "").replaceAll("-", " ").replace(/\b\w/g, c => c.toUpperCase());
    }

    function chips(values) {
      return (values || []).map(v => `<span class="chip">${title(v)}</span>`).join("");
    }

    function renderResult(data) {
      const team = data.team || [];
      const analysis = data.analysis || {};
      const legal = data.legality_warnings || [];
      const roleWarnings = data.role_warnings || [];
      const result = document.getElementById("result");
      result.className = "";
      result.innerHTML = `
        <div class="summary">
          <div class="metric"><b>${data.format || "-"}</b><span>Format</span></div>
          <div class="metric"><b>${analysis.team_score ?? "-"}</b><span>Team score</span></div>
          <div class="metric"><b>${analysis.coverage_score ?? "-"}%</b><span>Dekning</span></div>
          <div class="metric"><b>${team.length}</b><span>Pokemon</span></div>
        </div>
        ${renderStrategy(data.strategy_report)}
        <div class="team">${team.map(renderMon).join("")}</div>
        <div class="grid2">
          <div class="box">
            <h2>Analyse</h2>
            <div class="chips">${chips(analysis.offensive_coverage)}</div>
            ${renderMap("Kritiske svakheter", analysis.critical_weaknesses)}
            ${renderList("Udekte typer", analysis.uncovered_types)}
          </div>
          <div class="box">
            <h2>Varsler</h2>
            ${renderWarnings(legal, "bad")}
            ${renderWarnings(roleWarnings, "")}
            ${(!legal.length && !roleWarnings.length) ? '<p style="color: var(--good)">Ingen varsler.</p>' : ''}
          </div>
        </div>
        <div class="grid2">
          <div class="box">
            <h2>Showdown eksport</h2>
            <pre>${escapeHtml(data.showdown || "")}</pre>
          </div>
          <div class="box">
            <h2>Logg</h2>
            <pre>${escapeHtml(data.log || "")}</pre>
          </div>
        </div>
      `;
    }

    function renderStrategy(lines) {
      if (!lines || !lines.length) return "";
      return `<div class="box" style="margin-bottom:14px"><h2>Strategi</h2><ul>${lines.map(line => `<li>${escapeHtml(line)}</li>`).join("")}</ul></div>`;
    }

    function renderMon(mon) {
      const stats = mon.stats || {};
      const moves = mon.optimized_moves || mon.recommended_moves || [];
      return `
        <article class="mon">
          <h3>${title(mon.name)}</h3>
          <div class="chips">${chips(mon.types)}${mon.is_restricted ? '<span class="chip">Restricted</span>' : ''}</div>
          <div><b>Item:</b> ${title(mon.recommended_item || "") || "-"}</div>
          <div><b>Nature:</b> ${title(mon.optimized_nature || mon.recommended_nature || "") || "-"}</div>
          <div><b>EVs:</b> ${escapeHtml(mon.optimized_evs_text || "-")}</div>
          <div><b>Stats:</b> HP ${stats.hp || 0} / Atk ${stats.attack || 0} / Def ${stats.defense || 0} / SpA ${stats["special-attack"] || 0} / SpD ${stats["special-defense"] || 0} / Spe ${stats.speed || 0}</div>
          <ul class="moves">${moves.slice(0, 4).map(move => `<li>${title(move)}</li>`).join("")}</ul>
        </article>
      `;
    }

    function renderWarnings(values, cls) {
      if (!values || !values.length) return "";
      return `<ul class="warnings ${cls}">${values.map(v => `<li>${escapeHtml(v)}</li>`).join("")}</ul>`;
    }

    function renderList(titleText, values) {
      if (!values || !values.length) return "";
      return `<p><b>${titleText}:</b> ${values.map(title).join(", ")}</p>`;
    }

    function renderMap(titleText, obj) {
      if (!obj || !Object.keys(obj).length) return "";
      return `<p><b>${titleText}:</b> ${Object.entries(obj).map(([k, v]) => `${title(k)} (${v})`).join(", ")}</p>`;
    }

    function escapeHtml(value) {
      return String(value ?? "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;")
        .replaceAll("'", "&#039;");
    }
  </script>
</body>
</html>
"""


def _capture(func, *args, **kwargs) -> tuple[dict, str]:
    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        result = func(*args, **kwargs)
    return result, buffer.getvalue()


CACHE_DIRS = [Path("data/cache"), Path("src/data/cache")]


def _load_cached_json(cache_name: str) -> dict | None:
    for cache_dir in CACHE_DIRS:
        path = cache_dir / f"{cache_name}.json"
        if path.exists():
            with open(path) as f:
                return json.load(f)
    return None


def _top_weighted_options(counter: dict, limit: int = 8) -> list[dict]:
    return [
        {"name": str(name).lower().replace(" ", "-"), "weight": weight}
        for name, weight in sorted((counter or {}).items(), key=lambda item: item[1], reverse=True)[:limit]
    ]


def _cached_smogon_usage(format_: str, top_n: int) -> list[dict]:
    fmt = SMOGON_FORMAT_MAP.get(format_.lower(), f"gen9{format_.lower()}")
    matches = []
    for cache_dir in CACHE_DIRS:
        matches.extend(cache_dir.glob(f"smogon_usage_{fmt}_*.json"))
    if not matches:
        raise ValueError(f"Mangler cached Smogon-data for {format_}. Kjor CLI-en eller optimizer en gang for aa fylle cache.")

    with open(sorted(matches)[0]) as f:
        cached = json.load(f)

    sorted_mons = sorted(cached.get("data", {}).items(), key=lambda item: item[1].get("usage", 0), reverse=True)
    results = []
    for name, info in sorted_mons[:top_n]:
        moves = _top_weighted_options(info.get("Moves", {}), limit=12)
        items = _top_weighted_options(info.get("Items", {}), limit=8)
        abilities = _top_weighted_options(info.get("Abilities", {}), limit=5)
        natures = _top_weighted_options(info.get("Natures", {}), limit=5)
        results.append({
            "name": name.lower().replace(" ", "-"),
            "usage_percent": round(info.get("usage", 0) * 100, 2),
            "tier": info.get("tier", info.get("Tier", "")),
            "smogon_tier": info.get("tier", info.get("Tier", "")),
            "move_options": moves,
            "item_options": items,
            "ability_options": abilities,
            "nature_options": natures,
            "spread_options": _top_weighted_options(info.get("Spreads", {}), limit=5),
            "top_moves": [move["name"] for move in moves[:4]],
            "top_item": items[0]["name"] if items else "Unknown",
            "top_ability": abilities[0]["name"] if abilities else "Unknown",
            "top_nature": natures[0]["name"] if natures else "Unknown",
        })
    return results


def _cached_full_profile(name: str, smogon_entry: dict) -> dict | None:
    normalized = name.lower().strip().replace(" ", "-")
    raw = _load_cached_json(f"pokemon_{normalized}")
    if not raw:
        return None

    types = [entry["type"]["name"] for entry in raw["types"]]
    stats = {entry["stat"]["name"]: entry["base_stat"] for entry in raw["stats"]}
    moves = [entry["move"]["name"] for entry in raw["moves"]]
    recommended_moves = smogon_entry.get("top_moves", [])
    profile = {
        "name": raw["name"],
        "id": raw["id"],
        "types": types,
        "stats": stats,
        "moves": moves,
        "base_stat_total": sum(stats.values()),
        "usage_percent": smogon_entry.get("usage_percent", 0),
        "recommended_moves": recommended_moves,
        "recommended_item": smogon_entry.get("top_item", ""),
        "recommended_ability": smogon_entry.get("top_ability", ""),
        "recommended_nature": smogon_entry.get("top_nature", ""),
        "move_options": smogon_entry.get("move_options", []),
        "item_options": smogon_entry.get("item_options", []),
        "ability_options": smogon_entry.get("ability_options", []),
        "nature_options": smogon_entry.get("nature_options", []),
        "spread_options": smogon_entry.get("spread_options", []),
        "tier": smogon_entry.get("tier", ""),
        "smogon_tier": smogon_entry.get("smogon_tier", smogon_entry.get("tier", "")),
        "is_restricted": normalized in {
            "mewtwo", "lugia", "ho-oh", "kyogre", "groudon", "rayquaza",
            "dialga", "palkia", "giratina-origin", "reshiram", "zekrom",
            "xerneas", "yveltal", "zacian", "zamazenta", "koraidon", "miraidon",
            "calyrex-ice", "calyrex-shadow", "terapagos",
        },
    }
    return profile


def build_team_cached(
    format_: str = "vgc",
    top_n: int = 24,
    team_size: int = 6,
    banned: list[str] | None = None,
    required: list[str] | None = None,
    strategy: str | None = None,
) -> dict:
    banned = [name.lower().replace(" ", "-") for name in (banned or [])]
    required = [name.lower().replace(" ", "-") for name in (required or [])]
    smogon_list = _cached_smogon_usage(format_, top_n=top_n)
    max_restricted = 2 if format_.lower().startswith("vgc") else None

    candidates = []
    skipped = []
    for entry in smogon_list:
        name = entry["name"]
        if name in banned:
            continue
        profile = _cached_full_profile(name, entry)
        if not profile:
            skipped.append(name)
            continue
        profile["optimized_moves"] = profile.get("recommended_moves", [])[:4]
        profile["optimized_move_types"] = profile.get("types", [])
        spread = optimize_spread(profile, format_=format_)
        profile["optimized_spread"] = spread
        profile["optimized_evs"] = spread["evs"]
        profile["optimized_evs_text"] = spread["ev_line"]
        profile["optimized_nature"] = spread["nature"]
        profile["recommended_nature"] = spread["nature"]
        profile["set_score"] = 0.0
        profile = annotate_strategy_tags(profile)
        profile["role"] = assign_role(profile)
        candidates.append(profile)

    if len(candidates) < team_size:
        raise ValueError(
            f"Kun {len(candidates)} cached kandidater funnet. Senk team size/top N eller kjor CLI for aa fylle cache."
        )

    chart = get_type_chart()
    rejected = []

    pre_team = []
    remaining_candidates = []
    for mon in candidates:
        if mon["name"] in required:
            pre_team.append(mon)
        else:
            remaining_candidates.append(mon)

    strategy_name = strategy or infer_strategy(remaining_candidates, format_, required_team=pre_team)
    if strategy_name not in STRATEGIES:
        strategy_name = "balance"

    ranked = sorted(
        remaining_candidates,
        key=lambda mon: (
            strategy_candidate_score(mon, pre_team, strategy_name),
            mon.get("usage_percent", 0.0),
            mon.get("base_stat_total", 0),
        ),
        reverse=True,
    )
    final_team = (pre_team + ranked)[:team_size]
    analysis = analyze_team(final_team, chart)
    legality_warnings = validate_team(final_team, format_, max_restricted=max_restricted)
    role_warnings = []
    if skipped:
        role_warnings.append(f"Hoppet over {len(skipped)} kandidater som ikke finnes i lokal cache")
    if rejected:
        role_warnings.append(f"Filtrerte bort {len(rejected)} ulovlige kandidater")
    return {
        "format": format_.upper(),
        "team": final_team,
        "analysis": analysis,
        "role_warnings": role_warnings,
        "legality_warnings": legality_warnings,
        "strategy": strategy_name,
        "strategy_report": explain_strategy(final_team, strategy_name),
    }


def _compact_team(team: list[dict]) -> list[dict]:
    fields = {
        "name", "types", "stats", "base_stat_total", "usage_percent",
        "recommended_item", "recommended_ability", "recommended_nature",
        "recommended_moves", "optimized_moves", "optimized_move_types",
        "optimized_nature", "optimized_evs_text", "strategy_tags",
        "role", "is_restricted",
    }
    return [{key: mon.get(key) for key in fields if key in mon} for mon in team]


def _build_payload(result: dict, log: str = "") -> dict:
    team = result["team"]
    return {
        "format": result.get("format", ""),
        "team": _compact_team(team),
        "analysis": result.get("analysis", {}),
        "role_warnings": result.get("role_warnings", []),
        "legality_warnings": result.get("legality_warnings", []),
        "strategy_report": result.get("strategy_report", []),
        "showdown": export_showdown_team(team),
        "log": log,
    }


def _import_showdown_team(format_: str, text: str) -> dict:
    imported_sets = parse_showdown_team(text)
    if not imported_sets:
        raise ValueError("Fant ingen Pokemon i Showdown-teksten")

    chart = get_type_chart()
    team = []
    for imported in imported_sets:
        profile = get_full_profile(imported["name"])
        team.append(merge_showdown_set(profile, imported))

    return {
        "format": format_.upper(),
        "team": team,
        "analysis": analyze_team(team, chart),
        "role_warnings": [],
        "legality_warnings": validate_team(team, format_),
        "strategy_report": ["Strategi: importert Showdown-lag"],
    }


class UiHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path != "/":
            self._send_json({"error": "Ikke funnet"}, status=404)
            return
        strategy_labels = {key: {"label": value["label"]} for key, value in STRATEGIES.items()}
        html = HTML.replace("__STRATEGIES__", json.dumps(strategy_labels))
        self._send(html.encode("utf-8"), "text/html; charset=utf-8")

    def do_POST(self) -> None:
        try:
            body = self.rfile.read(int(self.headers.get("Content-Length", "0") or 0))
            payload = json.loads(body.decode("utf-8") or "{}")
            path = urlparse(self.path).path
            if path == "/api/build":
                result, log = _capture(
                    build_team_cached,
                    format_=payload.get("format", "vgc"),
                    top_n=max(10, min(int(payload.get("top_n") or 24), 40)),
                    banned=payload.get("banned") or [],
                    required=payload.get("required") or [],
                    strategy=payload.get("strategy") or None,
                )
                self._send_json(_build_payload(result, log))
            elif path == "/api/import":
                result, log = _capture(
                    _import_showdown_team,
                    payload.get("format", "vgc"),
                    payload.get("showdown", ""),
                )
                self._send_json(_build_payload(result, log))
            else:
                self._send_json({"error": "Ikke funnet"}, status=404)
        except Exception as exc:
            self._send_json({"error": str(exc)}, status=500)

    def log_message(self, format: str, *args) -> None:
        return

    def _send_json(self, payload: dict, status: int = 200) -> None:
        self._send(json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8", status)

    def _send(self, body: bytes, content_type: str, status: int = 200) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    parser = argparse.ArgumentParser(description="PTB local web UI")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), UiHandler)
    print(f"PTB UI kjører på http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
