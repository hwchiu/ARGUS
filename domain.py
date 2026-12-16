import json, re, unicodedata
from pathlib import Path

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


lookup = [(pattern(a), c) for a, c in aliases.items()]
rules = [(pattern(a), k, a) for k, v in events.items() for a in v]


def classify(title):
    title = unicodedata.normalize("NFKC", title)
    entities = sorted({c for p, c in lookup if p.search(title)})
    hits = {k: a for p, k, a in rules if p.search(title)}
    return entities, hits


if __name__ == "__main__":
    print(validate())
