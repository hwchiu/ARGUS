import json, re, unicodedata
from pathlib import Path
from glossary import sense
from taxonomy import subtype_rules, topics

base = Path(__file__).parent / "domains/semiconductor"
events = json.loads((base / "events.json").read_text())
ontology = json.loads((base / "ontology.json").read_text())
groups = {}
for line in (base / "companies.txt").read_text().splitlines():
    key, *names = line.split("|")
    groups[key] = names
aliases = {
    a: name.split("/")[0]
    for names in groups.values()
    for name in names
    for a in name.split("/")
}


def validate():
    assert len(groups) == 12 and len(events) == 14
    assert len(aliases) == sum(len(n.split("/")) for g in groups.values() for n in g)
    assert len(set(aliases.values())) >= 106 and all(aliases)
    assert all(len(r) == 3 and all(r) for r in ontology["relations"])
    return len(set(aliases.values())), len(aliases), sum(map(len, events.values()))


def pattern(a):
    return re.compile(
        (
            r"(?<![a-z0-9])" + re.escape(a) + r"(?![a-z0-9])"
            if a.isascii()
            else re.escape(a)
        ),
        re.I,
    )


lookup = [(pattern(a), a, c) for a, c in aliases.items()]
rules = [(pattern(a), k, a) for k, v in events.items() for a in v]


def normalize(title):
    return unicodedata.normalize("NFKC", title)


def classify(title):
    title = normalize(title)
    entities = sorted(
        {
            c
            for p, alias, c in lookup
            if p.search(title) and sense(alias, title) in {"unlisted", "industry"}
        }
    )
    hits = {k: a for p, k, a in rules if p.search(title)}
    for rule, row in subtype_rules:
        if match := rule.search(title):
            hits.setdefault(row["category"], match.group())
    for rule, row in topics:
        if match := rule.search(title):
            if row["type"] in {"technology", "product", "policy"}:
                hits.setdefault(
                    {"technology": "技術", "product": "產品", "policy": "政策與管制"}[
                        row["type"]
                    ],
                    match.group(),
                )
    return entities, hits


if __name__ == "__main__":
    print(validate())
