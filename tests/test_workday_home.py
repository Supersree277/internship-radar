import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent.parent))
import radar
import sources
import workday_home as wh


class Busy(Exception):
    code = 429


def job(title):
    return sources.role("Acme", title, "https://acme.wd1.myworkdayjobs.com/x/job/1/" + title, ["Austin, TX"], None, "Workday",
                        detail=["workday", "acme/wd1/x", "/job/1/" + title])


class Home(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp())
        self.waits = []
        for p in (mock.patch.object(wh, "HOME", d), mock.patch.object(wh, "LOG", d / "log"), mock.patch.object(wh, "MEMORY", d / "m.json"),
                  mock.patch.object(wh, "CONFIG", d / "c.json"), mock.patch.object(wh.time, "sleep", self.waits.append),
                  mock.patch.object(wh, "already_found", lambda: set()), mock.patch.object(sources, "fill_detail", lambda r: True),
                  mock.patch.object(sys, "stdout", None)):
            p.start()
            self.addCleanup(p.stop)
        (d / "c.json").write_text('{"SHEET_URL": "u", "SHEET_TOKEN": "t", "NTFY_TOPIC": ""}')
        env = mock.patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)

    def test_waits_before_every_request_and_stops_when_refused(self):
        with mock.patch.object(sources, "workday", side_effect=Busy) as w:
            _, ok, _ = wh.check([("a/b/c", "A")] * 50, "q", set())
        self.assertEqual((ok, w.call_count, self.waits), (0, wh.GIVE_UP, [5] * wh.GIVE_UP))

    def test_every_company_gets_a_turn(self):
        w = {"priority": {"m/1/x": "Main"}, "other": {f"o/{i}/x": str(i) for i in range(130)}}
        got = [wh.pick_companies(w, n) for n in range(3)]
        self.assertTrue(all(len(g) == 61 and g[0][1] == "Main" for g in got))
        self.assertEqual(len({ref for g in got for ref, _ in g}), 131)

    def test_finds_each_job_once_and_keeps_it_if_the_sheet_fails(self):
        with mock.patch.object(sources, "workday", lambda *a: [job("Cybersecurity Intern"), job("Marketing Intern")]), \
                mock.patch.object(sys, "argv", ["x"]), mock.patch.object(radar, "notify"), \
                mock.patch.object(radar, "send_to_sheet", side_effect=[False, True]) as sheet:
            for _ in range(3):
                wh.main()
        self.assertEqual([len(c.args[0]) for c in sheet.call_args_list], [1, 1])  # retried once, then never again


if __name__ == "__main__":
    unittest.main()
