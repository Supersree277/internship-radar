"""One run of the radar: collect -> drop what we've seen -> check -> score -> sheet + phone.

    python radar.py            normal run
    python radar.py --all      check every company board instead of this run's share
    python radar.py --dry-run  don't send anything or save state
"""
import concurrent.futures as cf
import csv
import json
import os
import random
import re
import sys
import urllib.parse
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import scoring
import sources

ROOT = Path(__file__).parent
STATE = ROOT / "state" / "state.json"
ROLES = ROOT / "roles.csv"
FIELDS = ["id", "tier", "score", "category", "company", "title", "location", "posted", "deadline", "apply_link",
          "resume", "flags", "find_recruiter", "find_purdue_alum", "connection_note", "message", "source", "found"]
WD_QUERIES = ["security intern", "cybersecurity", "information technology intern"]


def name_key(company, title):
    f = lambda s: re.sub(r"[^a-z0-9]+", "", re.sub(r"\b(inc|llc|corp|corporation|the|co|ltd)\b", "", s.lower()))
    return f(company) + "|" + f(re.sub(r"\([^)]*\)|summer|20\d\d", "", title, flags=re.I))


def url_key(r):
    return ":".join(r["detail"][::2]) if r["detail"] else re.sub(r"[?#](?!gh_jid).*$", "", r["url"]).rstrip("/")


def same_job_number(r, known):
    """This list rewords titles and links, so match on the job number inside the link instead."""
    if r["source"] != "zero2sudo list":
        return False
    ids = re.findall(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}|\d{6,}", r["url"])
    return any(re.search(rf"(?<![0-9a-f]){i}(?![0-9a-f])", k) for i in ids for k in known)


def this_runs_boards(boards, n, everything):
    """Security companies every run; the rest are split up so each is checked about hourly (Workday ~4h)."""
    todo = []
    for kind, groups in boards.items():
        parts = {"priority": 2 if kind == "workday" else 1, "other": 16 if kind == "workday" else 4}
        for group, items in groups.items():
            items = sorted(items.items())
            todo += [(kind, ref, nm) for i, (ref, nm) in enumerate(items) if (everything and kind != "workday") or i % parts[group] == n % parts[group]]
    return todo


def collect(state, boards, everything):
    raw, problems = [], Counter()
    etags = state["etags"]
    new_tags = {}
    for url, parse in ((sources.SIMPLIFY, lambda b: sources.listings(b, "Simplify list")),
                       (sources.VANSH, lambda b: sources.listings(b, "vanshb03 list")),
                       (sources.ZSHAH, sources.zshah),
                       (sources.ZERO2SUDO, sources.zero2sudo)):
        try:
            body, tag = sources.cached(url, etags)
            if body is not None:
                raw += parse(body)
                if tag:
                    new_tags[url] = tag
        except Exception as e:
            problems[f"list {type(e).__name__}"] += 1

    n = int(os.environ.get("GITHUB_RUN_NUMBER", state["run"]))
    query = WD_QUERIES[(n // 16) % len(WD_QUERIES)]

    busy = Counter()

    def check(b):
        kind, ref, nm = b
        if kind == "workday" and busy["workday 429"] >= 12:  # Workday asked us to slow down: stop, try next run
            return kind, [], "workday paused (rate limit)"
        try:
            return kind, (sources.workday(ref, nm, query) if kind == "workday" else sources.BOARDS[kind](ref, nm)), None
        except Exception as e:
            busy[f"{kind} {getattr(e, 'code', '')}"] += 1
            return kind, [], f"{kind} {getattr(e, 'code', type(e).__name__)}"

    todo = this_runs_boards(boards, n, everything)
    wd = [b for b in todo if b[0] == "workday"]
    random.shuffle(wd)  # we stop early when Workday says slow down, so don't always start with the same companies
    with cf.ThreadPoolExecutor(12) as fast, cf.ThreadPoolExecutor(3) as slow:
        for _, rows, err in list(fast.map(check, [b for b in todo if b[0] != "workday"])) + list(slow.map(check, wd)):
            raw += rows
            if err:
                problems[err] += 1
    etags.update(new_tags)
    # Company boards first, so their dates win over the lists' dates for the same job.
    raw.sort(key=lambda r: not r["verified"])
    return raw, len(todo), problems


def to_row(r, info, now):
    q = lambda s: "https://www.linkedin.com/search/results/people/?keywords=" + urllib.parse.quote(s)
    c = r["company"]
    return dict(id=url_key(r), tier=info["tier"], score=info["score"], category=info["category"], company=c, title=r["title"],
                location="; ".join(r["locations"][:4]), posted=(r["posted"] or "")[:10], deadline=(r["deadline"] or "")[:10],
                apply_link=r["url"], resume=scoring.RESUME.get(info["category"], "General"), flags="; ".join(info["flags"]),
                find_recruiter=q(f"{c} university recruiter"), find_purdue_alum=q(f"{c} security Purdue"),
                connection_note=scoring.connection_note(c, r["title"], info["category"]),
                message=scoring.message(c, r["title"], info["category"]), source=r["source"], found=now.isoformat()[:16])


def send_to_sheet(rows):
    url, token = os.environ.get("SHEET_URL"), os.environ.get("SHEET_TOKEN")
    if not (url and token):
        print(f"Sheet: not set up yet, holding {len(rows)} roles until it is")
        return False
    for i in range(0, len(rows), 100):
        try:
            with sources.get(url, {"token": token, "rows": rows[i:i + 100]}, timeout=90) as resp:
                ok = json.load(resp).get("ok")
        except Exception as e:
            ok = False
            print("Sheet error:", type(e).__name__)
        if not ok:
            print("Sheet: failed, will retry next run")
            return False
    return True


def notify(rows, first_run):
    topic = os.environ.get("NTFY_TOPIC")
    if not topic or not rows:
        return
    def push(title, body, click=None, priority=3):
        msg = {"topic": topic, "title": title, "message": body, "priority": priority}
        if click:
            msg["click"] = click
        try:
            sources.get("https://ntfy.sh", msg).close()
        except Exception as e:
            print("Phone alert failed:", type(e).__name__)
    if first_run:
        push("Internship radar is live", f"{len(rows)} open roles loaded into your sheet.")
        return
    fresh = [r for r in rows if not any(f in r["flags"] for f in ("posted a while ago", "old date"))]
    strong = [r for r in fresh if r["tier"] == "Strong"]
    rest = [r for r in fresh if r not in strong[:10]]
    for r in strong[:10]:
        push(f"{r['company']}: {r['title']}"[:120], f"{r['category']} | {r['location']} | posted {r['posted'] or 'unknown'}\n{r['flags']}", r["apply_link"], 5)
    if rest:
        push(f"{len(rest)} more new roles", "\n".join(f"{r['company']}: {r['title']}" for r in rest[:12]))


def main():
    dry, everything = "--dry-run" in sys.argv, "--all" in sys.argv
    now = datetime.now(timezone.utc)
    state = json.loads(STATE.read_text()) if STATE.exists() else {"run": 0, "etags": {}, "seen": {}, "outbox": []}
    first = not state["seen"]
    boards = json.loads((ROOT / "companies.json").read_text())
    raw, checked, problems = collect(state, boards, everything or first)

    seen, today = state["seen"], now.date().isoformat()
    for k, day in list(seen.items()):  # SmartRecruiters jobs used to be remembered by link, now by job number
        d = sources.detail_from_url(k) if "smartrecruiters.com" in k else None
        if d:
            seen.setdefault(":".join(d[::2]), day)
    known_before = len(seen), len(state["outbox"])
    todo, skipped, batch = [], Counter(), set()
    for r in raw:
        keys = {url_key(r), name_key(r["company"], r["title"])}
        if keys & batch or any(k in seen for k in keys) or same_job_number(r, [*seen, *batch]):
            continue
        # Cheap test on the title first, so we only open postings that could fit.
        verdict, why = scoring.judge(r, now)
        if verdict == "skip":
            skipped[why.split(":")[0]] += 1
            continue
        batch |= keys
        todo.append(r)

    with cf.ThreadPoolExecutor(6) as ex:
        alive = list(ex.map(lambda r: bool(len(r["desc"]) > 200 and r["verified"]) or sources.fill_detail(r), todo))
    new, sent = [], set()
    for r, ok in zip(todo, alive):
        k = url_key(r)
        if k in seen or k in sent:  # a short link that turned out to be a job we already have
            seen[name_key(r["company"], r["title"])] = today
            continue
        sent.add(k)
        verdict, info = scoring.judge(r, now) if ok else ("skip", "already closed")
        for k in (url_key(r), name_key(r["company"], r["title"])):
            seen[k] = today
        if verdict == "skip":
            skipped[info.split(":")[0]] += 1
        else:
            new.append(to_row(r, info, now))
    new.sort(key=lambda x: (-x["score"], x["company"]))
    per = Counter()
    for x in new:
        per[x["company"]] += 1
        if per[x["company"]] > 3:
            x["flags"] = "; ".join(filter(None, [x["flags"], "4th+ role here, pick your best 3"]))

    print(f"Checked {checked} boards + 4 lists | {len(raw)} intern postings | {len(new)} new matches", dict(Counter(x["tier"] for x in new)))
    unread = sum(1 for r in todo if len(r["desc"]) < 200)
    print(f"Descriptions read: {len(todo) - unread} of {len(todo)}")
    print("Skipped:", dict(skipped.most_common(8)))
    print("Couldn't read:", dict(problems) or "none")
    for x in new[:25]:
        print(f"  {x['tier']:6} {x['score']:3} {x['company']}: {x['title']}  [{x['posted']}]")
    if dry:
        return new
    if raw == [] and problems:
        sys.exit("Nothing could be fetched, leaving state untouched")

    outbox = state["outbox"] + new
    state["outbox"] = [] if (not outbox or send_to_sheet(outbox)) else outbox
    notify(new, first)
    state["run"] += 1
    state["seen"] = {k: v for k, v in seen.items() if (now.date() - datetime.fromisoformat(v).date()).days < 270}
    if (len(state["seen"]), len(state["outbox"])) == known_before:
        return new  # nothing changed, so don't clutter the repo with a commit
    STATE.write_text(json.dumps(state, indent=0, sort_keys=True))
    old = list(csv.DictReader(ROLES.open(encoding="utf-8"))) if ROLES.exists() else []
    keep = [f for f in FIELDS if f not in ("connection_note", "message", "find_recruiter", "find_purdue_alum", "resume")]
    with ROLES.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, keep, extrasaction="ignore")
        w.writeheader()
        w.writerows(new + old)
    return new


if __name__ == "__main__":
    main()
