import re, hashlib, json
from rapidfuzz import fuzz
from domain import classify, events
from taxonomy import annotate


def key(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:24]


def words(s):
    return re.sub(r"[^\w]+", " ", s.casefold()).strip()


def merge(history, rows, start):
    changes = {}
    byurl = {r["url"]: e for e in history for r in e["articles"]}
    for r in sorted(rows, key=lambda a: a["ts"]):
        title = r["title"].removesuffix(" - " + r["publisher"])
        entities, hits = classify(title)
        category = next(iter(hits), "待分類")
        event = byurl.get(r["url"])
        if event and any(
            a["title"] == r["title"]
            and a["summary"] == r["summary"]
            and a["url"] == r["url"]
            for a in event["articles"]
        ):
            continue
        if not event:
            event = next(
                (
                    e
                    for e in reversed(history)
                    if abs(e["ts"] - r["ts"]) < 172800
                    and e["entities"] == entities
                    and e["category"] == category
                    and fuzz.ratio(words(e["title"]), words(title)) >= 92
                ),
                None,
            )
        if not event:
            event = dict(
                id=key([r["url"], title, r["ts"]]),
                title=title,
                ts=r["ts"],
                entities=entities,
                category=category,
                tags=hits,
                articles=[],
                priority=category in list(events)[:2],
                review=not entities or not hits,
            )
            history.append(event)
            event["change"] = "RECOVERED" if r["ts"] < start else "NEW"
        else:
            if event["id"] not in changes:
                event["change"] = "UPDATED"
            numbers = lambda x: re.findall(r"\d+(?:\.\d+)?%?", x)
            if numbers(title) != numbers(event["title"]):
                event.update(review=True, conflict=True)
            if re.search("更正|correction|corrected", title, re.I):
                event.update(change="CORRECTED", review=True)
        r["knowledge"] = annotate(title)
        event["articles"].append(r)
        if r.get("relevance", {}).get("tier") == "review":
            event["review"] = True
        tiers = {
            a.get("relevance", {}).get("tier", "unrated") for a in event["articles"]
        }
        event["relevance_tier"] = next(
            t for t in ("direct", "unrated", "review", "noise") if t in tiers
        )
        changes[event["id"]] = event
        byurl[r["url"]] = event
    return sorted(
        changes.values(), key=lambda e: (e["priority"], e["ts"]), reverse=True
    )
