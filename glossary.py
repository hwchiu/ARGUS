"""Local context rules for ambiguous terms."""

import json
import re
from pathlib import Path

rules = {
    term.casefold(): rule
    for term, rule in json.loads(
        (Path(__file__).parent / "domains/semiconductor/glossary.json").read_text()
    ).items()
}


def contains(term, text):
    boundary = r"[a-z0-9\u00c0-\u024f]"
    expression = re.escape(term)
    if term.isascii():
        expression = rf"(?<!{boundary}){expression}(?!{boundary})"
    return bool(re.search(expression, text, re.I))


def sense(term, title):
    rule = rules.get(term.casefold())
    if rule is None:
        return "unlisted"
    positive = any(contains(word, title) for word in rule["positive"])
    negative = any(contains(word, title) for word in rule["negative"])
    if positive and negative:
        return "unresolved"
    if negative:
        return "other"
    return "industry" if positive else "unresolved"
