"""Versioned relevance configuration and interchangeable term matchers."""

import json
import os
from pathlib import Path
import re

import ahocorasick

RULES = Path(__file__).parent / "domains/semiconductor/filter_rules.json"
KEYS = {
    "company_aliases",
    "excluded_company_categories",
    "technology_terms",
    "knowledge_types",
    "ambiguous_terms",
    "business_terms",
    "excluded_event_categories",
    "policy_terms",
    "theme_terms",
}
BOUNDARY = r"[a-z0-9\u00c0-\u024f]"
WORD = re.compile(BOUNDARY, re.I)
# Match Python regex IGNORECASE while retaining original offsets.
SPECIAL = str.maketrans({"İ": "i", "ı": "i", "ſ": "s", "K": "k"})


def fold(text):
    return (
        text.lower().translate(SPECIAL)
        if text.isascii()
        else text.translate(SPECIAL).lower()
    )


def load_rules(path=RULES):
    data = json.loads(Path(path).read_text())
    if (
        not isinstance(data, dict)
        or set(data) != KEYS | {"version"}
        or data["version"] != 1
    ):
        raise ValueError("Invalid filter rules keys or version")
    for key in KEYS:
        values = data[key]
        if not isinstance(values, list) or any(
            not isinstance(term, str) or not term.strip() or term != term.strip()
            for term in values
        ):
            raise ValueError(f"Expected a list of nonblank strings for {key}")
    return data


class AhoMatcher:
    def __init__(self, terms):
        groups = {}
        for priority, term in enumerate(terms):
            groups.setdefault(fold(term), []).append(
                (priority, len(term), term.isascii())
            )
        self.machine = ahocorasick.Automaton()
        for key, values in groups.items():
            self.machine.add_word(key, values)
        self.machine.make_automaton()
        self.empty = not groups

    def findall(self, text):
        if self.empty:
            return []
        starts = {}
        for end, values in self.machine.iter(fold(text)):
            for priority, length, bounded in values:
                start = end - length + 1
                if bounded and (
                    start > 0
                    and WORD.fullmatch(text[start - 1])
                    or end + 1 < len(text)
                    and WORD.fullmatch(text[end + 1])
                ):
                    continue
                candidate = priority, end
                if start not in starts or candidate < starts[start]:
                    starts[start] = candidate
        cursor = 0
        result = []
        for start, (_, end) in sorted(starts.items()):
            if start >= cursor:
                result.append(text[start : end + 1])
                cursor = end + 1
        return result


def compile_terms(terms, backend=None):
    terms = sorted(set(filter(None, terms)), key=lambda term: (-len(term), term))
    backend = backend or os.getenv("ARGUS_MATCHER", "aho")
    if backend == "aho":
        return AhoMatcher(terms)
    if backend == "regex":
        regex = "|".join(
            (
                rf"(?<!{BOUNDARY}){re.escape(term)}(?!{BOUNDARY})"
                if term.isascii()
                else re.escape(term)
            )
            for term in terms
        )
        return re.compile(regex or r"(?!)", re.I)
    raise ValueError(f"Unsupported matcher: {backend}")
