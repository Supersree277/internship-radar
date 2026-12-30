# Internship Radar

Checks about 2,350 company job boards and four public internship lists for 2027 security, cloud and IT internships and co-ops (spring, summer and fall). New matches go to a Google Sheet, and a phone alert goes out for the best ones.

```
company job boards ─┐
                    ├─> remove duplicates ─> check posting ─> score ─┬─> Google Sheet
public lists ───────┘                                                └─> phone alert
```

It runs on GitHub Actions four times an hour. It never logs in to anything and never applies to anything.

## How it works

| File | Job |
|---|---|
| `sources.py` | Reads Greenhouse, Lever, Ashby, SmartRecruiters and Workday boards, plus the lists. Opens each match, including company career pages, to read the description, get the real date and confirm it is still open. `scoring.py` then notes graduation dates, GPA, pay, deadlines and matching tools |
| `scoring.py` | Sorts roles into types, scores them, skips wrong terms, grad-only roles and active-clearance roles, and drafts the recruiter note |
| `radar.py` | Runs the steps in order and remembers what it has seen in `state/state.json` |
| `workday_home.py` | Optional. Checks Workday slowly from your own computer, because Workday refuses most cloud servers |
| `companies.json` | The boards to check. `priority` boards are checked every run, the rest about hourly. Workday is slower because it limits requests |
| `google-sheet/Code.gs` | Runs inside the sheet and adds new rows. Never edits existing ones |
| `.github/workflows/radar.yml` | The schedule |

## Setup

1. **Sheet:** make a blank Google Sheet. Open Extensions > Apps Script and paste in `google-sheet/Code.gs`. Set `TOKEN` to a long random password. Pick `setup` in the toolbar, click Run and approve access.
2. **Sheet address:** click Deploy > New deployment > Web app. Set "Execute as" to **Me** and "Who has access" to **Anyone**. Copy the web app URL. The token is what keeps strangers out.
3. **Phone:** install the ntfy app and subscribe to a topic with a long random name. Anyone who knows the name can read it.
4. **GitHub:** in the repo, go to Settings > Secrets and variables > Actions and add `SHEET_URL`, `SHEET_TOKEN` and `NTFY_TOPIC`.
5. **Start it:** go to Actions > Internship radar > Run workflow. The first run loads every open match and sends one alert.

Keep the repo public: scheduled runs are free there, while a private repo would run out of free minutes at this pace.

## Run it yourself

```
python radar.py --dry-run     # prints matches, sends and saves nothing
python -m unittest discover -s tests
```

To add a company, find the name in its job board link (`jobs.lever.co/NAME`) and add it to `companies.json`. To change what counts as a good match, edit `CATEGORIES` in `scoring.py`.

## Limits

- GitHub can start scheduled runs hours late, so a 15-minute timer in the Google Sheet's script starts them instead.
- Workday refuses most requests from GitHub's servers. The radar backs off, and `workday_home.py` covers those companies from home.
- Handshake and LinkedIn need a login, so they aren't covered here.
