"""Where roles come from. Every function returns a list of plain dicts ("raw roles").

Only public endpoints are used. Nothing here logs in to anything.
"""
import html
import http.client
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from datetime import datetime, timezone

UA = "internship-radar (personal internship search; github actions)"
SIMPLIFY = "https://raw.githubusercontent.com/SimplifyJobs/Summer2027-Internships/dev/.github/scripts/listings.json"
VANSH = "https://raw.githubusercontent.com/vanshb03/Summer2027-Internships/dev/.github/scripts/listings.json"
ZSHAH = "https://raw.githubusercontent.com/zshah101/Automated-List-Of-Summer-2027-and-Fall-2026-Tech-Internships/HEAD/README.md"
ZERO2SUDO = "https://raw.githubusercontent.com/officialjackliu/zero2sudo-jobs/main/jobs.json"

INTERN = re.compile(r"\bintern(s|ship|ships)?\b|\bco-?op\b|\bsummer (analyst|associate|student)\b", re.I)


def get(url, body=None, headers=None, timeout=25):
    h = {"User-Agent": UA, "Accept": "application/json"}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    h.update(headers or {})
    return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=h), timeout=timeout)


def get_json(url, body=None):
    with get(url, body) as r:
        return json.load(r)


def text(s):
    s = html.unescape(html.unescape(s or ""))
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", s.replace("\u200b", "")).strip()


def iso(v):
    """Turn whatever date a source uses into an ISO UTC string, or None."""
    if not v:
        return None
    try:
        if isinstance(v, (int, float)):
            if v > 1e11:
                v /= 1000
            return datetime.fromtimestamp(v, timezone.utc).isoformat()
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        return d.astimezone(timezone.utc).isoformat()
    except ValueError:
        return None


def role(company, title, url, locations=(), posted=None, source="", desc="", deadline=None,
         terms=(), degrees=(), verified=False, detail=None):
    return dict(company=text(company), title=text(title), url=url,
                locations=[text(x) for x in locations if x], posted=posted, source=source,
                desc=desc, deadline=deadline, terms=list(terms), degrees=list(degrees),
                verified=verified, detail=detail)


# ---------- company job boards (dates come straight from the company) ----------

def greenhouse(slug, name):
    d = get_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs")
    return [role(name or j.get("company_name") or slug, j["title"], j["absolute_url"],
                 [(j.get("location") or {}).get("name")], iso(j.get("first_published")), "Greenhouse",
                 deadline=j.get("application_deadline"), verified=True, detail=["greenhouse", slug, str(j["id"])])
            for j in d["jobs"] if INTERN.search(j["title"])]


def ashby(slug, name):
    d = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{urllib.parse.quote(urllib.parse.unquote(slug))}")
    return [role(name or slug, j["title"], j["jobUrl"],
                 [j.get("location")] + [x.get("location") for x in j.get("secondaryLocations") or []],
                 iso(j.get("publishedAt")), "Ashby", desc=j.get("descriptionPlain") or "", verified=True)
            for j in d["jobs"]
            if j.get("isListed", True) and (INTERN.search(j["title"]) or j.get("employmentType") == "Intern")]


def lever(slug, name):
    d = get_json(f"https://api.lever.co/v0/postings/{slug}?mode=json")
    out = []
    for j in d:
        cat = j.get("categories") or {}
        if not (INTERN.search(j["text"]) or "intern" in (cat.get("commitment") or "").lower()):
            continue
        desc = " ".join([j.get("descriptionPlain") or "", j.get("additionalPlain") or ""]
                        + [text(x.get("content")) for x in j.get("lists") or []])
        out.append(role(name or slug, j["text"], j["hostedUrl"], cat.get("allLocations") or [cat.get("location")],
                        iso(j.get("createdAt")), "Lever", desc=desc, verified=True))
    return out


def workday(ref, name, query="security intern"):
    tenant, host, site = ref.split("/")
    base = f"https://{tenant}.{host}.myworkdayjobs.com"
    d = get_json(f"{base}/wday/cxs/{tenant}/{site}/jobs",
                 {"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": query})
    return [role(name or tenant, j["title"], f"{base}/{site}{j['externalPath']}", [j.get("locationsText")], None,
                 "Workday", detail=["workday", ref, j["externalPath"]])
            for j in d.get("jobPostings", []) if j.get("title") and INTERN.search(j["title"])]


def smartrecruiters(slug, name):
    out, start = [], 0
    while start < 300:
        d = get_json(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?q=intern&limit=100&offset={start}")
        for j in d["content"]:
            if INTERN.search(j["name"]) or (j.get("typeOfEmployment") or {}).get("id") == "intern":
                code = (j.get("location") or {}).get("country") or ""
                out.append(role(name or slug, j["name"], f"https://jobs.smartrecruiters.com/{slug}/{j['id']}",
                                [(j.get("location") or {}).get("fullLocation")], iso(j.get("releasedDate")),
                                "SmartRecruiters", verified=True, detail=["smartrecruiters", slug, str(j["id"])]))
                out[-1]["country"] = {"us": "United States", "in": "India", "": None}.get(code.lower(), code)
        start += 100
        if start >= d["totalFound"]:
            break
    return out


BOARDS = {"greenhouse": greenhouse, "ashby": ashby, "lever": lever, "workday": workday, "smartrecruiters": smartrecruiters}


# ---------- shared lists (leads only: their dates can't be trusted) ----------

def cached(url, etags):
    """Fetch a list only if it changed since last run. Returns None when unchanged."""
    try:
        with get(url, headers={"If-None-Match": etags[url]} if url in etags else None, timeout=60) as r:
            body, tag = r.read().decode("utf-8", "replace"), r.headers.get("ETag")
    except urllib.error.HTTPError as e:
        if e.code == 304:
            return None, None
        raise
    return body, tag


def listings(body, source):
    out = []
    for x in json.loads(body):
        if not (x.get("active") and x.get("is_visible", True)):
            continue
        t = x["title"] if INTERN.search(x["title"]) else x["title"] + " (Intern)"
        out.append(role(x["company_name"], t, x["url"], x.get("locations") or [], iso(x.get("date_posted")), source,
                        terms=[t for t in x.get("terms") or [] if t != "N/A"], degrees=x.get("degrees") or [],
                        detail=detail_from_url(x["url"])))
    return out


def zshah(body):
    out = []
    for line in body.splitlines():
        m = re.search(r"\[Apply\]\((https?://[^)\s]+)\)", line)
        if not m or not line.startswith("|"):
            continue
        c = [x.strip() for x in line.strip().strip("|").split("|")]
        if len(c) < 4:
            continue
        flagged = "🇺🇸" in c[1]
        title = re.sub(r"[🇺🇸🛂🆕]", "", c[1]).strip()
        if INTERN.search(title):
            out.append(role(re.sub(r"[✓*]", "", c[0]), title, m[1], [c[3]], None, "zshah101 list",
                            desc="U.S. citizenship or clearance flagged by list. " if flagged else "",
                            detail=detail_from_url(m[1])))
    return out


def zero2sudo(body):
    """Daily community list of what @zero2sudo shared. Titles start with the company name, so drop it."""
    out = []
    for x in json.loads(body):
        t = x["position"]
        if x.get("type") != "internship" or not x.get("apply_url") or not INTERN.search(t):
            continue
        if t.lower().startswith(x["company"].lower() + " "):
            t = t[len(x["company"]):].strip()
        url = re.sub(r"[?&]utm_source=zero2sudo", "", x["apply_url"])
        out.append(role(x["company"], t, url, [x.get("location")],
                        iso(x.get("date_seen")), "zero2sudo list", detail=detail_from_url(url)))
    return out


# ---------- single postings: read the full text and confirm it is still open ----------

def detail_from_url(url):
    m = re.match(r"https?://(?:job-boards|boards)\.greenhouse\.io/([\w-]+)/jobs/(\d+)", url)
    if m:
        return ["greenhouse", m[1], m[2]]
    m = re.match(r"https?://jobs\.lever\.co/([^/?]+)/([0-9a-f-]{36})", url)
    if m:
        return ["lever", m[1], m[2]]
    m = re.match(r"https?://jobs\.ashbyhq\.com/([^/?]+)/([0-9a-f-]{36})", url)
    if m:
        return ["ashby", m[1], m[2]]
    m = re.match(r"https?://(?:jobs|careers)\.smartrecruiters\.com/(?:oneclick-ui/company/)?([^/?]+)/(?:publication/|job/)?(\d{9,})", url)
    if m:
        return ["smartrecruiters", m[1], m[2]]
    m = re.match(r"https?://([\w-]+)\.(wd\d+)\.myworkdayjobs\.com/(?:[a-zA-Z]{2}-[a-zA-Z]{2}/)?([^/?]+)(/job/[^?]+)", url)
    if m:
        return ["workday", f"{m[1]}/{m[2]}/{m[3]}", m[4]]
    return None


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def expand(url):
    """vanshb03's list uses short links. Swap in the company's own link, without the tracking tags."""
    if "//go.vansh.nyc/" not in url:
        return url
    try:
        urllib.request.build_opener(NoRedirect).open(
            urllib.request.Request(url, headers={"User-Agent": UA}), timeout=20).close()
    except urllib.error.HTTPError as e:
        real = e.headers.get("Location") or ""
        if real.startswith("http"):
            p = urllib.parse.urlsplit(real)
            q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query) if not k.startswith("utm_") and k != "ref"]
            return urllib.parse.urlunsplit(p._replace(query=urllib.parse.urlencode(q)))
    except OSError:
        pass
    return url


GONE = re.compile(r"no longer (accepting applications|available)|this (job|position) (has been|is) (closed|filled)|position has either been filled", re.I)


def job_posting(page):
    """Most company career pages carry a machine-readable copy of the job (schema.org JobPosting)."""
    for m in re.finditer(r"<script[^>]*ld\+json[^>]*>(.*?)</script>", page, re.S | re.I):
        try:
            todo = [json.loads(m[1].strip(), strict=False)]
        except ValueError:
            continue
        while todo:
            x = todo.pop()
            if isinstance(x, list):
                todo += x
            elif isinstance(x, dict):
                if "JobPosting" in str(x.get("@type")):
                    return " ".join(text(str(x.get(k) or "")) for k in ("description", "qualifications", "responsibilities"))
                todo += x.get("@graph") or []
    return ""


def read_page(url):
    """Description from a company's own career page, or from Oracle's public job feed. '' if it can't be read, None if closed."""
    p = urllib.parse.urlsplit(url)
    m = re.search(r"/sites/([^/]+)/(?:.*/)?job/(\d+)", p.path)
    if "oraclecloud.com" in p.netloc and m:
        d = get_json(f"https://{p.netloc}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails?expand=all&onlyData=true"
                     f"&finder=ById;Id=%22{m[2]}%22,siteNumber={m[1]}")
        if not d["items"]:
            return None
        return " ".join(text(d["items"][0].get(k)) for k in ("ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr"))
    with get(url, headers={"Accept": "text/html"}) as resp:
        body = resp.read(6_000_000)
    if body[:2] == b"\x1f\x8b":
        body = zlib.decompressobj(31).decompress(body)
    page = body.decode("utf-8", "replace")
    m = re.search(r'"Description":"((?:[^"\\]|\\.)*)"', page) if "ultipro.com" in p.netloc else None
    found = text(json.loads('"' + m[1] + '"')) if m else job_posting(page)
    if found:
        return found
    seen = text(re.sub(r"<(script|style|noscript|svg|header|footer|nav)\b.*?</\1>", " ", page, flags=re.S | re.I))
    if GONE.search(seen):
        return None
    return seen if len(seen) > 1200 else ""


def fill_detail(r, tries=3):
    """Read the posting, trying again if the site was busy. Returns False if the job is gone."""
    for i in range(tries):
        if not fill_once(r):
            return False
        if r["desc"] or (r["detail"] or [""])[0] == "workday":  # Workday refuses cloud servers; hammering it won't help
            break
        time.sleep(2 * (i + 1))
    return True


def fill_once(r):
    r["url"] = expand(r["url"])
    r["detail"] = r["detail"] or detail_from_url(r["url"])
    if not r["detail"]:
        try:
            found = read_page(r["url"])
        except urllib.error.HTTPError as e:
            return e.code not in (404, 410)
        except (OSError, ValueError, KeyError, TypeError, zlib.error, http.client.HTTPException):
            return True
        if found is None:
            return False
        r["desc"] += found
        return True
    kind, a, b = r["detail"]
    try:
        if kind == "greenhouse":
            j = get_json(f"https://boards-api.greenhouse.io/v1/boards/{a}/jobs/{b}")
            r["desc"] += text(j.get("content"))
            r["posted"] = iso(j.get("first_published")) or r["posted"]
            r["deadline"] = j.get("application_deadline") or r["deadline"]
            r["locations"] = [(j.get("location") or {}).get("name") or ""] if not r["locations"] else r["locations"]
        elif kind == "lever":
            j = get_json(f"https://api.lever.co/v0/postings/{a}/{b}")
            r["desc"] += " ".join([j.get("descriptionPlain") or ""] + [text(x.get("content")) for x in j.get("lists") or []])
            r["posted"] = iso(j.get("createdAt")) or r["posted"]
        elif kind == "ashby":
            hit = [j for j in get_json(f"https://api.ashbyhq.com/posting-api/job-board/{a}")["jobs"] if j["id"] == b]
            if not hit:
                return False
            r["desc"] += hit[0].get("descriptionPlain") or ""
            r["posted"] = iso(hit[0].get("publishedAt")) or r["posted"]
        elif kind == "workday":
            tenant, host, site = a.split("/")
            j = get_json(f"https://{tenant}.{host}.myworkdayjobs.com/wday/cxs/{tenant}/{site}{b}")["jobPostingInfo"]
            r["desc"] += text(j.get("jobDescription"))
            r["posted"] = iso(j.get("startDate")) or r["posted"]
            r["deadline"] = j.get("endDate") or r["deadline"]
            r["locations"] = [j.get("location") or ""] + (j.get("additionalLocations") or [])
            r["country"] = (j.get("country") or {}).get("descriptor")
        elif kind == "smartrecruiters":
            j = get_json(f"https://api.smartrecruiters.com/v1/companies/{a}/postings/{b}")
            if j.get("active") is False:
                return False
            r["title"] = text(j.get("name")) or r["title"]
            r["desc"] += " ".join(text(x.get("text")) for x in j["jobAd"]["sections"].values() if isinstance(x, dict))
            r["posted"] = iso(j.get("releasedDate")) or r["posted"]
            r["locations"] = [(j.get("location") or {}).get("fullLocation") or ""]
        r["verified"] = True
    except urllib.error.HTTPError as e:
        if e.code in (404, 410) or (e.code == 403 and kind == "workday"):  # Workday answers 403 for jobs taken down
            return False
    except (OSError, ValueError, KeyError):
        pass  # network trouble: keep the lead, just unverified
    return True
