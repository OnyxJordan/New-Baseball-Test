# Onyx Baseball — Auto-Build Setup Guide

One-time setup. After this, the site updates itself every day at 11:30 AM ET.

---

## Files to upload to your repo

Upload all of these to `github.com/OnyxJordan/onyx-baseball`:

| File | What it does |
|---|---|
| `fetch_data.py` | Pulls lineups, HR odds, weather, Statcast each morning |
| `auto_build.py` | Runs the model, injects results into shell.html |
| `model.py` | v13 HR probability + DFS projection logic |
| `shell.html` | Your index.html with CAREER_DB baked in (rename from latest UPLOAD_THIS_index.html) |
| `career_db.json` | 687-player career database |
| `pitcher_db.json` | 828-pitcher career database |
| `.github/workflows/daily_build.yml` | GitHub Actions cron job |

---

## Step 1 — Upload the Python files

In your repo (`github.com/OnyxJordan/onyx-baseball`):
1. Click **Add file → Upload files**
2. Drag in: `fetch_data.py`, `auto_build.py`, `model.py`, `career_db.json`, `pitcher_db.json`
3. Commit

---

## Step 2 — Upload the GitHub Actions workflow

The workflow file goes in a nested folder. Do it like this:
1. Click **Add file → Create new file**
2. In the filename box, type exactly: `.github/workflows/daily_build.yml`
3. Paste the contents of `daily_build.yml`
4. Click **Commit changes**

---

## Step 3 — Add your Odds API secret

1. Go to repo **Settings → Secrets and variables → Actions**
2. Click **New repository secret**
3. Name: `ODDS_API_KEY`
4. Value: your key from [the-odds-api.com](https://the-odds-api.com)
5. Click **Add secret**

---

## Step 4 — Upload shell.html

Take the latest `UPLOAD_THIS_index.html` you've been downloading from Claude:
1. Rename it to `shell.html`
2. Upload it to the repo root

This is the base template the auto-build injects into each day. Update it whenever you do a major UI change.

---

## Step 5 — Test it manually

1. Go to repo **Actions tab**
2. Click **Daily Onyx Build** in the left sidebar
3. Click **Run workflow → Run workflow**
4. Watch it run (~2 minutes)
5. When it finishes, open `onyxjordan.github.io/onyx-baseball`

---

## How it works daily

```
11:30 AM ET every day:
  fetch_data.py   → pulls MLB lineups + HR odds + weather + Statcast L14
  auto_build.py   → runs v13 model, injects into shell.html
  git push        → index.html updated → GitHub Pages auto-deploys in ~60s
```

---

## Troubleshooting

**No lineups showing** — Lineups aren't confirmed until ~1hr before first pitch. If the workflow runs at 11:30 AM ET and games start at noon, some lineups may still be pending. The model uses position averages for missing players. Re-run manually at 1:30 PM if needed.

**Odds API 401** — Your ODDS_API_KEY secret isn't set or has expired. Go to Settings → Secrets and re-add it.

**Odds API 422** — You've exceeded your free tier (500 req/month). The build still works; it just won't have market-calibrated odds.

**Model ran but site looks wrong** — Download `index.html` from the repo and check the browser console. Most issues are JavaScript errors from malformed JSON — re-run the workflow.

**Want to update CAREER_DB** — Refresh is scheduled for ~June 4. Run `onyx_pull.py`, build a new day with Claude, then upload the new `career_db.json` and `pitcher_db.json` to the repo.

---

## Updating shell.html

Whenever you do a big UI update (new tabs, design changes), after Claude builds the new `UPLOAD_THIS_index.html`:
1. Download it
2. Rename to `shell.html`
3. Upload to repo, replacing the old one

The auto-build will use it as the new base going forward.
