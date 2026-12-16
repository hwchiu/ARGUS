"""Score independent event IDs, with explicit misses and false positives."""

import json, sys


def score(gold, groups):
    gold = set(gold)
    found = set()
    for name in ["broad", "source", "entity", "gap", "reconcile"]:
        before = len(found & gold)
        found.update(groups.get(name, []))
        n = len(found & gold)
        yield dict(
            stage=name,
            gain=n - before,
            recall=n / len(gold) if gold else None,
            precision=n / len(found) if found else None,
            miss=sorted(gold - found),
            extra=sorted(found - gold),
        )


if __name__ == "__main__":
    print(json.dumps(list(score(**json.load(open(sys.argv[1])))), indent=2))
