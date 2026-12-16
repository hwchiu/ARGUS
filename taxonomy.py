"""Map public terms to stable knowledge IDs and review prompts."""

import csv
import json
import re
from pathlib import Path

root = Path(__file__).parent / "domains/semiconductor"
knowledge = json.loads((root / "knowledge.json").read_text())
with (root / "subtypes.tsv").open() as stream:
    subtypes = list(csv.DictReader(stream, delimiter="\t"))


def matcher(terms):
    return re.compile(
        "|".join(
            (
                r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])"
                if term.isascii()
                else re.escape(term)
            )
            for term in terms
        ),
        re.I,
    )


subtype_rules = [(matcher(row["terms"].split("|")), row) for row in subtypes]
topics = [
    (
        matcher(
            [
                row["name"],
                *(term for names in row["aliases"].values() for term in names),
            ]
        ),
        row,
    )
    for row in knowledge["records"]
]


def annotate(title):
    matches = [row for rule, row in subtype_rules if rule.search(title)]
    records = [row for rule, row in topics if rule.search(title)]
    return dict(
        version=knowledge["version"],
        subtypes=[row["id"] for row in matches],
        topics=[row["id"] for row in records],
        questions=[row["review_question"] for row in matches if row["review_question"]],
    )


def searches():
    buckets = {}
    for row in knowledge["records"]:
        for lang, names in row["aliases"].items():
            if lang in {"en", "zh", "ja", "ko"}:
                buckets.setdefault((row["categories"][0], lang), []).extend(names)
    for (category, lang), names in buckets.items():
        terms = list(dict.fromkeys(names))
        for i in range(0, len(terms), 5):
            clause = " OR ".join('"' + s + '"' for s in terms[i : i + 5])
            yield (
                "broad",
                "("
                + clause
                + ") "
                + {
                    "en": "semiconductor",
                    "zh": "半導體",
                    "ja": "半導体",
                    "ko": "반도체",
                }[lang],
                lang,
            ), category
