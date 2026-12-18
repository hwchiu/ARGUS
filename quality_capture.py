"""Read-only retrospective capture. One RSS response per probe, no daily writes."""

import argparse, json, time, hashlib
from pathlib import Path
from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
from acquisition import DAY, read, parse, search, plan, feeds
from global_news import expansion


def schedule(end, days):
    for offset in range(days):
        yield ("history", "semiconductor", "en"), end - offset * DAY
    for t in list(plan()) + [t for t, _ in expansion([], end // DAY)]:
        if t[0] == "source" or t[0] == "broad" or (t[0] == "entity" and "-" in t[2]):
            yield t, end


def capture(job):
    (channel, q, lang), end = job
    start = end - DAY
    url = q if channel == "source" else search(q, lang, start, end)
    out = dict(
        channel=channel,
        query=q,
        lang=lang,
        url=url,
        start=start,
        end=end,
        observed=int(time.time()),
        rows=[],
        issues=[],
    )
    t = time.monotonic()
    try:
        raw = read(url)
        out["sha256"] = hashlib.sha256(raw).hexdigest()
        issues = set()
        rows = parse(raw, issues)
        out["issues"] = sorted(issues)
        if channel != "source" and len(rows) >= 100:
            out["issues"].append("result cap")
        if channel == "source" and (not rows or min(a["ts"] for a in rows) > start):
            out["issues"].append("short history")
        out["rows"] = [{k: v for k, v in a.items() if k != "summary"} for a in rows]
    except Exception as e:
        out["issues"] = [type(e).__name__]
    out["seconds"] = round(time.monotonic() - t, 3)
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("date", help="Taipei date at 07:00")
    p.add_argument("file", type=Path)
    p.add_argument("--days", type=int, default=30)
    p.add_argument(
        "--compare",
        action="store_true",
        help="append equal-budget English controls and up to eight fallback probes",
    )
    a = p.parse_args()
    end = int(
        datetime.strptime(a.date, "%Y-%m-%d")
        .replace(hour=7, tzinfo=timezone(timedelta(hours=8)))
        .timestamp()
    )
    if end > time.time() or a.days < 1:
        p.error("use past cutoff and positive days")
    with a.file.open("x") as f, ThreadPoolExecutor(5) as pool:
        first = []
        for r in pool.map(capture, schedule(end, a.days)):
            first.append(r)
            print(json.dumps(r, ensure_ascii=False), file=f, flush=True)
            print(r["channel"], r["lang"], len(r["rows"]), r["issues"], flush=True)
        if a.compare:
            reverse = {v: k for k, v in feeds.items()}
            controls = [
                (("control", "semiconductor", r["lang"]), end)
                for r in first
                if r["channel"] == "broad"
                and "-" in r["lang"]
                and not r["lang"].startswith("en")
            ]
            gaps = list(
                dict.fromkeys(
                    (
                        (
                            "gap",
                            reverse.get(r["query"], r["query"])
                            + (" 晶片" if r["lang"] == "zh" else " chip"),
                            r["lang"] or "en",
                        ),
                        end,
                    )
                    for r in first
                    if r["channel"] != "history" and r["issues"]
                )
            )[:8]
            for r in pool.map(capture, controls + gaps):
                print(json.dumps(r, ensure_ascii=False), file=f, flush=True)


if __name__ == "__main__":
    main()
