"""
fetch_data.py — Onyx Baseball daily data fetcher
Pulls: MLB lineups, HR odds (The Odds API), weather (Open-Meteo), Statcast L14

Usage:
    python3 fetch_data.py
Outputs:
    data/lineups.json
    data/odds.json
    data/weather.json
    data/statcast_l14.json
    data/pitchers_l14.json
"""

import os, json, time, requests, csv, io, datetime
from pathlib import Path

OUT = Path("data")
OUT.mkdir(exist_ok=True)

ODDS_API_KEY = os.environ.get("ODDS_API_KEY", "")

# Stadium GPS coordinates for weather
STADIUMS = {
    "PIT": ("PNC Park",         40.4469, -80.0057),
    "TOR": ("Rogers Centre",    43.6414, -79.3894),
    "DET": ("Comerica Park",    42.3390, -83.0485),
    "BAL": ("Camden Yards",     39.2838, -76.6218),
    "MIN": ("Target Field",     44.9817, -93.2783),
    "BOS": ("Fenway Park",      42.3467, -71.0972),
    "TB":  ("Tropicana Field",  27.7683, -82.6534),
    "NYY": ("Yankee Stadium",   40.8296, -73.9262),
    "CLE": ("Progressive Field",41.4954, -81.6854),
    "PHI": ("Citizens Bank",    39.9061, -75.1665),
    "NYM": ("Citi Field",       40.7571, -73.8458),
    "MIA": ("loanDepot Park",   25.7781, -80.2197),
    "STL": ("Busch Stadium",    38.6226, -90.1928),
    "CIN": ("Great American",   39.0979, -84.5082),
    "LAD": ("Dodger Stadium",   34.0739, -118.2400),
    "MIL": ("Am. Family Field", 43.0282, -87.9712),
    "SEA": ("T-Mobile Park",    47.5914, -122.3325),
    "KC":  ("Kauffman Stadium", 39.0517, -94.4803),
    "HOU": ("Minute Maid Park", 29.7573, -95.3555),
    "CHC": ("Wrigley Field",    41.9484, -87.6553),
    "CWS": ("Guaranteed Rate",  41.8300, -87.6339),
    "SF":  ("Oracle Park",      37.7786, -122.3893),
    "COL": ("Coors Field",      39.7559, -104.9942),
    "ARI": ("Chase Field",      33.4453, -112.0667),
    "WAS": ("Nationals Park",   38.8730, -77.0074),
    "ATL": ("Truist Park",      33.8908, -84.4678),
    "OAK": ("Oakland Coliseum", 37.7516, -122.2005),
    "SD":  ("Petco Park",       32.7076, -117.1570),
    "TEX": ("Globe Life Field", 32.7473, -97.0845),
    "LAA": ("Angel Stadium",    33.8003, -117.8827),
    "NYA": ("Yankee Stadium",   40.8296, -73.9262),
}

ROOF_TEAMS = {"TOR", "MIA", "TB", "ARI", "MIL"}  # retractable/dome venues

# ── 1. MLB LINEUPS ─────────────────────────────────────────────────────────────
def fetch_lineups():
    print("Fetching lineups from MLB Stats API...")
    today = datetime.date.today().strftime("%Y-%m-%d")
    url = f"https://statsapi.mlb.com/api/v1/schedule?sportId=1&date={today}&hydrate=lineups,probablePitcher,team,linescore"
    try:
        r = requests.get(url, timeout=15)
        r.raise_for_status()
        raw = r.json()
    except Exception as e:
        print(f"  MLB API error: {e}")
        return {}

    games = {}
    for date_entry in raw.get("dates", []):
        for game in date_entry.get("games", []):
            gid = game["gamePk"]
            status = game.get("status", {}).get("abstractGameState", "")
            if status == "Final":
                continue

            away = game["teams"]["away"]
            home = game["teams"]["home"]
            away_abbr = away["team"].get("abbreviation", "")
            home_abbr = home["team"].get("abbreviation", "")

            game_key = f"{away_abbr}_{home_abbr}"
            game_time = game.get("gameDate", "")

            # Probable pitchers
            away_pitcher = away.get("probablePitcher", {}).get("fullName", "")
            home_pitcher = home.get("probablePitcher", {}).get("fullName", "")

            # Lineups
            lineups = game.get("lineups", {})
            away_lineup = []
            home_lineup = []

            if lineups:
                for p in lineups.get("awayPlayers", []):
                    away_lineup.append({
                        "name": p.get("fullName", ""),
                        "pos": p.get("position", {}).get("abbreviation", ""),
                        "batting_order": p.get("battingOrder", 0) // 100,
                    })
                for p in lineups.get("homePlayers", []):
                    home_lineup.append({
                        "name": p.get("fullName", ""),
                        "pos": p.get("position", {}).get("abbreviation", ""),
                        "batting_order": p.get("battingOrder", 0) // 100,
                    })

            games[game_key] = {
                "game_key": game_key,
                "game_id": gid,
                "game_time": game_time,
                "away_team": away_abbr,
                "home_team": home_abbr,
                "away_pitcher": away_pitcher,
                "home_pitcher": home_pitcher,
                "away_lineup": away_lineup,
                "home_lineup": home_lineup,
            }

    print(f"  Found {len(games)} games")
    with open(OUT / "lineups.json", "w") as f:
        json.dump(games, f, indent=2)
    return games


# ── 2. HR ODDS (The Odds API) ─────────────────────────────────────────────────
def fetch_odds():
    print("Fetching HR odds from The Odds API...")
    if not ODDS_API_KEY:
        print("  WARNING: ODDS_API_KEY not set. Skipping odds.")
        with open(OUT / "odds.json", "w") as f:
            json.dump({}, f)
        return {}

    url = "https://api.the-odds-api.com/v4/sports/baseball_mlb/events"
    try:
        # Step 1: get event IDs for today
        r = requests.get(url, params={"apiKey": ODDS_API_KEY, "dateFormat": "iso"}, timeout=15)
        r.raise_for_status()
        events = r.json()
    except Exception as e:
        print(f"  Events fetch error: {e}")
        with open(OUT / "odds.json", "w") as f:
            json.dump({}, f)
        return {}

    odds_map = {}
    today_str = datetime.date.today().isoformat()

    for event in events:
        event_date = event.get("commence_time", "")[:10]
        if event_date != today_str:
            continue
        event_id = event["id"]
        away = event.get("away_team", "")
        home = event.get("home_team", "")

        # Step 2: fetch player props for this event
        try:
            props_url = f"https://api.the-odds-api.com/v4/sports/baseball_mlb/events/{event_id}/odds"
            r2 = requests.get(props_url, params={
                "apiKey": ODDS_API_KEY,
                "regions": "us",
                "markets": "batter_home_runs",
                "bookmakers": "draftkings",
                "oddsFormat": "american",
            }, timeout=15)
            r2.raise_for_status()
            prop_data = r2.json()
        except Exception as e:
            print(f"  Props fetch error for {away}@{home}: {e}")
            continue

        for bookmaker in prop_data.get("bookmakers", []):
            if bookmaker["key"] != "draftkings":
                continue
            for market in bookmaker.get("markets", []):
                if market["key"] != "batter_home_runs":
                    continue
                for outcome in market.get("outcomes", []):
                    player = outcome["description"].lower().strip()
                    price = outcome["price"]
                    if outcome["name"] == "Over" and outcome.get("point", 0) < 1.5:
                        # This is the "1+ HR" line
                        odds_map[player] = price

        time.sleep(0.3)  # be polite to the API

    print(f"  Found odds for {len(odds_map)} players")
    with open(OUT / "odds.json", "w") as f:
        json.dump(odds_map, f, indent=2)
    return odds_map


# ── 3. WEATHER (Open-Meteo, free, no key) ─────────────────────────────────────
def fetch_weather(games):
    print("Fetching weather from Open-Meteo...")
    weather = {}

    # Collect unique teams to fetch
    team_set = set()
    for gk, g in games.items():
        team_set.add(g["home_team"])

    for team in team_set:
        if team not in STADIUMS:
            continue
        park_name, lat, lon = STADIUMS[team]
        try:
            url = "https://api.open-meteo.com/v1/forecast"
            r = requests.get(url, params={
                "latitude": lat,
                "longitude": lon,
                "hourly": "temperature_2m,precipitation_probability,wind_speed_10m,wind_direction_10m",
                "temperature_unit": "fahrenheit",
                "wind_speed_unit": "mph",
                "forecast_days": 1,
                "timezone": "America/New_York",
            }, timeout=10)
            r.raise_for_status()
            data = r.json()
            hourly = data.get("hourly", {})
            # Grab the 2pm slot (hour index 14) as representative game weather
            idx = 14
            weather[team] = {
                "park": park_name,
                "temp": hourly.get("temperature_2m", [72]*24)[idx],
                "precip_pct": hourly.get("precipitation_probability", [0]*24)[idx],
                "wind_mph": hourly.get("wind_speed_10m", [0]*24)[idx],
                "wind_dir_deg": hourly.get("wind_direction_10m", [0]*24)[idx],
                "roof": team in ROOF_TEAMS,
            }
        except Exception as e:
            print(f"  Weather error for {team}: {e}")
            weather[team] = {"park": STADIUMS.get(team, ("",))[0], "temp": 72, "precip_pct": 0, "wind_mph": 5, "wind_dir_deg": 180, "roof": team in ROOF_TEAMS}
        time.sleep(0.1)

    # Convert wind degrees to compass directions
    def deg_to_compass(deg):
        dirs = ["N","NNE","NE","ENE","E","ESE","SE","SSE","S","SSW","SW","WSW","W","WNW","NW","NNW"]
        return dirs[round(deg / 22.5) % 16]

    for team, w in weather.items():
        w["wind_dir"] = deg_to_compass(w["wind_dir_deg"])

    print(f"  Weather for {len(weather)} stadiums")
    with open(OUT / "weather.json", "w") as f:
        json.dump(weather, f, indent=2)
    return weather


# ── 4. STATCAST L14 (Baseball Savant) ─────────────────────────────────────────
def fetch_statcast():
    print("Fetching Statcast L14 data from Baseball Savant...")
    today = datetime.date.today()
    start = (today - datetime.timedelta(days=14)).strftime("%Y-%m-%d")
    end = today.strftime("%Y-%m-%d")

    # Hitter data
    hitter_url = (
        "https://baseballsavant.mlb.com/statcast_search/csv"
        f"?all=true&hfPT=&hfAB=&hfGT=R%7C&hfPR=&hfZ=&stadium=&hfBBL=&hfNewZones=&hfPull=&hfC=&hfSea=2026%7C"
        f"&hfSit=&player_type=batter&hfOuts=&opponent=&pitcher_throws=&batter_stands=&hfSA=&game_date_gt={start}"
        f"&game_date_lt={end}&hfInfield=&team=&position=&hfOutfield=&hfRO=&home_road=&hfFlag=&hfBBT=&metric_1=&hfInn="
        f"&min_pitches=0&min_results=0&group_by=name&sort_col=pitches&player_event_sort=h_launch_speed&sort_order=desc"
        f"&min_abs=5&chkSwing=&type=details&"
    )

    statcast = {}
    try:
        r = requests.get(hitter_url, timeout=30)
        r.raise_for_status()
        reader = csv.DictReader(io.StringIO(r.text))
        rows = list(reader)
        print(f"  Raw Statcast rows: {len(rows)}")

        # Aggregate by batter
        from collections import defaultdict
        agg = defaultdict(lambda: {"pa":0,"hr":0,"ev_sum":0,"ev_n":0,"barrels":0,"hard_hits":0,"hits":0})
        for row in rows:
            name = (row.get("player_name","") or "").lower().strip()
            # savant returns "Last, First"
            if "," in name:
                last, first = name.split(",", 1)
                name = f"{first.strip()} {last.strip()}"
            if not name: continue

            events = row.get("events","") or ""
            ev = row.get("launch_speed","") or ""
            bb_type = row.get("bb_type","") or ""
            launch_angle = row.get("launch_angle","") or ""

            agg[name]["pa"] += 1
            if events == "home_run": agg[name]["hr"] += 1
            if events in ("single","double","triple","home_run"): agg[name]["hits"] += 1
            if ev:
                try:
                    ev_f = float(ev)
                    agg[name]["ev_sum"] += ev_f
                    agg[name]["ev_n"] += 1
                    if ev_f >= 95: agg[name]["hard_hits"] += 1
                except: pass
            try:
                if float(ev or 0) >= 98 and float(launch_angle or 0) >= 26 and float(launch_angle or 0) <= 30:
                    agg[name]["barrels"] += 1
            except: pass

        for name, d in agg.items():
            pa = max(d["pa"], 1)
            statcast[name] = {
                "l14_pa": d["pa"],
                "l14_hr": d["hr"],
                "l14_rate": d["hr"]/pa,
                "l14_avg_ev": round(d["ev_sum"]/d["ev_n"],1) if d["ev_n"] else 90,
                "l14_barrel_pct": round(d["barrels"]/pa, 4),
                "l14_hh_pct": round(d["hard_hits"]/pa, 4),
                "l14_hit_rate": round(d["hits"]/pa, 4),
            }
    except Exception as e:
        print(f"  Statcast hitter error: {e}")

    print(f"  Statcast: {len(statcast)} hitters")
    with open(OUT / "statcast_l14.json", "w") as f:
        json.dump(statcast, f, indent=2)
    return statcast


# ── 5. PITCHER L14 ────────────────────────────────────────────────────────────
def fetch_pitcher_statcast():
    print("Fetching pitcher L14 data from Baseball Savant...")
    today = datetime.date.today()
    start = (today - datetime.timedelta(days=14)).strftime("%Y-%m-%d")
    end = today.strftime("%Y-%m-%d")

    url = (
        "https://baseballsavant.mlb.com/statcast_search/csv"
        f"?all=true&player_type=pitcher&hfGT=R%7C&hfSea=2026%7C&game_date_gt={start}"
        f"&game_date_lt={end}&min_abs=10&group_by=name&sort_col=pitches&sort_order=desc&type=details&"
    )

    pitchers = {}
    try:
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        reader = csv.DictReader(io.StringIO(r.text))
        from collections import defaultdict
        agg = defaultdict(lambda: {"bf":0,"hr":0,"k":0,"bb":0,"ip":0})
        for row in reader:
            name = (row.get("player_name","") or "").lower().strip()
            if "," in name:
                last, first = name.split(",", 1)
                name = f"{first.strip()} {last.strip()}"
            if not name: continue
            events = row.get("events","") or ""
            agg[name]["bf"] += 1
            if events == "home_run": agg[name]["hr"] += 1
            if events in ("strikeout","strikeout_double_play"): agg[name]["k"] += 1
            if events == "walk": agg[name]["bb"] += 1

        for name, d in agg.items():
            bf = max(d["bf"], 1)
            pitchers[name] = {
                "l14_bf": d["bf"],
                "l14_hr_rate": round(d["hr"]/bf, 4),
                "l14_k_rate": round(d["k"]/bf, 4),
                "l14_bb_rate": round(d["bb"]/bf, 4),
            }
    except Exception as e:
        print(f"  Pitcher Statcast error: {e}")

    print(f"  Pitcher L14: {len(pitchers)} pitchers")
    with open(OUT / "pitchers_l14.json", "w") as f:
        json.dump(pitchers, f, indent=2)
    return pitchers


# ── MAIN ───────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    games = fetch_lineups()
    fetch_odds()
    fetch_weather(games)
    fetch_statcast()
    fetch_pitcher_statcast()
    print("\nAll data fetched. Ready for build.")
