"""One-response-per-edition diagnostic. Never advances the production watermark."""

import argparse, json, os, sqlite3, time
from pathlib import Path
from acquisition import DAY, read, search, parse
from discovery import registry, prepare, geo_stats
from semantic import score
from translation import enrich
from domain import classify


def probe(edition, topic, end, fetch=read):
    lang = edition.split("-")[0]
    term = topic["terms"].get(lang, topic["terms"]["en"])
    issues = set()
    try:
        rows = parse(fetch(search(term, edition, end - DAY, end)), issues)
    except Exception as exc:
        return [], {"edition": edition, "issues": [type(exc).__name__]}
    if len(rows) >= 100:
        issues.add("result cap")
    for a in rows:
        a.update(edition=edition, provider="Google News RSS", summary="")
    return rows, dict(
        edition=edition,
        query=term,
        raw=len(rows),
        in_window=sum(end - DAY <= a["ts"] < end for a in rows),
        issues=sorted(issues),
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("editions", nargs="+", choices=registry["editions"])
    p.add_argument("--output", type=Path, required=True)
    args = p.parse_args()
    if not os.getenv("ARGUS_MODEL_DIR") or not os.getenv("ARGUS_MT_DIR"):
        p.error("set ARGUS_MODEL_DIR and ARGUS_MT_DIR")
    if args.output.exists():
        p.error("choose a new output path")
    end = int(time.time())
    rows = []
    ledger = []
    for edition in dict.fromkeys(args.editions):
        batch, stats = probe(edition, registry["topics"][0], end)
        rows.extend(batch)
        ledger.append(stats)
    rows = prepare(rows)
    model = score(rows)
    events = [
        dict(title=a["title"], articles=[a], entities=classify(a["title"])[0])
        for a in rows
    ]
    db = sqlite3.connect(":memory:")
    try:
        enrich(db, events)
    finally:
        db.close()
    report = dict(
        scope="unfiltered RSS samples, titles only",
        end=end,
        ledger=ledger,
        semantic=model,
        geography=geo_stats(events),
        articles=len(rows),
        pending=sum(not a["display_title"] for a in rows),
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as f:
        json.dump(dict(report, rows=rows), f, ensure_ascii=False)
    if (
        not rows
        or model["status"] != "ready"
        or report["pending"]
        or any(t["issues"] or not t.get("in_window") for t in ledger)
    ):
        raise SystemExit(2)


if __name__ == "__main__":
    main()
