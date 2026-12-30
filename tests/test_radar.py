import sys
import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import radar
import scoring
import sources

NOW = datetime(2026, 12, 21, tzinfo=timezone.utc)


def judge(title, desc="", loc="Austin, TX", **kw):
    return scoring.judge(sources.role("Acme", title, "https://x.co/1", [loc], desc=desc, **kw), NOW)


class Scoring(unittest.TestCase):
    def test_ranking_follows_preferences(self):
        order = ["Cloud Security Intern", "SOC Analyst Intern", "Application Security Intern", "AI Security Intern",
                 "Cybersecurity Intern", "DevOps Intern", "IT Intern", "Help Desk Intern"]
        scores = [judge(t)[1]["score"] for t in order]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_false_friends_are_skipped(self):
        for t in ["Hardware Intern, AI HW & SoC", "Physical Security Intern", "Energy Security Policy Intern",
                  "Marketing Intern", "Security Guard Intern", "Software Engineer Intern"]:
            self.assertEqual(judge(t)[0], "skip", t)

    def test_us_towns_with_foreign_names(self):
        for loc in ["Vienna, VA", "Dublin, OH", "Dublin, CA", "Paris, TX", "Vancouver, WA", "Melbourne, FL", "Melbourne, Florida",
                    "Waterloo, IA", "Warsaw, IN", "Berlin, CT", "New London, CT", "Little Canada, MN", "Vienna, VA, USA",
                    "Ontario, CA", "Riverside-San Bernardino-Ontario, CA, CA"]:
            self.assertEqual(scoring.region([loc]), "us", loc)
        for loc in ["Vienna, Austria", "Dublin, Ireland", "Paris", "Berlin, DE", "Toronto, CA", "Toronto, Ontario, CA", "Hamilton, Ontario, CA",
                    "Vancouver, BC", "Waterloo, ON", "Tel Aviv, IL", "Jakarta, ID", "Madrid, MD, ES", "London, UK"]:
            self.assertEqual(scoring.region([loc]), "foreign", loc)
        self.assertEqual(scoring.region(["Bangalore, IN"]), "india")

    def test_wrong_term_and_degree(self):
        for t in ["Cybersecurity Intern - Fall 2026", "Cybersecurity Intern Summer 2026", "PhD Security Intern"]:
            self.assertEqual(judge(t)[0], "skip", t)
        self.assertEqual(judge("Cybersecurity Intern", terms=["Spring 2026"])[0], "skip")
        self.assertEqual(judge("Cybersecurity Intern (Summer 2027)")[0], "keep")

    def test_fall_2027_is_kept_and_labelled(self):
        for r in (judge("Cybersecurity Co-op - Fall 2027"), judge("Cybersecurity Co-op", terms=["Fall 2027"])):
            self.assertEqual(r[0], "keep")
            self.assertIn("FALL 2027, you'd miss a semester", r[1]["flags"])
        for t, want in (("Cyber Co-op Spring 2027", "SPRING 2027, you'd miss a semester"), ("Cyber Co-op (Spring - Summer 2027)", "spring + summer 2027, you may miss a semester")):
            self.assertIn(want, judge(t)[1]["flags"])
        self.assertFalse(any("semester" in f for f in judge("Cyber Intern Summer 2027")[1]["flags"] + judge("Cyber Intern (May - August 2027)")[1]["flags"]))
        self.assertIn("co-op, check the dates", judge("Cybersecurity Co-op")[1]["flags"])

    def test_graduation_dates_are_not_job_dates(self):
        v, info = judge("Security Engineering Intern", "Currently enrolled Bachelors candidate. Graduating Spring 2028 or Fall 2027.")
        self.assertEqual(v, "keep")
        self.assertFalse(any("semester" in f for f in info["flags"]))

    def test_month_ranges_and_old_dates(self):
        self.assertEqual(judge("SOC Analyst, Full-time Internship (Jan - June 2026)")[0], "skip")
        self.assertIn("SPRING 2027, you'd miss a semester", judge("SOC Analyst, Full-time Internship (Jan - June 2027)")[1]["flags"])
        self.assertEqual(judge("Cyber Intern (May - August 2027)")[0], "keep")
        info = judge("SOC Intern", posted="2022-08-03T00:00:00+00:00")[1]
        self.assertNotEqual(info["tier"], "Strong")
        self.assertTrue(any("old date" in f for f in info["flags"]))
        self.assertEqual(judge("Summer 2027 CSOC Internship")[1]["category"], "SOC / detection")

    def test_clearance(self):
        self.assertEqual(judge("Cyber Intern", "Must have an active Secret clearance.")[0], "skip")
        self.assertEqual(judge("Cyber Intern", "Active clearance or ability to obtain a clearance.")[0], "keep")

    def test_places(self):
        self.assertEqual(judge("Cyber Intern", loc="Toronto, ON, Canada")[0], "skip")
        self.assertEqual(judge("Cyber Intern", loc="Kanata, ON")[0], "skip")
        self.assertEqual(judge("Cyber Intern", loc="MYS - PETALING JAYA")[0], "skip")
        self.assertEqual(judge("Cyber Intern", loc="USA - AUSTIN")[0], "keep")
        self.assertEqual(judge("Cyber Intern", loc="Indianapolis, IN")[0], "keep")
        self.assertEqual(judge("Cyber Intern", loc="Bengaluru, India")[1]["tier"], "Weak")

    def test_resume_choice(self):
        pick = lambda t: radar.to_row(sources.role("Acme", t, "https://x.co/1"), judge(t)[1], NOW)["resume"]
        self.assertEqual([pick(t) for t in ("Cloud Security Intern", "DevOps Intern", "SOC Intern", "Application Security Intern", "AI Security Intern",
                                            "Cybersecurity Intern", "IT Intern")], ["Cloud", "Cloud", "SOC", "AppSec", "AppSec", "General", "General"])

    def test_linkedin_note_fits(self):
        for c in ["Acme", "A Very Long Company Name Holdings International Group"]:
            for cat in ["Cloud security", "AppSec", "AI security"]:
                self.assertLessEqual(len(scoring.connection_note(c, "Cybersecurity Operations and Engineering Intern", cat)), 200)


class Dedupe(unittest.TestCase):
    def test_reposts_match(self):
        self.assertEqual(radar.name_key("Acme, Inc.", "Cyber Intern (Summer 2027)"), radar.name_key("Acme", "Cyber Intern"))

    def test_same_job_from_list_and_board(self):
        u = "https://job-boards.greenhouse.io/braze/jobs/8494675"
        a = sources.role("Braze", "x", u, detail=sources.detail_from_url(u))
        b = sources.role("Braze", "x", "https://braze.com/jobs", detail=["greenhouse", "braze", "8494675"])
        self.assertEqual(radar.url_key(a), radar.url_key(b))

    def test_smartrecruiters_links_match_board(self):
        want = ["smartrecruiters", "LinkedIn3", "744000166069249"]
        for u in ("https://jobs.smartrecruiters.com/LinkedIn3/744000166069249",
                  "https://jobs.smartrecruiters.com/LinkedIn3/744000166069249-security-intern?oga=true"):
            self.assertEqual(sources.detail_from_url(u), want)

    def test_zero2sudo_list(self):
        rows = sources.zero2sudo(json.dumps([
            {"company": "Braze", "position": "Braze Application Security Internship", "type": "internship", "location": "New York, NY",
             "date_seen": "2026-12-21", "apply_url": "https://job-boards.greenhouse.io/braze/jobs/8494675?utm_source=zero2sudo"},
            {"company": "Shield", "position": "Engineer II", "type": "new_grad", "apply_url": "https://x.co"}]))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "Application Security Internship")
        self.assertEqual(radar.url_key(rows[0]), "greenhouse:8494675")

    def test_zero2sudo_job_number_match(self):
        r = sources.role("HPE", "Cloud Intern", "https://careers.hpe.com/job/1216079/Cloud", source="zero2sudo list")
        self.assertTrue(radar.same_job_number(r, ["workday:/job/Spring/Cloud-Intern_1216079"]))
        self.assertFalse(radar.same_job_number(r, ["workday:/job/Spring/Cloud-Intern_91216079"]))


class Reading(unittest.TestCase):
    def test_job_posting_block(self):
        page = '<script type="application/ld+json">{"@graph":[{"@type":"JobPosting","description":"&lt;p&gt;Watch the SIEM&lt;/p&gt;"}]}</script>'
        self.assertIn("Watch the SIEM", sources.job_posting(page))

    def test_grad_only(self):
        self.assertEqual(judge("Security Intern", "Currently pursuing a graduate degree in Computer Science.")[0], "skip")
        self.assertEqual(judge("Security Intern", "Currently pursuing a Master's or Bachelor's degree.")[0], "keep")


class Requirements(unittest.TestCase):
    def test_grad_dates(self):
        for d, want in (("Must have an expected graduation date of December 202 7 - June 202 8 .", ((2027, 12), (2028, 6))),
                        ("working towards a Bachelor's degree and graduating in 2030.", ((2030, 1), (2030, 12))),
                        ("Must graduate December 2027 or later", ((2027, 12), (2099, 12))),
                        ("If you are graduating with your bachelor's degree in Spring 2027 you must apply elsewhere", None),
                        ("starting a graduate degree program in Fall 2027", None)):
            self.assertEqual(scoring.grad_window(d), want, d)

    def test_wrong_grad_year_is_capped_and_labelled(self):
        v, i = judge("Threat Intelligence Intern Summer 2027", "Python and Linux. Currently enrolled and graduating in 2030." + " x" * 200)
        self.assertEqual((v, i["tier"]), ("keep", "Weak"))
        self.assertTrue(any(f.startswith("GRAD DATE DOESN'T FIT: 2030") for f in i["flags"]))

    def test_pay_gpa_and_deadline(self):
        d = "Minimum 3.0 cumulative GPA. Pay: $40.00 - $45.00 hourly. Our 401k has $50 billion. The deadline to apply is January 5, 2027."
        _, notes, _ = scoring.requirements(d)
        self.assertEqual(notes, ["CLOSES January 5, 2027", "3.0 GPA required", "$40-45/hr"])


if __name__ == "__main__":
    unittest.main()
