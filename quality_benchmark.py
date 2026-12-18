"""Blind, stratified title audit. Benchmark artifacts contain no article text."""

import argparse, hashlib, json
from collections import Counter, defaultdict
from pathlib import Path


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def inside(r):
    return [a for a in r["rows"] if r["start"] <= a["ts"] < r["end"]]


def headline(a):
    return a["title"].removesuffix(" - " + a["publisher"]).strip()


def summarize(records):
    rows = [a for r in records for a in inside(r)]
    return dict(
        probes=len(records),
        errors=sum(not r["rows"] and bool(r["issues"]) for r in records),
        capped=sum("result cap" in r["issues"] for r in records),
        raw=sum(len(r["rows"]) for r in records),
        in_window=len(rows),
        distinct_urls=len({a["url"] for a in rows}),
        distinct_titles=len({headline(a) for a in rows}),
        nonempty=sum(bool(inside(r)) for r in records),
        seconds=round(sum(r["seconds"] for r in records), 2),
    )


def sample(records, n=10):
    pool = defaultdict(dict)
    for r in records:
        if r["channel"] != "broad":
            continue
        for a in inside(r):
            t = headline(a)
            pool[r["lang"]][digest(t)] = a
    seen = set()
    for lang, group in sorted(pool.items()):
        keys = sorted(set(group) - seen)[:n]
        for k in keys:
            seen.add(k)
            yield k, lang, group[k]


def measure(rows, rule):
    labels = [(r["label"], rule(r)) for r in rows if r["label"] != "?"]
    tp = sum(y == "+" and hit for y, hit in labels)
    fp = sum(y == "-" and hit for y, hit in labels)
    fn = sum(y == "+" and not hit for y, hit in labels)
    return dict(
        tp=tp,
        fp=fp,
        fn=fn,
        tn=len(labels) - tp - fp - fn,
        precision=round(tp / (tp + fp), 4) if tp + fp else None,
        recall=round(tp / (tp + fn), 4) if tp + fn else None,
    )


def evaluate(rows):
    if (
        not rows
        or len(set(x["id"] for x in rows)) != len(rows)
        or any(x["label"] not in ("+", "-", "?") for x in rows)
    ):
        raise ValueError("missing or duplicate labels")
    return dict(
        n=len(rows),
        excluded=sum(r["label"] == "?" for r in rows),
        direct=measure(rows, lambda r: r["tier"] == "direct"),
        vector=measure(rows, lambda r: r["vector"]),
        union=measure(rows, lambda r: r["tier"] == "direct" or r["vector"]),
    )


def result(rows):
    return dict(
        all=evaluate(rows),
        markets={
            m: evaluate([r for r in rows if r["market"] == m])
            for m in sorted(set(r["market"] for r in rows))
        },
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("file", type=Path)
    p.add_argument("--labels", type=Path)
    p.add_argument("--rescore", action="store_true")
    a = p.parse_args()
    if a.rescore:
        print(json.dumps(result(json.loads(a.file.read_text())["audit"]), indent=2))
        return
    records = [json.loads(s) for s in a.file.read_text().splitlines()]
    picks = list(sample(records))
    if not a.labels:
        for k, m, row in picks:
            print(k, m, headline(row))
        return
    from discovery import prepare
    import semantic

    labels = json.loads(a.labels.read_text())
    if set(labels) != {k for k, _, _ in picks}:
        raise ValueError("labels must match the frozen sample")
    rows = [prepare([dict(r, summary="")])[0] for _, _, r in picks]
    model = semantic.score(rows)
    if model["status"] != "ready":
        raise RuntimeError(model)
    audit = [
        dict(
            id=k,
            market=m,
            label=labels[k],
            tier=row["relevance"]["tier"],
            vector=row["embedding"]["matched"],
            similarity=row["embedding"]["cosine"],
        )
        for (k, m, _), row in zip(picks, rows)
    ]
    groups = {
        name: summarize([r for r in records if r["channel"] == name])
        for name in sorted(set(r["channel"] for r in records))
    }
    print(
        json.dumps(
            dict(
                capture_sha256=digest(a.file.read_text()),
                cutoff=max(r["end"] for r in records),
                groups=groups,
                model=model,
                metrics=result(audit),
                audit=audit,
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
