"""Decides whether a role fits, how well, and what to say to the recruiter."""
import re
from datetime import datetime, timezone

# Ranked the way Sreekar ranked them. First match wins, so order matters.
CATEGORIES = [
    ("Cloud security", 96, r"cloud.{0,25}\b(cyber|security)|\bsecurity\b.{0,25}cloud|infrastructure security|security infrastructure"),
    ("AI security", 82, r"\b(ai|ml|llm|agent|agentic|machine learning|genai)\b.{0,30}\b(cyber\w*|security|red team)|\b(cyber\w*|security|red team)\b.{0,30}\b(ai|ml|llm|agentic|machine learning)\b"),
    ("SOC / detection", 92, r"(?-i:\bC?SOC\b)|security operations|detection|incident response|threat|cyber ?defen[sc]e|blue team|\bsiem\b|forensic|malware"),
    ("AppSec", 87, r"app(lication)? ?sec|application security|product security|devsecops|software security|secure software|vulnerabilit|penetration|pentest|offensive security|red team|supply chain security"),
    ("General security", 80, r"cyber|\binfo(rmation)? ?sec|\bsecurity\b|identity (and|&) access|\biam\b|\bgrc\b"),
    ("Cloud / DevOps", 60, r"\bcloud\b|devops|site reliability|\bsre\b|platform engineer|infrastructure|systems engineer.{0,12}\bit\b"),
    ("Help desk", 36, r"help ?desk|desktop support|(\bit|technical|technology) support|service desk"),
    ("IT / network", 50, r"network (engineer|operations|admin|security)|system(s)? admin|information technology|\bIT\b"),
]
CATEGORIES = [(n, p, re.compile(rx if n.startswith("IT") else rx, 0 if n.startswith("IT") else re.I)) for n, p, rx in CATEGORIES]
IT_LOWER = re.compile(r"network (engineer|operations|admin)|systems? admin|information technology", re.I)

OFF_TOPIC = re.compile(r"physical (security|detection)|energy security|safety (and|&) security|roadway|national security|global security|nuclear science|systems and organizations? controls|security (guard|officer)|loss prevention|food security|social security|hardware|silicon|\bRTL\b|\bASIC\b|\bFPGA\b|\bDV\b|\bVLSI\b|circuit|design verification|building infrastructure|water infrastructure|transportation|civil|construction|bridge|clinical|pharma|marketing|recruit|\bsales\b|legal|accounting|audit\b(?!.*(it|cyber|security))", re.I)
GRAD_ONLY = re.compile(r"\bph\.?d\b|\bmba\b|doctoral|\bmaster'?s?\b|\bjd\b|new grad|\bgrad(uate)? (intern|student|co-?op)|high school", re.I)
UNDERGRAD = re.compile(r"bachelor|undergrad|\bb\.?s\.?\b", re.I)

FOREIGN = re.compile(r"\b(canada|toronto|vancouver|montreal|ottawa|waterloo|ontario|quebec|calgary|united kingdom|uk|england|london|scotland|ireland|dublin|belfast|germany|berlin|munich|france|paris|spain|madrid|barcelona|italy|netherlands|amsterdam|belgium|switzerland|zurich|poland|warsaw|krakow|romania|bucharest|sweden|stockholm|denmark|copenhagen|norway|finland|portugal|lisbon|czech\w*|prague|austria|vienna|hungary|budapest|greece|serbia|belgrade|ukraine|turkey|israel|tel aviv|singapore|japan|tokyo|china|shanghai|beijing|hong kong|taiwan|taipei|korea|seoul|australia|sydney|melbourne|new zealand|brazil|sao paulo|mexico(?! city, mo)|argentina|colombia|costa rica|chile|philippines|manila|malaysia|kuala lumpur|vietnam|thailand|bangkok|indonesia|jakarta|uae|dubai|saudi\w*|riyadh|egypt|south africa|nigeria|kenya|CAN|kanata|mississauga|emea|apac|latam|luxembourg|estonia|lithuania|bulgaria|sofia|cyprus)\b", re.I)
INDIA = re.compile(r"\b(india|bengaluru|bangalore|hyderabad|pune|mumbai|chennai|gurgaon|gurugram|noida|new delhi)\b", re.I)
STATE = r"(?:A[KLRZ]|C[AOT]|D[CE]|FL|GA|HI|I[ADLN]|K[SY]|LA|M[ADEINOST]|N[CDEHJMVY]|O[HKR]|PA|RI|S[CD]|T[NX]|UT|V[AT]|W[AIVY])"
US = re.compile(r"united states|\bU\.?S\.?A?\b|, " + STATE + r"\b")
STATE_NAME = (r"(?:Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|"
              r"Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|"
              r"New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|"
              r"Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming)")
# Some state codes are also country codes, so "Berlin, DE" is Germany and "Toronto, CA" is Canada
COUNTRY_CODE = (r"\b(?i:canada|toronto|vancouver|montreal|ottawa|waterloo|quebec|calgary|kanata|mississauga), CA\b|, (?i:ontario), CA\b|"
                r"\b(?i:germany|berlin|munich), DE\b|\b(?i:israel|tel aviv), IL\b|\b(?i:indonesia|jakarta), ID\b|"
                r"\b(?i:colombia), CO\b|\b(?i:argentina), AR\b")
# US towns named after foreign places, like "Vienna, VA". "Madrid, MD, ES" ends in a country, so it isn't one.
US_TOWN = re.compile(r"(?P<abroad>" + COUNTRY_CODE + r")|(?i:" + FOREIGN.pattern + r"), (?:(?P<st>" + STATE + r")\b(?!, (?!US|(?P=st)\b)[A-Z]{2}\b)|" + STATE_NAME + r"\b)")

SEASONS = r"(spring|summer|fall|autumn|winter)"
HOME = re.compile(r"san francisco|\bsf\b|bay area|san jose|oakland|pleasanton|palo alto|mountain view|sunnyvale|santa clara|menlo park|redwood city|fremont|san mateo|, IN\b|indianapolis|west lafayette|chicago|remote", re.I)
SKILLS = {"Microsoft Sentinel": r"sentinel", "KQL": r"\bkql\b|kusto", "SIEM": r"\bsiem\b", "SOAR": r"\bsoar\b", "Azure": r"\bazure\b",
          "Python": r"\bpython\b", "PowerShell": r"powershell", "Bash": r"\bbash\b|shell script", "Docker": r"docker|container",
          "Linux": r"\blinux\b", "incident response": r"incident response", "DNS": r"\bdns\b", "Wireshark": r"wireshark", "Nmap": r"\bnmap\b",
          "SQL": r"\bsql\b", "supply chain security": r"supply chain (security|risk|attack)|sbom|dependency", "LLMs": r"\bllms?\b|large language model",
          "pytest": r"pytest", "threat intel": r"threat intel"}
SKILLS = {k: re.compile(v, re.I) for k, v in SKILLS.items()}


GRAD_DESC = re.compile(r"pursuing (?:an? )?(?:graduate degree|M\.?S\.?\b|master|ph\.?\s?d|doctora)[^.;]{0,80}", re.I)


def grad_only(d):
    """True when the posting asks for a master's or PhD student and never mentions undergraduates."""
    m = GRAD_DESC.search(d)
    return bool(m) and not re.search(r"bachelor|undergrad|\bB\.?[SA]\.?\b|associate'?s", d, re.I)


def categorize(title):
    if OFF_TOPIC.search(title):
        return None
    for name, pts, rx in CATEGORIES:
        if rx.search(title) or (name.startswith("IT") and IT_LOWER.search(title)):
            return name, pts
    return None


def region(locations, country=None):
    """'us', 'india' or 'foreign'. Unknown counts as US so nothing is lost silently."""
    locs = [x for x in locations if x]
    locs = [x + ", Canada" if re.search(r", (ON|QC|BC|AB|NS|MB|SK)\b", x) else x for x in locs]
    # Some companies write places as "MYS - PETALING JAYA"
    locs = [("India, " if x[:3] == "IND" else "Canada, ") + x if re.match(r"(?!USA)[A-Z]{3} ?- ?[A-Z]", x) else x for x in locs]
    locs = [US_TOWN.sub(lambda m: m[0] if m["abroad"] else "United States", x) for x in locs]
    if country and not re.search(r"united states|india", country, re.I):
        return "foreign"
    if country and "united states" in country.lower():
        return "us"
    kinds = {"foreign" if FOREIGN.search(x) else "india" if INDIA.search(x) else "us" for x in locs} or {"us"}
    if any(US.search(x) and not FOREIGN.search(x) and not INDIA.search(x) for x in locs):
        return "us"
    return "us" if "us" in kinds else "india" if "india" in kinds else "foreign"


def seasons_2027(s):
    """Which 2027 seasons a text names: 'Fall 2027', 'Spring & Summer 2027', '2027 Spring'."""
    s = s.lower()
    found = set()
    for m in re.finditer(SEASONS + r"(?:(?:\s*(?:-|–|—|/|&|,|and|or|to)\s*|\s+)" + SEASONS + r")?(?:\s+(?:semester|term|of))?,?\s+2027\b", s):
        found |= {x for x in m.groups() if x}
    found |= set(re.findall(r"\b2027\s+" + SEASONS, s))
    return {"fall" if x == "autumn" else x for x in found}


def without_grad_dates(d):
    """'Graduating Fall 2027 or Spring 2028' is about the student, not when the job runs."""
    return re.sub(r"(graduat|enrolled|degree|class of|completion|completing)[^.;•]{0,140}", " ", d, flags=re.I)


def wrong_term(r):
    """Reason the role isn't for 2027, or None. Spring, summer and fall 2027 are all fine."""
    t = r["title"]
    if r["terms"]:
        return None if any("2027" in x for x in r["terms"]) else "term: " + ", ".join(r["terms"])
    if seasons_2027(t):
        return None
    years = set(re.findall(r"\b20(2[4-9])\b", t))
    if years:
        return None if "27" in years else "year in title"
    d = without_grad_dates(r["desc"])
    pairs = {(s.lower(), y) for s, y in re.findall(SEASONS + r"(?: of)?,? (20\d\d)", d, re.I)}
    if pairs and "2027" not in r["desc"]:
        return "description is for another year"
    return None


def term_flag(r):
    """Label roles that would mean missing classes."""
    label = " ".join([r["title"], *r["terms"]])
    got = seasons_2027(label)
    m = re.search(r"\b(jan|feb|mar|aug|sep|oct)\w*\.?\s*(?:20\d\d)?\s*(?:-|–|—|to|through)\s*(?:mar|apr|may|jun|jul|aug|sep|oct|nov|dec)", label, re.I)
    if not got and m:
        got = {"spring" if m[1].lower() in ("jan", "feb", "mar") else "fall"}
    if not got and "summer" not in label.lower():
        got = {x.lower() for x in re.findall(r"\b" + SEASONS + r"\b", label, re.I)} or seasons_2027(without_grad_dates(r["desc"]))
    if got and "summer" not in got:
        return "/".join(sorted(got)).upper() + " 2027, you'd miss a semester"
    if got == {"spring", "summer"}:
        return "spring + summer 2027, you may miss a semester"
    return "co-op, check the dates" if re.search(r"\bco-?op\b", label, re.I) else None


def needs_active_clearance(d):
    m = re.search(r"(active|current)\b.{0,40}\b(clearance|ts/sci|top secret)|must (already )?(have|hold|possess).{0,40}clearance", d, re.I)
    if not m:
        return False
    return not re.search(r"(ability|able|eligib\w+|willing\w*)\b.{0,60}(obtain|clearance|get)|obtain.{0,30}clearance", d, re.I)


# ---------- what the posting asks for ----------

ME = (2028, 5)  # expected graduation
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
SEASON_END = {"winter": (12, 12), "spring": (4, 6), "summer": (6, 8), "fall": (9, 12), "autumn": (9, 12)}
WHEN = re.compile(r"(?:\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?|\b(winter|spring|summer|fall|autumn))?(?:\s+of)?,?\s*\b(20(?:2[6-9]|3[0-2]))\b", re.I)


def grad_window(d):
    """(earliest, latest) graduation the posting accepts as (year, month), or None. Only reads clear wording."""
    d = re.sub(r"\b(20)(\d) (\d)\b", r"\1\2\3", d)  # some sites split years: "202 7"
    for m in re.finditer(r"([^.;•]{0,60})((?:graduat(?:e|es|ing|ion)|class of)\b[^.;•]{0,130})", d, re.I):
        before, x = m[1], m[2]
        if re.search(r"graduate (degree|student|program|school)|not eligible|must apply|need to apply|in (these|the following)", x, re.I) or re.search(r"\bif you\b|students who $", before, re.I):
            continue
        found = []
        for w in WHEN.finditer(x):
            y = int(w[3])
            lo, hi = (MONTHS[w[1].lower()],) * 2 if w[1] else SEASON_END[w[2].lower()] if w[2] else (1, 12)
            if not w[1] and not w[2] and re.search(r"\b(summer|fall|spring) internship|internship$", x[:w.start()], re.I):
                continue
            found.append(((y, lo), (y, hi), w))
        if not found:
            continue
        lo, hi = min(f[0] for f in found), max(f[1] for f in found)
        tail = x[found[-1][2].end():][:25]
        if re.search(r"or (later|after|beyond)|or later|and (later|beyond)|onwards?", tail, re.I) or re.search(r"no earlier than|on or after|\bafter\b", x[:found[0][2].start()], re.I):
            hi = (2099, 12)
        elif re.search(r"or (earlier|before|sooner)", tail, re.I) or re.search(r"no later than|\bby\b|\bbefore\b", x[:found[0][2].start()], re.I):
            lo = (2000, 1)
        return lo, hi
    return None


def show_when(w):
    names = {v: k.title() for k, v in MONTHS.items()}
    lo, hi = w
    f = lambda t: f"{names[t[1]]} {t[0]}"
    if hi[0] == 2099:
        return f(lo) + " or later"
    if lo[0] == 2000:
        return "by " + f(hi)
    return (str(lo[0]) if lo[0] == hi[0] else f"{lo[0]}-{hi[0]}") if lo[1] == 1 and hi[1] == 12 else f(lo) + " to " + f(hi) if lo != hi else f(lo)


def pay(d):
    """'$40-45/hr' when the posting gives a believable hourly rate."""
    n = r"\$\s?(\d{2,3}(?:\.\d{1,2})?)"
    for m in re.finditer(n + r"(?:\s*(?:USD)?\s*(?:/|per )?\s*(?:hr|hour)?)?\s*(?:-|–|—|to)\s*" + n + r"(?![,\d]|\s?(?:k|billion|million|b\b|m\b))", d, re.I):
        a, b = float(m[1]), float(m[2])
        if 12 <= a <= b <= 150 and re.search(r"hour|/\s?hr|hourly", d[max(0, m.start() - 160):m.end() + 60], re.I):
            return f"${a:g}-{b:g}/hr" if a < b else f"${a:g}/hr"
    m = re.search(n + r"\s*(?:USD)?\s*(?:/|per |an )\s*(?:hr|hour)", d, re.I)
    return f"${float(m[1]):g}/hr" if m and 12 <= float(m[1]) <= 150 else None


def closes(d):
    """A stated closing date, as written."""
    m = re.search(r"(?:deadline(?: to apply)?|apply by|applications? (?:window )?(?:will )?(?:close[sd]?|due|accepted (?:through|until)))[^.;]{0,40}?"
                  r"((?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2}(?:st|nd|rd|th)?,? 202[67]|\d{1,2}/\d{1,2}/(?:20)?2[67])", d, re.I)
    return m[1] if m else None


def requirements(d):
    """Reads the posting itself. Returns (points, notes, doesn't_fit)."""
    notes, pts, out = [], 0, False
    w = grad_window(d)
    if w:
        fits = w[0] <= ME <= w[1]
        pref = re.search(r"prefer[^.;•]{0,60}graduat|graduat[^.;•]{0,120}prefer|desired[^.;•]{0,40}graduat", d, re.I)
        notes.append(("GRAD DATE FITS: " if fits else "GRAD DATE PREFERENCE: " if pref else "GRAD DATE DOESN'T FIT: ") + show_when(w))
        pts += 5 if fits else -10 if pref else 0
        out = not fits and not pref
    gpa = re.search(r"(?:\b([23]\.\d{1,2})\b[^.;•]{0,40}(?:GPA|grade point)|(?:GPA|grade point average)[^;•]{0,45}?\b([23]\.\d{1,2})\b)", d)
    if gpa:
        near = d[max(0, gpa.start() - 40):gpa.end() + 40]
        notes.append(f"{gpa[1] or gpa[2]} GPA " + ("preferred" if re.search(r"prefer|desire", near, re.I) else "required"))
    years = re.search(r"\b([2-9])\+?\s*(?:or more )?years?(?:'|’)?(?: of)?(?: \w+){0,3} experience", d, re.I)
    if years and not re.search(r"\b(we|our|company|team)\b", d[max(0, years.start() - 60):years.start()], re.I):
        notes.append(f"asks for {years[1]}+ years of experience")
        pts -= 10
    if re.search(r"must be (?:at least )?21\b|21 years (?:of age|or older)", d, re.I):
        notes.append("must be 21")
        pts -= 10
    p, c = pay(d), closes(d)
    if c:
        notes.insert(0, "CLOSES " + c)
    if p:
        notes.append(p)
    return pts, notes, out


def judge(r, now=None):
    """Returns ('skip', reason) or ('keep', info)."""
    now = now or datetime.now(timezone.utc)
    cat = categorize(r["title"])
    if not cat:
        return "skip", "not a target role"
    name, pts = cat
    title, d = r["title"], r["desc"]
    if GRAD_ONLY.search(title) and not UNDERGRAD.search(title):
        return "skip", "graduate-only"
    if r["degrees"] and not any("achelor" in str(x) or "ssociate" in str(x) for x in r["degrees"]):
        return "skip", "graduate-only"
    bad = wrong_term(r)
    if bad:
        return "skip", bad
    where = region(r["locations"], r.get("country"))
    if where == "foreign":
        return "skip", "outside US/India"
    if grad_only(d):
        return "skip", "graduate-only"
    if needs_active_clearance(d):
        return "skip", "active clearance required"

    flags = [term_flag(r)] if term_flag(r) else []
    hits = [k for k, rx in SKILLS.items() if rx.search(d)]
    extra, notes, doesnt_fit = requirements(d)
    pts += extra
    flags = notes[:1] * notes[0].startswith("CLOSES") + flags + notes[notes[0].startswith("CLOSES"):] if notes else flags
    if len(d) > 200:
        flags.append("wants: " + ", ".join(hits[:6]) if hits else "none of your main tools mentioned")
    else:
        flags.append("COULDN'T READ POSTING, scored on title")
    pts += min(len(hits), 5) * 2
    if any(HOME.search(x) for x in r["locations"]):
        pts += 3
    if re.search(r"research (scientist|intern|engineer)|scientist", title, re.I):
        pts -= 15
    if name == "Cloud / DevOps" and re.search(r"\b(ml|ai|machine learning|data)\b", title, re.I):
        pts -= 10
    if where == "india":
        pts = min(pts, 40)
        flags.append("India")
    if re.search(r"u\.?s\.? citizen|citizenship", d, re.I):
        flags.append("US citizens only (you qualify)")
    if re.search(r"clearance", d, re.I):
        flags.append("clearance mentioned")
    if "2027" not in title + d + " ".join(r["terms"]):
        flags.append("check it's for 2027")
    age = None
    if r["posted"]:
        age = (now - datetime.fromisoformat(r["posted"])).total_seconds() / 86400
        if age > 180:
            flags.append("reused posting with an old date, still open" if r["verified"] else "very old date, may be closed")
            pts = min(pts, 70)
        elif age > 14:
            flags.append("posted a while ago")
    if not r["verified"]:
        flags.append("date from a list, not confirmed")
    if doesnt_fit:
        pts = min(pts, 45)
    tier = "Strong" if pts >= 83 else "Medium" if pts >= 55 else "Weak"
    return "keep", dict(category=name, score=min(pts, 100), tier=tier, flags=flags, matched=hits, age_days=age)


# ---------- outreach ----------

PITCH = {
    "blue": "built a Microsoft Sentinel detection and auto-blocking pipeline in Azure",
    "app": "measured how often AI coding tools suggest packages missing from PyPI and reported 17 to PyPI Security",
    "ai": "tested 7 AI models for fake package suggestions and reported 17 names to PyPI Security",
}
SHORT = {"blue": "built a Sentinel detection pipeline in Azure", "app": "researched AI-driven supply chain risk", "ai": "researched AI package hallucinations"}


def lane(category):
    return {"AppSec": "app", "AI security": "ai"}.get(category, "blue")


# Which resume to send. Anything not listed gets General.
RESUME = {"Cloud security": "Cloud", "Cloud / DevOps": "Cloud", "SOC / detection": "SOC", "AppSec": "AppSec", "AI security": "AppSec"}


def connection_note(company, title, category):
    """LinkedIn invitation note. Free accounts are capped at 200 characters."""
    k = lane(category)
    t = re.sub(r"\s*[-–(,|].*$", "", title).strip() or title
    for body in (f"Hi [Name], I'm applying for {company}'s {t} role. I'm a Purdue cybersecurity student and {SHORT[k]}. Would love to connect!",
                 f"Hi [Name], I'm applying to intern at {company}. I'm a Purdue cybersecurity student and {SHORT[k]}. Would love to connect!",
                 f"Hi [Name], I'm a Purdue cybersecurity student and {SHORT[k]}. I'm applying to intern with you and would love to connect!"):
        if len(body) <= 200:
            return body
    return body[:200]


def message(company, title, category):
    return (f"Hi [Name], I'm applying for the {title} role at {company}. I'm a cybersecurity student at Purdue, and I {PITCH[lane(category)]}. "
            f"If you're the right person for this role, I'd love to know what the team looks for. If not, could you point me to who is? Thank you!")
