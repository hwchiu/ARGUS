"""Validate the curated registry and report gaps against proposed v1 targets."""

import json
from collections import Counter
from datetime import date
from urllib.parse import urlsplit

from acquisition import feeds
from domain import base, groups, aliases, events, ontology

from taxonomy import knowledge, subtypes

TARGETS = {
    "technologies": 150,
    "products": 100,
    "governments": 20,
    "policies": 50,
    "source_adapters": 80,
    "impact_rules": 30,
    "typed_event_subtypes": 60,
    "aliases": 300,
}
TYPE_MAP = {
    "technology": "technologies",
    "product": "products",
    "government": "governments",
    "policy": "policies",
}


def audit():
    records = knowledge["records"]
    edges = knowledge["relations"]
    index = {row["id"]: row for row in records}
    errors = []
    if len(index) != len(records):
        errors.append("Duplicate record IDs")
    for row in records:
        if (
            row["type"] not in TYPE_MAP
            or not row["name"]
            or not row["categories"]
            or set(row["categories"]) - groups.keys()
            or not row["aliases"]
        ):
            errors.append("Invalid record " + row["id"])
        date.fromisoformat(row["checked_at"])
    predicates = {relation[1] for relation in ontology["relations"]}
    for edge in edges:
        if (
            edge["from"] not in index
            or edge["to"] not in index
            or edge["predicate"] not in predicates
        ):
            errors.append("Invalid relation " + str(edge))
    for item in records + edges:
        url = urlsplit(item["source"])
        if url.scheme != "https" or not url.hostname:
            errors.append("Missing HTTPS source")
    counts = Counter(
        TYPE_MAP[row["type"]] for row in records if row["type"] in TYPE_MAP
    )
    if len({row["id"] for row in subtypes}) != len(subtypes):
        errors.append("Duplicate subtype IDs")
    for row in subtypes:
        if (
            row["category"] not in events
            or not row["id"]
            or not all(row["terms"].split("|"))
        ):
            errors.append("Invalid subtype " + row["id"])
    counts.update(
        typed_event_subtypes=len(subtypes),
        aliases=len(aliases),
        source_adapters=len(feeds),
    )
    gaps = {
        k: {"actual": counts[k], "goal": goal, "remaining": max(0, goal - counts[k])}
        for k, goal in TARGETS.items()
    }
    return dict(
        version=knowledge["version"],
        gaps=gaps,
        review_questions=sum(bool(row["review_question"]) for row in subtypes),
        relations=len(edges),
        event_categories=len(events),
        errors=errors,
    )


if __name__ == "__main__":
    result = audit()
    print(json.dumps(result, indent=2))
    raise SystemExit(bool(result["errors"]))
