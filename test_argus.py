import os, tempfile, unittest, json
from unittest.mock import patch
from fastapi.testclient import TestClient
from web import app
from agent import connect, daily, DAY
from acquisition import collect, plan
from intelligence import merge, key
from domain import classify, validate
from benchmark import score

T = 1797375600
a = ("broad", "chip", "en")
b = ("entity", "TSMC", "en")
row = dict(
    ts=T - 1,
    publisher="Test",
    title="台積電 11 月營收增加 20%",
    url="https://example.org/1",
    summary="",
)


class Test(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(
            os.environ, ARGUS_DB=tmp.name + "/test.db", ARGUS_REVIEW_TOKEN="abc"
        )
        env.start()
        self.addCleanup(env.stop)
        self.db = connect()
        self.addCleanup(self.db.close)

    def test_domain(self):
        validate()
        self.assertEqual(len(set(plan())), len(list(plan())))
        for name in ["엔비디아", "エヌビディア", "輝達", "NVIDIA"]:
            self.assertEqual(classify(name)[0], ["NVIDIA"])
        self.assertIn("政策與管制", classify("出口管制")[1])

    def test_score(self):
        self.assertEqual(
            [x["gain"] for x in score([1, 2], dict(broad=[1, 1], gap=[2]))],
            [1, 0, 0, 1, 0],
        )

    def test_window(self):
        feed = (
            '<rss version="2.0"><channel><title>A</title>'
            + "".join(
                f"<item><title>News</title><link>https://example.org/{i}</link><pubDate>Wed, 16 Dec 2026 00:00:0{i} GMT</pubDate></item>"
                for i in range(3)
            )
            + "</channel></rss>"
        )
        import calendar

        start = calendar.timegm((2026, 12, 16, 0, 0, 0))
        items, issues, _ = collect(a, start, start + 2, lambda url: feed.encode())
        self.assertEqual([i["ts"] for i in items], [start, start + 1])
        self.assertFalse(issues)

    def test_malformed(self):
        self.assertTrue(collect(a, T - DAY, T, lambda url: b"<html>error</html>")[1])

    def test_cap(self):
        with patch("acquisition.parse", return_value=[row] * 100):
            _, issues, n = collect(a, T - DAY, T, lambda url: b"")
            self.assertIn("result cap", issues)
            self.assertLessEqual(n, 9)

    def test_delayed_and_partial(self):
        first = daily(
            self.db,
            T,
            lambda task, *args: ([row], ["timeout"] if task == a else [], 1),
            [a, b],
        )
        self.assertEqual(first["status"], "Partial")
        self.assertEqual(first["ledger"][-1]["channel"], "gap")
        self.assertEqual(dict(self.db.execute("select * from marks"))[key(a)], T - DAY)
        second = daily(
            self.db,
            T + 2 * DAY + 7200,
            lambda *args: (
                [row, dict(row, url="https://example.org/2", title="晶圓廠停電")],
                [],
                1,
            ),
            [a, b],
        )
        self.assertEqual([x["start"] for x in second["ledger"]], [T - DAY, T])
        self.assertEqual([e["change"] for e in second["events"]], ["RECOVERED"])

    def test_restart(self):
        def fail(task, *args):
            if task == b:
                raise RuntimeError()
            return [row], [], 1

        with self.assertRaises(RuntimeError):
            daily(self.db, T, fail, [a, b])
        self.assertFalse(list(self.db.execute("select * from marks")))
        calls = []
        result = daily(
            self.db,
            T + 60,
            lambda task, *args: ([], calls.append(task) or [], 1),
            [a, b],
        )
        self.assertEqual(calls, [b])
        self.assertEqual(result["end"], T)
        self.assertEqual(result, daily(self.db, T + 90, fail, [a, b]))

    def test_conflict(self):
        h = []
        self.assertEqual(len(merge(h, [row, row], 0)), 1)
        self.assertFalse(merge(h, [row], 0))
        e = merge(h, [dict(row, title="更正 台積電 11 月營收增加 18%")], 0)[0]
        self.assertTrue(e["conflict"])
        self.assertEqual(e["change"], "CORRECTED")
        self.assertEqual(len(e["articles"]), 2)

    def test_api(self):
        r = daily(self.db, T, lambda *args: ([row], [], 1), [a])
        with TestClient(app) as c:
            path = "/api/report/" + r["day"]
            self.assertEqual(c.get(path).json(), r)
            self.assertIn(row["url"], c.get(path + "?markdown=true").text)
            url = "/api/review/" + r["events"][0]["id"] + "/accept"
            self.assertEqual(c.put(url).status_code, 403)
            self.assertEqual(
                c.put(url, headers={"Authorization": "Bearer abc"}).status_code, 200
            )
            self.assertEqual(c.get("/api/report/missing").status_code, 404)


class LanguageAndCoverageTests(unittest.TestCase):
    def test_translation_preserves_original_and_reuses_cache(self):
        import sqlite3
        from translation import enrich

        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        articles = [
            dict(row, title="半導体の需要が増加", summary=""),
            dict(row, title="반도체 수출 증가", summary=""),
        ]
        event = {"title": articles[0]["title"], "articles": articles}
        originals = [a["title"] for a in articles]
        enrich(
            db,
            [event],
            lambda text, lang: {
                "ja": "Chip demand increases",
                "ko": "Chip exports increase",
            }[lang],
        )
        self.assertEqual([a["language"] for a in articles], ["ja", "ko"])
        self.assertEqual([a["title"] for a in articles], originals)
        self.assertEqual(event["translation"]["title"], "Chip demand increases")
        enrich(db, [event], lambda *args: self.fail("cache miss"))
        self.assertEqual(articles[1]["translation"]["status"], "translated")

    def test_unavailable_translation(self):
        import sqlite3
        from translation import enrich

        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        article = dict(row, title="半導体の需要が増加")
        event = {"title": article["title"], "articles": [article]}

        def fail(*args):
            raise ValueError("provider unavailable")

        enrich(db, [event], fail)
        self.assertEqual(article["translation"]["status"], "unavailable")
        self.assertEqual(article["language"], "ja")

    def test_coverage_distinguishes_empty_pending_error(self):
        from coverage_matrix import coverage_matrix

        base = {"lang": "en", "count": 0, "target": "test", "domain": "Government"}
        ledger = [
            dict(base, channel="source", issues=["HTTPStatusError"]),
            dict(base, channel="entity", issues=[]),
            dict(base, channel="broad", issues=["result cap"]),
            dict(base, channel="gap", issues=[], count=1),
        ]
        matrix = coverage_matrix(dict(status="Partial", ledger=ledger))
        self.assertEqual(matrix["gate"], "incomplete")
        self.assertEqual(matrix["critical_gaps"], 2)
        self.assertEqual(matrix["sources"], dict(completed=0, planned=1))
        self.assertEqual(matrix["rows"][0]["entity"][0]["status"], "no_results")
        self.assertEqual(matrix["rows"][0]["source"][0]["status"], "source_error")
        self.assertEqual(matrix["rows"][0]["broad"][0]["status"], "pending")


class KnowledgeIntegration(unittest.TestCase):
    def test_registry(self):
        from knowledge_audit import audit
        from taxonomy import annotate, searches

        self.assertFalse(audit()["errors"])
        self.assertTrue(any("HBM4" in q for (_, q, _), _ in searches()))
        data = annotate("HBM4 mass production")
        self.assertIn("technology.hbm4", data["topics"])
        self.assertIn("mass_production", data["subtypes"])
        self.assertTrue(data["questions"])
        self.assertIn("製造", classify("メモリ量産")[1])
        self.assertIn("製造", classify("메모리 양산")[1])

    def test_raw_archive(self):
        import gdelt, io, zipfile

        stamp = "20261215070000"
        fname = stamp + ".translation.gkg.csv"
        fields = [""] * 27
        fields[0:5] = [
            stamp + "-T0",
            stamp,
            "1",
            "example.org",
            "https://example.org/test",
        ]
        fields[25:] = ["srclc:jpn;eng:GT", "<PAGE_TITLE>TSMC &amp; chips</PAGE_TITLE>"]
        f = io.BytesIO()
        with zipfile.ZipFile(f, "w") as archive:
            archive.writestr(fname, "\t".join(fields))
        articles, issues, total = gdelt.parse(f, gdelt.BASE + fname + ".zip")
        self.assertEqual(articles[0]["title"], "TSMC & chips")
        self.assertEqual(articles[0]["source_language"], "jpn")
        self.assertEqual(total, 1)
        self.assertFalse(issues)
        with self.assertRaises(zipfile.BadZipFile):
            gdelt.parse(io.BytesIO(b"broken"), gdelt.BASE + fname + ".zip")

    def test_raw_windows(self):
        import gdelt

        a = list(gdelt.tasks(T + 7, T + DAY + 7))
        b = list(gdelt.tasks(T + DAY + 7, T + 2 * DAY + 7))
        self.assertEqual(len(a), 192)
        self.assertFalse(set(a) & set(b))

    def test_raw_recovery(self):
        import gdelt

        with tempfile.TemporaryDirectory() as tmp, patch.dict(
            os.environ, ARGUS_DB=tmp + "/db"
        ), patch("agent.expansion", return_value=[]), patch(
            "agent.plan", return_value=[]
        ):
            db = connect()
            self.addCleanup(db.close)
            urls = list(gdelt.tasks(T - DAY, T))

            def fetch(url):
                if url == urls[0][1]:
                    return [], ["HTTP 404"], 1, dict(scanned=0, bytes=0)
                return [], [], 1, dict(scanned=10, bytes=100)

            with patch("gdelt.collect", side_effect=fetch):
                r = daily(db, T)
                self.assertEqual(r["status"], "Partial")
                self.assertEqual(r["coverage_matrix"]["gkg"]["downloaded"], 191)
            with patch(
                "gdelt.collect", return_value=([], [], 1, dict(scanned=10, bytes=100))
            ) as ok:
                r = daily(db, T + DAY)
                self.assertEqual(ok.call_count, 193)
                self.assertEqual(r["status"], "Complete")
                self.assertFalse(list(db.execute("select * from raw_retry")))


class RelevanceTests(unittest.TestCase):
    def test_context_and_ambiguity(self):
        from relevance import route

        self.assertEqual(route("Memorial UMC church", "", "")["tier"], "noise")
        self.assertEqual(route("UMC expands wafer capacity", "", "")["tier"], "direct")
        self.assertEqual(route("UMC mass production", "", "")["tier"], "direct")
        self.assertEqual(route("G20 summit", "Nvidia,42", "")["tier"], "review")
        self.assertIsNone(route("O dramă spaniolă", "", ""))

    def test_recall(self):
        from relevance import route

        self.assertEqual(route("輝達資料中心", "", "")["tier"], "direct")
        self.assertEqual(route("Intel new fab", "", "")["tier"], "direct")
        self.assertEqual(route("出口管制公告", "", "")["tier"], "review")
        self.assertEqual(
            route("Market update", "", "SEMICONDUCTOR,200")["tier"], "review"
        )
        self.assertIsNone(route("City festival", "", "SOC_TECHNOLOGYSECTOR,1"))


class AliasIntegrationTests(unittest.TestCase):
    def test_glossary_context_controls_entities(self):
        self.assertNotIn("UMC", classify("Memorial UMC church")[0])
        self.assertNotIn("UMC", classify("UMC announces results")[0])
        self.assertIn("UMC", classify("UMC expands wafer production")[0])

    def test_service_and_fallback(self):
        import httpx
        from alias_service import resolution

        title = "UMC announces results"
        with patch.dict(
            os.environ, ARGUS_ALIAS_SERVICE_URL="https://example.org/resolve"
        ):
            for body, expected in [
                (
                    {"matches": [{"alias": "UMC", "canonical_name": "UMC"}]},
                    (["UMC"], "graph_rag"),
                ),
                ({"matches": []}, ([], "local_fallback_miss")),
                (
                    {"matches": [{"alias": "UMC", "canonical_name": "private-id"}]},
                    ([], "local_fallback_error"),
                ),
            ]:
                transport = httpx.MockTransport(
                    lambda req: httpx.Response(200, json=body)
                )
                with httpx.Client(transport=transport) as client:
                    self.assertEqual(resolution(title, client), expected)
                    self.assertEqual(resolution("UMC church", client), ([], None))
            with httpx.Client(
                transport=httpx.MockTransport(lambda req: httpx.Response(503))
            ) as client:
                self.assertEqual(
                    resolution(title, client), ([], "local_fallback_error")
                )
        with patch.dict(os.environ, ARGUS_ALIAS_SERVICE_URL=""):
            self.assertEqual(resolution(title, None), ([], "local_fallback_disabled"))


class FilteringRulesTests(unittest.TestCase):
    def test_engines_match_overlaps_and_boundaries(self):
        from filtering import compile_terms

        terms = ["chip", "AI chip", "DRAM", "NVIDIA", "台積電", "英偉達"]
        aho = compile_terms(terms, "aho")
        regex = compile_terms(terms, "regex")
        for title in [
            "AI chip chipmaker chip",
            "dramă DRAM",
            "NVIDIA與台積電",
            "英偉達 ai chİp",
            "no hit",
        ]:
            self.assertEqual(aho.findall(title), regex.findall(title))
        self.assertEqual(compile_terms([]).findall("chip"), [])

    def test_reject_blank_terms(self):
        from filtering import load_rules

        with tempfile.TemporaryDirectory() as tmp:
            from pathlib import Path

            rules = load_rules()
            rules["technology_terms"] = [""]
            path = Path(tmp) / "rules.json"
            path.write_text(json.dumps(rules))
            with self.assertRaisesRegex(ValueError, "technology_terms"):
                load_rules(path)


class IntelligenceEvaluationTests(unittest.TestCase):
    def test_labeled_regression_cases(self):
        from evaluate_relevance import evaluate

        result = evaluate()
        self.assertEqual(result["passed"], result["total"], result["cases"])

    def test_advisory_review_and_invalid_quote(self):
        import editorial_review
        import httpx
        from unittest.mock import patch

        a = {"title": "Potential issue", "relevance": {"tier": "review"}}
        b = {"title": "Different issue", "relevance": {"tier": "review"}}
        content = json.dumps({"decision": "related", "quote": "Potential"})
        transport = httpx.MockTransport(
            lambda req: httpx.Response(
                200, json={"choices": [{"message": {"content": content}}]}
            )
        )
        client = httpx.Client(transport=transport)
        with patch.dict(os.environ, ARGUS_REVIEW_URL="https://example.test/review"):
            with patch("editorial_review.httpx.Client", return_value=client):
                editorial_review.review_articles([a, b])
        self.assertEqual(a["editorial_review"]["status"], "advisory")
        self.assertEqual(b["editorial_review"]["status"], "service_error")
        self.assertEqual(a["relevance"]["tier"], "review")


class GlobalNewsTest(unittest.TestCase):
    def test_editions(self):
        from global_news import expansion
        from acquisition import search
        from urllib.parse import parse_qs, urlsplit

        tasks = dict(expansion([], 1))
        self.assertEqual(len(tasks), 24)
        self.assertNotEqual(tasks, dict(expansion([], 2)))
        self.assertGreater(len(set(t[2] for t in tasks)), 4)
        self.assertEqual(
            parse_qs(urlsplit(search("ASML", "nl-NL", T, T + DAY)).query)["gl"], ["NL"]
        )
        busy = [{"entities": ["ASML"]}]
        self.assertFalse(any('"ASML"' in t[1] for t, _ in expansion(busy, 1)))

    def test_languages(self):
        import sqlite3
        from translation import enrich

        db = sqlite3.connect(":memory:")
        articles = [
            dict(row, title=t, source_language=l)
            for t, l in [
                ("台積電擴產", "zho"),
                ("芯片价格下跌", "zho"),
                ("Neue Fabrik in Dresden", "deu"),
                ("Le marché des puces en France", "fra"),
                ("半導体", "jpn"),
            ]
        ]
        event = {"articles": articles, "title": articles[1]["title"]}
        enrich(
            db,
            [event],
            lambda text, lang: (
                "Foreign chip production rises"
                if lang != "fr"
                else "Die Preise steigen weiter"
            ),
        )
        self.assertEqual(
            [a["language"] for a in articles], ["zh-Hant", "zh-CN", "de", "fr", "ja"]
        )
        self.assertEqual(event["display_title"], "Foreign chip production rises")
        self.assertIsNone(articles[3]["display_title"])
        db.close()

    def test_llm(self):
        from translation import translate

        with patch.dict(
            os.environ,
            ARGUS_TRANSLATE_URL="https://example.test",
            ARGUS_TRANSLATE_MODEL="test",
        ), patch("translation.httpx.post") as post:
            post.return_value.json.return_value = {
                "choices": [{"message": {"content": "Chip exports rise"}}]
            }
            self.assertEqual(translate("반도체 수출 증가", "ko"), "Chip exports rise")
            self.assertEqual(post.call_args.kwargs["json"]["model"], "test")
