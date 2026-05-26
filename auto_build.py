"""
auto_build.py — Onyx Baseball daily build orchestrator

Reads data/ JSON files produced by fetch_data.py, runs model.py,
injects results into shell.html, writes index.html.

Usage:
    python3 auto_build.py
"""

import json, re, datetime
from pathlib import Path
from model import project_player, apply_game_diversity, PARK_HR_FACTOR

DATA  = Path("data")
BASE  = Path(__file__).parent
SHELL = BASE / "shell.html"
OUT   = BASE / "index.html"

# ── Park config (home team → park name, roof bool) ────────────────────────────
TEAM_PARK = {
    "PIT": ("PNC Park",                False),
    "TOR": ("Rogers Centre",           True),
    "DET": ("Comerica Park",           False),
    "BAL": ("Camden Yards",            False),
    "MIN": ("Target Field",            False),
    "BOS": ("Fenway Park",             False),
    "TB":  ("Tropicana Field",         True),
    "NYY": ("Yankee Stadium",          False),
    "CLE": ("Progressive Field",       False),
    "PHI": ("Citizens Bank Park",      False),
    "NYM": ("Citi Field",              False),
    "MIA": ("loanDepot Park",          True),
    "STL": ("Busch Stadium",           False),
    "CIN": ("Great American Ball Park",False),
    "LAD": ("Dodger Stadium",          False),
    "MIL": ("American Family Field",   True),
    "SEA": ("T-Mobile Park",           False),
    "KC":  ("Kauffman Stadium",        False),
    "HOU": ("Minute Maid Park",        True),
    "CHC": ("Wrigley Field",           False),
    "CWS": ("Guaranteed Rate Field",   False),
    "SF":  ("Oracle Park",             False),
    "COL": ("Coors Field",             False),
    "ARI": ("Chase Field",             True),
    "WAS": ("Nationals Park",          False),
    "ATL": ("Truist Park",             False),
    "OAK": ("Oakland Coliseum",        False),
    "SD":  ("Petco Park",              False),
    "TEX": ("Globe Life Field",        True),
    "LAA": ("Angel Stadium",           False),
}

def bracket_replace(html: str, varname: str, new_json_str: str):
    idx = html.find(f"const {varname} = ")
    if idx < 0:
        return html, False
    start = idx + len(f"const {varname} = ")
    ch = html[start]; end_ch = "]" if ch == "[" else "}"
    depth = 0; i = start
    while i < len(html):
        if html[i] == ch:    depth += 1
        elif html[i] == end_ch:
            depth -= 1
            if depth == 0:
                ei = i + 1
                if ei < len(html) and html[ei] == ";": ei += 1
                return html[:idx] + f"const {varname} = {new_json_str};" + html[ei:], True
        i += 1
    return html, False

def weather_flag(team: str, weather: dict) -> str:
    w = weather.get(team, {})
    precip = w.get("precip_pct", 0)
    if precip >= 70: return "ppd_risk"
    if precip >= 40: return "delay_risk"
    if precip >= 20: return "shower_risk"
    return "clear"

def format_game_label(game_key: str, game_time: str, park: str) -> str:
    try:
        dt = datetime.datetime.fromisoformat(game_time.replace("Z", "+00:00"))
        eastern = dt.astimezone(datetime.timezone(datetime.timedelta(hours=-4)))
        time_str = eastern.strftime("%-I:%M %p ET")
    except Exception:
        time_str = ""
    away, home = game_key.split("_", 1)
    return f"{away} @ {home} · {time_str} · {park}"

def build():
    print("Loading data files...")
    lineups   = json.loads((DATA/"lineups.json").read_text())
    odds_map  = json.loads((DATA/"odds.json").read_text())
    weather   = json.loads((DATA/"weather.json").read_text())
    l14_hit   = json.loads((DATA/"statcast_l14.json").read_text())
    l14_pitch = json.loads((DATA/"pitchers_l14.json").read_text())

    print("Running model...")
    RESULTS = []

    for game_key, game in lineups.items():
        home_team = game["home_team"]
        away_team = game["away_team"]
        park, roof = TEAM_PARK.get(home_team, ("Unknown Park", False))
        park_f = PARK_HR_FACTOR.get(park, 1.00)
        w = weather.get(home_team, {})
        temp      = w.get("temp", 72)
        wind_mph  = w.get("wind_mph", 5)
        wind_dir  = w.get("wind_dir", "N")
        wflag     = weather_flag(home_team, weather)
        label     = format_game_label(game_key, game["game_time"], park)

        for player in game["home_lineup"] + game["away_lineup"]:
            name = player["name"]
            pos  = player["pos"] or "OF"
            bo   = player.get("batting_order") or 5
            is_home = player in game["home_lineup"]
            opp_pitcher = game["away_pitcher"] if is_home else game["home_pitcher"]
            team = home_team if is_home else away_team

            dk_odds = odds_map.get(name.lower())

            r = project_player(
                name=name, pos=pos, batting_order=bo, is_home=is_home,
                opp_pitcher=opp_pitcher, park=park, park_factor=park_f,
                wind_dir=wind_dir, wind_mph=wind_mph, temp=temp, roof=roof,
                dk_odds=dk_odds, dk_salary=3000, fd_salary=3000,
                l14_statcast=l14_hit, l14_pitchers=l14_pitch,
                game_key=game_key, game_label=label, team=team,
                weather_flag=wflag,
            )
            RESULTS.append(r)

    RESULTS = apply_game_diversity(RESULTS)

    # Build SUMMARIES
    game_map = {}
    for r in RESULTS:
        gk = r["game_key"]
        if gk not in game_map: game_map[gk] = []
        game_map[gk].append(r)

    SUMMARIES = []
    for gk, players in game_map.items():
        top = sorted(players, key=lambda x: -x["composite"])[:3]
        g = lineups.get(gk, {})
        home_team = g.get("home_team", "")
        park, roof = TEAM_PARK.get(home_team, ("Unknown", False))
        w = weather.get(home_team, {})
        SUMMARIES.append({
            "game_key": gk,
            "label": players[0]["game_label"],
            "park": park,
            "park_factor": PARK_HR_FACTOR.get(park, 1.0),
            "weather_flag": players[0]["weather_flag"],
            "temp": w.get("temp", 72),
            "wind_mph": w.get("wind_mph", 5),
            "wind_dir": w.get("wind_dir", "N"),
            "top_plays": [{"name":p["batter_name"],"prob":p["hr_prob"],"edge":p["hr_edge"],"composite":p["composite"]} for p in top],
        })

    # Build PITCHERS list
    seen = set()
    PITCHERS = []
    for gk, g in lineups.items():
        for pname in [g.get("home_pitcher",""), g.get("away_pitcher","")]:
            if not pname or pname in seen: continue
            seen.add(pname)
            from model import PITCHER_CAREER_DB, pitcher_factor
            pk = pname.lower()
            pd = PITCHER_CAREER_DB.get(pk, {})
            PITCHERS.append({
                "name": pname, "game_key": gk,
                "xfip": pd.get("xfip", 4.0), "era": pd.get("era", 4.0),
                "k9": pd.get("k9", 8.0), "p_factor": pitcher_factor(pname, l14_pitch),
            })

    ALL_GAME_KEYS = list(game_map.keys())

    # Load existing PICKS and DFS_RECORD from current shell so we don't lose history
    with open(SHELL) as f:
        html = f.read()

    def extract_obj(html, varname):
        idx = html.find(f"const {varname} = ")
        if idx < 0: return "[]"
        start = idx + len(f"const {varname} = ")
        ch = html[start]; end_ch = "]" if ch=="[" else "}"
        depth=0; i=start
        while i < len(html):
            if html[i]==ch: depth+=1
            elif html[i]==end_ch:
                depth-=1
                if depth==0: return html[start:i+1]
            i+=1
        return "[]"

    picks_str      = extract_obj(html, "PICKS")
    dfs_record_str = extract_obj(html, "DFS_RECORD")

    # Inject everything
    today = datetime.date.today()
    date_str = today.strftime("%-m/%-d")

    for var, val in [
        ("RESULTS",      json.dumps(RESULTS)),
        ("SUMMARIES",    json.dumps(SUMMARIES)),
        ("PITCHERS",     json.dumps(PITCHERS)),
        ("ALL_GAME_KEYS",json.dumps(ALL_GAME_KEYS)),
        ("PICKS",        picks_str),
        ("DFS_RECORD",   dfs_record_str),
    ]:
        html, ok = bracket_replace(html, var, val)
        print(f"  {var}: {'✓' if ok else 'FAILED'}")

    # Update date in title / hero
    html = re.sub(r"May \d+, 2026", today.strftime("%b %-d, %Y"), html)
    html = re.sub(r"Top Edge Plays — May \d+", f"Top Edge Plays — {today.strftime('%b %-d')}", html)
    html = re.sub(r"<title>Onyx Baseball · May \d+</title>",
                  f"<title>Onyx Baseball · {today.strftime('%b %-d')}</title>", html)

    with open(OUT, "w") as f:
        f.write(html)

    top5 = sorted([r for r in RESULTS if r.get("dk_hr_odds")], key=lambda x: -x["composite"])[:5]
    print(f"\n✅ Built {len(RESULTS)} players, {len(lineups)} games → index.html")
    print("\nTop 5 edge plays:")
    for p in top5:
        print(f"  {p['batter_name']:25s} prob={p['hr_prob']}% edge={p['hr_edge']}% odds=+{p['dk_hr_odds']} comp={p['composite']:.3f}")

if __name__ == "__main__":
    build()
