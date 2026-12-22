"""Checks Workday job boards from your own computer and sends matches to the same sheet and phone.

Workday refuses most requests from cloud servers, so GitHub can't do this part.
It asks for one page every 5 seconds and stops early if Workday says to slow down.

    py workday_home.py --test       try 10 companies, send nothing
    py workday_home.py              check the main companies and 60 others (15 to 20 minutes)
    py workday_home.py --install    Windows: run it by itself every 3 hours
    py workday_home.py --uninstall  Windows: turn that off
"""
import csv
import io
import json
import os
import random
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import radar
import scoring
import sources

HERE = Path(__file__).resolve()
HOME = Path.home() / ".internship-radar"  # outside the project, so your token can't be uploaded by accident
CONFIG, MEMORY, LOG = HOME / "config.json", HOME / "workday.json", HOME / "log.txt"
ROLES_URL = "https://raw.githubusercontent.com/Supersree277/internship-radar/main/roles.csv"
QUERIES = ["security intern", "cloud intern", "security intern", "information technology intern"]
PAUSE = 5  # seconds between requests. Please don't lower this.
GIVE_UP = 8  # refusals in a row before stopping
OTHERS_PER_RUN = 60  # the rest of the companies take turns, so all of them get checked every couple of days
TASK = "Internship Radar Workday"


class Blocked(Exception):
    pass


def say(line):
    if sys.stdout:  # there is no window when Windows runs this in the background
        print(line, flush=True)
    HOME.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%m-%d %H:%M} {line}\n")


def load_settings():
    if not CONFIG.exists():
        print("First time only. Use the same three values as your GitHub secrets.")
        values = {k: input(f"{k}: ").strip() for k in ("SHEET_URL", "SHEET_TOKEN", "NTFY_TOPIC")}
        HOME.mkdir(parents=True, exist_ok=True)
        CONFIG.write_text(json.dumps(values), encoding="utf-8")
    os.environ.update(json.loads(CONFIG.read_text(encoding="utf-8")))


class Slow:
    """Every Workday request goes through here, one at a time."""

    def __init__(self):
        self.refused_in_a_row = self.refused = self.asked = 0

    def __call__(self, fn, *args):
        time.sleep(PAUSE)
        self.asked += 1
        try:
            out = fn(*args)
        except Exception as e:
            if getattr(e, "code", None) == 429:
                self.refused += 1
                self.refused_in_a_row += 1
                if self.refused_in_a_row >= GIVE_UP:
                    raise Blocked from None
            return None
        self.refused_in_a_row = 0
        return out


def already_found():
    """Jobs the GitHub radar has, so you don't get them twice."""
    try:
        with sources.get(ROLES_URL) as r:
            rows = list(csv.DictReader(io.StringIO(r.read().decode())))
        return {x["id"] for x in rows} | {radar.name_key(x["company"], x["title"]) for x in rows}
    except Exception:
        return set()


def check(boards, query, seen):
    """Returns (rows for the sheet, companies that answered, requests object)."""
    now, slow, rows, answered = datetime.now(timezone.utc), Slow(), [], 0
    skip = set(seen) | already_found()
    try:
        for i, (ref, name) in enumerate(boards, 1):
            found = slow(sources.workday, ref, name, query)
            answered += found is not None
            say(f"[{i}/{len(boards)}] {name}: {'ok, ' + str(len(found)) + ' interns' if found is not None else 'no answer'}")
            for r in found or []:
                keys = {radar.url_key(r), radar.name_key(r["company"], r["title"])}
                if keys & skip or scoring.judge(r, now)[0] == "skip":
                    continue
                skip |= keys
                still_open = slow(sources.fill_detail, r)
                verdict, info = scoring.judge(r, now) if still_open is not False else ("skip", "closed")
                seen.update(keys)
                if verdict == "keep":
                    rows.append(radar.to_row(r, info, now))
                    say(f"    {info['tier']}: {r['title']} ({'; '.join(r['locations'][:2])})")
    except Blocked:
        say("Workday keeps refusing, so I stopped. It will be fine to try again in a few hours.")
    return rows, answered, slow


def pick_companies(workday, run):
    """The main list every time, plus the next 60 of the others."""
    main_list, others = list(workday["priority"].items()), sorted(workday["other"].items())
    start = run * OTHERS_PER_RUN % max(1, len(others))
    turn = (others + others)[start:start + min(OTHERS_PER_RUN, len(others))]
    random.shuffle(main_list)  # if it stops early, different companies get a turn next time
    return main_list + turn


def windows_task(on):
    if os.name != "nt":
        sys.exit("--install is for Windows only.")
    if on:
        load_settings()
        python = Path(sys.executable).with_name("pythonw.exe")
        cmd = ["schtasks", "/Create", "/F", "/TN", TASK, "/SC", "HOURLY", "/MO", "3", "/TR", f'"{python}" "{HERE}"']
    else:
        cmd = ["schtasks", "/Delete", "/F", "/TN", TASK]
    done = subprocess.run(cmd, capture_output=True, text=True)
    print(done.stdout or done.stderr)
    if on and done.returncode == 0:
        print("It will run every 3 hours while you're signed in and plugged in. History:", LOG)


def main():
    if "--install" in sys.argv or "--uninstall" in sys.argv:
        return windows_task("--install" in sys.argv)
    workday = json.loads((HERE.parent / "companies.json").read_text(encoding="utf-8"))["workday"]
    if "--test" in sys.argv:
        _, ok, slow = check(pick_companies(workday, 0)[:10], QUERIES[0], set())
        say(f"\n{ok} of 10 companies answered. " + ("Workday works from here." if ok >= 7 else "Workday is refusing this connection too."))
        return ok
    load_settings()
    memory = json.loads(MEMORY.read_text(encoding="utf-8")) if MEMORY.exists() else {"runs": 0, "seen": []}
    seen = set(memory["seen"])
    boards = pick_companies(workday, memory["runs"])
    rows, ok, slow = check(boards, QUERIES[memory["runs"] % len(QUERIES)], seen)
    say(f"{ok} of {len(boards)} companies answered, {len(rows)} new roles, {slow.refused} refusals")
    if rows and not radar.send_to_sheet(rows):
        say("The sheet didn't take them, so I'll find them again next time.")
        return ok
    radar.notify(rows, False)
    HOME.mkdir(parents=True, exist_ok=True)
    MEMORY.write_text(json.dumps({"runs": memory["runs"] + 1, "seen": sorted(seen)}), encoding="utf-8")
    return ok


if __name__ == "__main__":
    main()
