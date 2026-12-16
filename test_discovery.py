import unittest, tempfile, os, json
from pathlib import Path
from unittest.mock import patch
import httpx
from discovery import prepare, mentions, load, registry, geo_stats
from acquisition import collect
from global_news import expansion
from translation import valid_translation
from semantic import score


class DiscoveryTests(unittest.TestCase):
    def test_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "sources.json"
            feeds = [
                *registry["feeds"],
                dict(name="New", url="https://example.org/new", domain="跨領域"),
            ]
            path.write_text(json.dumps(dict(registry, feeds=feeds)))
            self.assertEqual(load(path)["feeds"][-1]["name"], "New")
            path.write_text(json.dumps(dict(registry, feeds=feeds * 2)))
            with self.assertRaises(ValueError):
                load(path)

    def test_geo(self):
        a = dict(url="https://example.com/x", title="ASML", summary="", edition="de-DE")
        rows = prepare([a, dict(a, edition="fr-FR")])
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(rows[0]["discovered_via"]), 2)
        self.assertIsNone(a["source_country"])
        self.assertEqual(mentions("1#Japan#JA#X;1#Germany#GM#Y"), ["DE", "JP"])
        stats = geo_stats([dict(articles=rows, entities=["ASML"])])
        self.assertEqual(stats["company_countries"], {"NL": 1})
        self.assertEqual(stats["publisher_countries"], {"unknown": 1})

    def test_retry_and_quarantine(self):
        feed = b'<rss version="2.0"><channel><item><title>broken</title></item><item><title>Chips</title><link>https://example.org/news</link><pubDate>Wed, 16 Dec 2026 00:00:00 GMT</pubDate></item></channel></rss>'
        from unittest.mock import Mock

        fetch = Mock(side_effect=[httpx.ReadTimeout("timeout"), feed])
        items, issues, calls = collect(
            ("source", "https://example.org/rss", ""), 1797375600, 1797427998, fetch
        )
        self.assertEqual((len(items), calls), (1, 2))
        self.assertIn("invalid item", issues)

    def test_semantic_degradation(self):
        with patch.dict(os.environ, ARGUS_MODEL_DIR="/does-not-exist"):
            self.assertEqual(
                score([dict(title="x", publisher="test")])["status"], "unavailable"
            )

    def test_quality(self):
        self.assertFalse(
            valid_translation(
                "半導体の輸出が12%増加", "The export of chips increased by 21%"
            )
        )
        self.assertFalse(
            valid_translation("エヌビディアが発表", "Nevidia announced the new chip")
        )
        self.assertFalse(
            valid_translation(
                "半導体", "The company relies on the relies on the relies on the chips"
            )
        )
        self.assertFalse(
            valid_translation("半導体", "The new ⁇ chips were released today")
        )

    def test_market_budget(self):
        with patch.dict(
            os.environ, ARGUS_MARKET_BUDGET="3", ARGUS_EDITIONS="de-DE,ja-JP,ko-KR"
        ):
            tasks = dict(expansion([], 0))
            self.assertEqual({t[1] for t in tasks}, {"Halbleiter", "半導体", "반도체"})

    def test_repair(self):
        from translation import enrich
        import sqlite3

        db = sqlite3.connect(":memory:")
        a = dict(title="半導体が成長", publisher="test")
        e = dict(title=a["title"], articles=[a])
        with patch.dict(
            os.environ,
            ARGUS_MT_DIR="test",
            ARGUS_TRANSLATE_URL="https://example.test",
            ARGUS_MODEL_DIR="",
        ), patch(
            "local_mt.translate_many", return_value=["missing ⁇ translation"]
        ), patch(
            "translation.model_translate", return_value="Demand for chips is growing"
        ) as call:
            enrich(db, [e])
            call.assert_called_once()
            self.assertEqual(a["translation"]["provider"], "llm_repair")
            self.assertEqual(e["display_title"], "Demand for chips is growing")
        db.close()

    def test_rss_publisher(self):
        from acquisition import parse

        feed = b'<rss version="2.0"><channel><item><title>Chips</title><source url="https://technews.tw">TechNews</source><link>https://news.google.com/x</link><pubDate>Wed, 16 Dec 2026 00:00:00 GMT</pubDate></item></channel></rss>'
        a = prepare(parse(feed))[0]
        self.assertEqual(a["source_country"], "TW")
        self.assertEqual(a["publisher_host"], "technews.tw")

    def test_probe_failed_source(self):
        from discovery_probe import probe

        rows, meta = probe(
            "de-DE", registry["topics"][0], 1797427998, lambda _: b"<html>Error</html>"
        )
        self.assertEqual(rows, [])
        self.assertEqual(meta["issues"], ["ValueError"])
