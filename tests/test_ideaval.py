import contextlib
import csv
import io
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from ideaval import landing, pipeline, scoring, server, stats
from ideaval.__main__ import main
from ideaval.mock import _DATA

COPY = _DATA["landing"]


def crit(score, status="strong"):
    return {"score": score, "evidence_status": status, "rationale": "", "evidence": []}


class TempRoot(unittest.TestCase):
    """Point pipeline.ROOT at a temp dir so tests never touch real projects."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._old_root = pipeline.ROOT
        pipeline.ROOT = Path(self._tmp.name)
        os.environ["IDEAVAL_MOCK"] = "1"

    def tearDown(self):
        pipeline.ROOT = self._old_root
        os.environ.pop("IDEAVAL_MOCK", None)
        self._tmp.cleanup()

    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(["--mock", *args])
        return out.getvalue()


class TestSlugify(unittest.TestCase):
    def test_vietnamese(self):
        self.assertEqual(pipeline.slugify("Đặt lịch cắt tóc cho Hà Nội!"), "dat-lich-cat-toc-cho-ha-noi")

    def test_empty(self):
        self.assertEqual(pipeline.slugify("!!!"), "idea")


class TestScoring(unittest.TestCase):
    W = scoring.DEFAULT_WEIGHTS["both"]

    def test_go_when_strong_and_high(self):
        r = scoring.compute({k: crit(4) for k in scoring.CRITERIA}, self.W)
        self.assertEqual((r["demand_score"], r["confidence"], r["verdict"]), (80, 1.0, "go"))

    def test_unknown_criteria_excluded_not_zeroed(self):
        c = {k: crit(4) for k in scoring.CRITERIA}
        c["market_size"] = crit(0, "none")
        r = scoring.compute(c, self.W)
        self.assertEqual(r["demand_score"], 80)
        self.assertEqual(r["unknown_criteria"], ["market_size"])
        self.assertLess(r["confidence"], 1.0)

    def test_unclear_when_little_evidence(self):
        c = {k: crit(5, "none") for k in scoring.CRITERIA}
        c["pain"] = crit(5, "weak")
        self.assertEqual(scoring.compute(c, self.W)["verdict"], "unclear")

    def test_kill_when_pain_low_even_if_rest_high(self):
        c = {k: crit(5) for k in scoring.CRITERIA}
        c["pain"] = crit(1)
        self.assertEqual(scoring.compute(c, self.W)["verdict"], "kill")

    def test_pivot_and_kill_bands(self):
        self.assertEqual(scoring.compute({k: crit(3) for k in scoring.CRITERIA}, self.W)["verdict"], "go")
        self.assertEqual(scoring.compute({k: crit(2) for k in scoring.CRITERIA}, self.W)["verdict"], "pivot")
        c = {k: crit(1) for k in scoring.CRITERIA}
        c["pain"] = crit(2)
        self.assertEqual(scoring.compute(c, self.W)["verdict"], "kill")

    def test_weights_change_result(self):
        c = {k: crit(1) for k in scoring.CRITERIA}
        c["pain"] = crit(5)
        low = scoring.compute(c, self.W)["demand_score"]
        high = scoring.compute(c, {**{k: 0 for k in scoring.CRITERIA}, "pain": 1})["demand_score"]
        self.assertLess(low, high)
        self.assertEqual(high, 100)

    def test_score_clamped(self):
        r = scoring.compute({k: crit(99) for k in scoring.CRITERIA}, self.W)
        self.assertEqual(r["demand_score"], 100)


class TestStats(unittest.TestCase):
    def test_wilson(self):
        self.assertEqual(stats.wilson(0, 10), (0.0, 27.8))
        lo, hi = stats.wilson(50, 100)
        self.assertTrue(40 < lo < 50 < hi < 60)
        self.assertEqual(stats.wilson(0, 0), (0.0, 100.0))

    def test_two_proportion(self):
        self.assertEqual(stats.two_proportion_p(50, 100, 50, 100), 1.0)
        self.assertLess(stats.two_proportion_p(30, 100, 10, 100), 0.01)
        self.assertGreater(stats.two_proportion_p(3, 20, 2, 20), 0.5)  # tiny samples: no real evidence

    def test_judge(self):
        self.assertEqual(stats.judge(30, 100, 10), "pass")
        self.assertEqual(stats.judge(1, 100, 10), "fail")
        self.assertEqual(stats.judge(2, 20, 10), "unclear")
        self.assertEqual(stats.judge(0, 0, 10), "no_data")


class TestLanding(unittest.TestCase):
    def test_variants_embedded_safely(self):
        copy = {**COPY, "headline_variants": [{"headline": "</script><b>x", "subheadline": "s", "angle": "a"}]}
        html = landing.render(copy, "p")
        self.assertNotIn("</script><b>x", html)
        cfg = html.split("const CFG = ", 1)[1].split(";\n", 1)[0]
        variants = json.loads(cfg)["variants"]
        self.assertEqual(len(variants), 2)
        self.assertEqual(variants[1]["headline"], "</script><b>x")
        self.assertIn("variant: VARIANT", html)

    def test_escapes_model_output(self):
        html = landing.render({**COPY, "headline": '<script>alert(1)</script>"'}, "p")
        self.assertNotIn("<script>alert(1)", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;&quot;", html)

    def test_ui_labels_and_lang_from_copy(self):
        ui = {"pains_title": "Sound familiar?", "pricing_title": "Pricing", "consent": "I agree to emails."}
        html = landing.render({**COPY, "ui": ui, "lang_code": "en"}, "p")
        self.assertIn('<html lang="en">', html)
        for text in ui.values():
            self.assertIn(text, html)
        self.assertNotIn("Nghe quen không?", html)
        self.assertNotIn("Bảng giá", html)

    def test_missing_ui_falls_back_to_defaults(self):
        copy = {k: v for k, v in COPY.items() if k not in ("ui", "lang_code")}
        html = landing.render(copy, "p")
        self.assertIn('<html lang="vi">', html)
        self.assertIn(landing.DEFAULT_UI["pains_title"], html)

    def test_bad_lang_and_color_fall_back(self):
        html = landing.render({**COPY, "lang_code": '"><x', "accent_color": "red;}"}, "p")
        self.assertIn('<html lang="vi">', html)
        self.assertIn("--accent: #2f5bea", html)

    def test_privacy_consent_honeypot(self):
        html = landing.render(COPY, "p", contact="me@example.com")
        self.assertIn('href="mailto:me@example.com"', html)
        self.assertEqual(html.count('name="consent" required'), 2)  # hero + pricing forms
        self.assertEqual(html.count('name="website"'), 2)
        self.assertIn('qs.get("me") === "1"', html)


class TestServer(TempRoot):
    def setUp(self):
        super().setUp()
        self.proj = pipeline.ROOT / "s"
        (self.proj / "landing").mkdir(parents=True)
        (self.proj / "landing" / "index.html").write_text("<h1>hi</h1>", encoding="utf-8")
        self.httpd = server.make_server(self.proj, "127.0.0.1", 0)
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        super().tearDown()

    def post(self, path, data, ua="Mozilla/5.0"):
        req = urllib.request.Request(self.base + path, data=json.dumps(data).encode(),
                                     headers={"Content-Type": "application/json", "User-Agent": ua})
        try:
            return urllib.request.urlopen(req).status
        except urllib.error.HTTPError as e:
            return e.code

    def signups(self):
        path = self.proj / "data" / "signups.csv"
        if not path.exists():
            return []
        with open(path, encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def jsonl(self, name):
        path = self.proj / "data" / name
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []

    def test_serves_page(self):
        with urllib.request.urlopen(self.base + "/") as r:
            self.assertEqual(r.status, 200)

    def test_event_recorded_with_server_time_and_utf8(self):
        self.assertEqual(self.post("/api/event", {"event": "survey_answer", "answer": "Tự làm tay", "vid": "a",
                                                  "ts": "1999-01-01"}), 204)
        row = self.jsonl("events.jsonl")[0]
        self.assertEqual(row["answer"], "Tự làm tay")
        self.assertFalse(row["ts"].startswith("1999"))

    def test_signup_requires_consent_and_valid_email(self):
        self.assertEqual(self.post("/api/signup", {"email": "a@b.com", "ms": 5000}), 400)
        self.assertEqual(self.post("/api/signup", {"email": "nope", "consent": True, "ms": 5000}), 400)
        self.assertEqual(self.post("/api/signup", {"email": "A@B.com", "consent": True, "ms": 5000, "tier": "Pro"}), 204)
        rows = self.signups()
        self.assertEqual([(r["email"], r["consent"], r["tier"]) for r in rows], [("a@b.com", "yes", "Pro")])

    def test_bots_filtered_silently(self):
        ok = {"email": "x@y.com", "consent": True, "ms": 5000}
        self.assertEqual(self.post("/api/signup", {**ok, "website": "spam.com"}), 204)
        self.assertEqual(self.post("/api/signup", {**ok, "ms": 300}), 204)
        self.assertEqual(self.post("/api/signup", ok, ua="Googlebot/2.1"), 204)
        self.assertEqual(self.post("/api/event", {"event": "page_view", "vid": "b"}, ua="facebookexternalhit/1.1"), 204)
        self.assertEqual(self.signups(), [])
        self.assertEqual(self.jsonl("events.jsonl"), [])
        reasons = sorted(r["reason"] for r in self.jsonl("rejected.jsonl"))
        self.assertEqual(reasons, ["bot_user_agent", "bot_user_agent", "honeypot", "too_fast"])

    def test_bad_requests(self):
        self.assertEqual(self.post("/api/event", {"vid": "a"}), 400)
        self.assertEqual(self.post("/api/nope", {"event": "x"}), 404)
        self.assertEqual(self.post("/api/event", ["not", "a", "dict"]), 400)

    def test_forget(self):
        self.post("/api/signup", {"email": "gone@x.com", "consent": True, "ms": 5000})
        self.post("/api/signup", {"email": "stay@x.com", "consent": True, "ms": 5000})
        self.post("/api/event", {"event": "survey_answer", "answer": "a", "email": "GONE@x.com"})
        self.post("/api/event", {"event": "page_view", "vid": "v"})
        self.assertEqual(server.forget(self.proj, "Gone@X.com"), 2)
        self.assertEqual([r["email"] for r in self.signups()], ["stay@x.com"])
        self.assertEqual([e["event"] for e in self.jsonl("events.jsonl")], ["page_view"])


class TestMetrics(TempRoot):
    def test_rates_dedupe_and_sources(self):
        p = pipeline.Project.create("x", "both", "", "tiếng Việt", "m")
        data = p.dir / "data"
        data.mkdir()
        events = ([{"event": "page_view", "vid": f"v{i}", "source": "fb"} for i in range(8)]
                  + [{"event": "page_view", "vid": "v0", "source": "fb"}]  # repeat visit
                  + [{"event": "page_view", "vid": "z", "source": "tiktok"},
                     {"event": "pricing_click", "vid": "v1", "tier": "Pro"},
                     {"event": "survey_answer", "answer": "Thuê người"}])
        (data / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in events), encoding="utf-8")
        for email in ["a@x.com", "a@x.com", "b@x.com"]:
            server.append_signup(data / "signups.csv", {"email": email, "source": "fb", "tier": "Pro"})
        (data / "rejected.jsonl").write_text('{"reason": "honeypot"}\n', encoding="utf-8")

        m = pipeline.metrics(p)
        self.assertEqual(m["unique_visitors"], 9)
        self.assertEqual(m["unique_signups"], 2)
        self.assertEqual(m["signup_rate_pct"], 22.2)
        self.assertEqual(m["counts"]["pricing_click_rate_pct"], 1)
        self.assertEqual(m["counts"]["paid_intent_rate_pct"], 2)
        fb = m["by_source"]["fb"]
        self.assertEqual((fb["visitors"], fb["signups"], fb["rate_pct"]), (8, 2, 25.0))
        self.assertEqual(m["by_source"]["tiktok"]["signups"], 0)
        self.assertEqual(m["filtered_out"], {"honeypot": 1})
        self.assertIn("CHƯA ĐỦ DỮ LIỆU", pipeline.rule_verdict(m))

    def test_variants_split_and_ab_test(self):
        p = pipeline.Project.create("x", "both", "", "tiếng Việt", "ab")
        data = p.dir / "data"
        data.mkdir()
        ev = [{"event": "page_view", "vid": f"a{i}", "variant": "A"} for i in range(100)]
        ev += [{"event": "page_view", "vid": f"b{i}", "variant": "B"} for i in range(100)]
        (data / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in ev), encoding="utf-8")
        for i in range(5):  # A: 5% signups, variant only known via the visitor's page view
            server.append_signup(data / "signups.csv", {"email": f"a{i}@x.com", "vid": f"a{i}"})
        for i in range(25):  # B: 25%
            server.append_signup(data / "signups.csv", {"email": f"b{i}@x.com", "vid": f"b{i}", "variant": "B"})
        m = pipeline.metrics(p)
        self.assertEqual(m["by_variant"]["A"]["rate_pct"], 5.0)
        self.assertEqual(m["by_variant"]["B"]["rate_pct"], 25.0)
        self.assertEqual(m["ab_test"]["leader"], "B")
        self.assertLess(m["ab_test"]["p_value"], 0.05)

    def test_assumptions_judged_against_targets(self):
        m = {"unique_visitors": 200, "counts": {"signup_rate_pct": 40, "pricing_click_rate_pct": 2,
                                                "paid_intent_rate_pct": 6, "scroll_rate_pct": 0}}
        for k, v in list(m["counts"].items()):
            m[k] = round(100 * v / 200, 1)
        m["ci95"] = {k: stats.wilson(v, 200) for k, v in m["counts"].items()}
        card = {"key_assumptions": [
            {"assumption": "a", "metric": "signup_rate_pct", "target_pct": 10, "why_this_target": ""},
            {"assumption": "b", "metric": "pricing_click_rate_pct", "target_pct": 10, "why_this_target": ""},
            {"assumption": "c", "metric": "paid_intent_rate_pct", "target_pct": 3, "why_this_target": ""},
            {"assumption": "old format", "how_to_test": "", "success_threshold": "≥5%"},
        ]}
        checks = pipeline.check_assumptions(card, m)
        self.assertEqual([c["result"] for c in checks], ["pass", "fail", "unclear"])
        self.assertIn("TRỘN LẪN", pipeline.rule_verdict(m, checks))
        self.assertIn("MẠNH", pipeline.rule_verdict(m, checks[:1]))
        self.assertIn("YẾU", pipeline.rule_verdict(m, checks[1:2]))


class TestPipelineMock(TempRoot):
    def test_end_to_end(self):
        ev = Path(self._tmp.name) / "comments.txt"
        ev.write_text("Shop mình mất 3 tiếng mỗi tối để đăng bài.", encoding="utf-8")
        out = self.run_cli("new", "Công cụ đăng bài", "--name", "e2e", "--contact", "me@x.com",
                           "--evidence", str(ev))
        p = pipeline.ROOT / "e2e"
        for f in ["01_market_report.md", "01_scorecard.json", "02_mvp_spec.md", "03_landing_copy.json",
                  "landing/index.html", "weights.json", "00_evidence/comments.txt"]:
            self.assertTrue((p / f).exists(), f)
        card = json.loads((p / "01_scorecard.json").read_text(encoding="utf-8"))
        self.assertIn(card["verdict"], scoring.VERDICT_LABEL)
        self.assertIn("market_size", card["unknown_criteria"])
        self.assertIn("mailto:me@x.com", (p / "landing/index.html").read_text(encoding="utf-8"))
        self.assertIn("kèm 1 file bằng chứng", out)

    def test_rescore_uses_edited_weights(self):
        self.run_cli("new", "x", "--name", "rs")
        p = pipeline.ROOT / "rs"
        (p / "weights.json").write_text(json.dumps({"pain": 1}), encoding="utf-8")
        self.run_cli("score", "rs")
        card = json.loads((p / "01_scorecard.json").read_text(encoding="utf-8"))
        self.assertEqual(card["demand_score"], 80)  # pain 4/5 is the only weighted criterion

    def test_landing_contact_saved(self):
        self.run_cli("new", "x", "--name", "lc")
        self.run_cli("landing", "lc", "--contact", "new@x.com")
        p = pipeline.Project.load("lc")
        self.assertEqual(p.meta["contact"], "new@x.com")

    def test_iterate_archives_round_and_starts_fresh(self):
        self.run_cli("new", "x", "--name", "it", "--contact", "me@x.com")
        p = pipeline.ROOT / "it"
        (p / "data").mkdir()
        ev = [{"event": "page_view", "vid": f"v{i}", "variant": "AB"[i % 2]} for i in range(10)]
        (p / "data" / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in ev), encoding="utf-8")

        with self.assertRaises(SystemExit):  # 10 visitors < 30: refuse without --force
            self.run_cli("iterate", "it")
        self.assertFalse((p / "rounds").exists())

        out = self.run_cli("iterate", "it", "--force")
        r1 = p / "rounds" / "round-1"
        for f in ["data/events.jsonl", "03_landing_copy.json", "index.html", "04_feedback_report.md"]:
            self.assertTrue((r1 / f).exists(), f)
        self.assertFalse((p / "data").exists())
        self.assertFalse((p / "04_feedback_report.md").exists())
        self.assertTrue((p / "05_round_2_plan.md").exists())
        self.assertEqual(pipeline.Project.load("it").round, 2)
        new_copy = json.loads((p / "03_landing_copy.json").read_text(encoding="utf-8"))
        self.assertEqual(new_copy["headline_angle"], "Tiết kiệm tiền")
        self.assertIn("mailto:me@x.com", (p / "landing/index.html").read_text(encoding="utf-8"))
        self.assertIn("Hạ giá gói Pro", out)

        report = self.run_cli("report", "it")
        self.assertIn("vòng 2", report)
        self.assertIn("## Các vòng trước", report)
        self.assertIn("| 1 | Xong việc cả tuần", report)

    def test_evidence_too_large_is_refused_not_truncated(self):
        p = pipeline.Project.create("x", "both", "", "tiếng Việt", "big")
        (p.dir / "00_evidence").mkdir()
        (p.dir / "00_evidence" / "big.txt").write_text("a" * (pipeline.MAX_EVIDENCE_CHARS + 1), encoding="utf-8")
        with self.assertRaises(SystemExit):
            p.evidence_docs()


if __name__ == "__main__":
    unittest.main()
