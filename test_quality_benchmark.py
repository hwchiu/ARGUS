from unittest import TestCase
import json
from pathlib import Path
from quality_benchmark import evaluate, result, inside, sample


class QualityTests(TestCase):
    def test_boundary(self):
        self.assertEqual(
            inside(dict(rows=[{"ts": a} for a in range(4)], start=1, end=3)),
            [{"ts": 1}, {"ts": 2}],
        )

    def test_frozen_scores(self):
        report = json.loads(Path("benchmarks/2026-12-18.json").read_text())
        self.assertEqual(result(report["audit"]), report["metrics"])
        self.assertEqual(report["metrics"]["all"]["union"]["tp"], 44)
        self.assertEqual(report["metrics"]["all"]["excluded"], 13)

    def test_unknown(self):
        r = dict(label="?", id="a", tier="review", vector=False)
        self.assertIsNone(evaluate([r])["direct"]["recall"])
        with self.assertRaises(ValueError):
            evaluate([r, r])
        with self.assertRaises(ValueError):
            evaluate([dict(r, label="")])

    def test_sampling(self):
        x = dict(
            channel="broad",
            start=1,
            end=2,
            lang="de",
            rows=[dict(ts=1, title="X - A", publisher="A")],
        )
        self.assertEqual(len(list(sample([x, dict(x, lang="en")]))), 1)

    def test_reference(self):
        data = json.loads(Path("benchmarks/coverage-2026-12-18.json").read_text())
        self.assertEqual(len(data["windows"]), 30)
        refs = data["events"]
        self.assertEqual(len(refs), 15)
        self.assertEqual(sum("broad" in v for v in refs.values()), 6)
        self.assertTrue(all("broad" in v for v in refs.values() if "gap" in v))
