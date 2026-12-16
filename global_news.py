"""Market editions are retrieval targets, never inferred publisher locations."""

from collections import Counter
import os
from babel import Locale
from domain import groups
from discovery import registry


def expansion(history, day):
    # Rotate ties and spend the finite query budget on underserved sectors and companies.
    editions = sorted(
        set(os.getenv("ARGUS_EDITIONS", ",".join(registry["editions"])).split(","))
    )
    for edition in editions:
        loc = Locale.parse(edition, sep="-")
        if not loc.territory or str(loc).replace("_", "-") != edition:
            raise ValueError("Invalid edition " + edition)
    budget = max(0, int(os.getenv("ARGUS_MARKET_BUDGET", "24")))
    # Reserve one topical probe per edition before allocating company searches.
    for offset in range(min(budget, len(editions))):
        edition = editions[(day + offset) % len(editions)]
        lang = edition.split("-")[0]
        topics = [x for x in registry["topics"] if lang in x["terms"]]
        if not topics:
            topics = registry["topics"]
            lang = "en"
        topic = topics[day % len(topics)]
        yield ("broad", topic["terms"][lang], edition), topic["domain"]
        budget -= 1
    counts = Counter(name for e in history for name in e["entities"])

    def rotate(seq):
        k = day % len(seq)
        return seq[k:] + seq[:k]

    queues = {}
    for sector, names in groups.items():
        names = sorted(
            rotate([n.split("/")[0] for n in names]), key=lambda n: counts[n]
        )
        queues[sector] = [names[i : i + 3] for i in range(0, len(names), 3)]
    batches = [
        (sum(counts[n] for n in names) / len(names), sector, names)
        for i in range(max(map(len, queues.values())))
        for sector, q in rotate(list(queues.items()))
        for names in q[i : i + 1]
    ]
    for i, (_, sector, names) in enumerate(
        sorted(batches, key=lambda x: x[0])[:budget]
    ):
        yield (
            "entity",
            " OR ".join('"' + n + '"' for n in names),
            editions[(day + i) % len(editions)],
        ), sector


def metrics(events, ledger):
    articles = [a for e in events for a in e["articles"]]
    return dict(
        articles=len(articles),
        publishers=len(set(a["publisher"] for a in articles)),
        languages=dict(Counter(a["language"] for a in articles)),
        pending=sum(not a.get("display_title") for a in articles),
        translated=sum(bool(a.get("translation", {}).get("title")) for a in articles),
        companies={
            k: sum(any(n.split("/")[0] in e["entities"] for e in events) for n in ns)
            for k, ns in groups.items()
        },
        editions={
            edition: {
                "queries": len(tasks),
                "complete": sum(not t["issues"] for t in tasks),
                "rows": sum(t["count"] for t in tasks),
            }
            for edition in sorted({t["lang"] for t in ledger if "-" in t["lang"]})
            for tasks in [
                [
                    t
                    for t in ledger
                    if t["lang"] == edition and t["channel"] in ("entity", "broad")
                ]
            ]
        },
    )


def diversify(events):
    """Select within priority bands by least-used language and publisher."""
    seen, media = Counter(), Counter()
    result = []
    for high in (True, False):
        pool = [
            e
            for e in events
            if bool(e["priority"]) == high
            and e["relevance_tier"] in ("direct", "unrated")
            and e.get("display_title")
        ]
        while pool and len(result) < 5:

            def cost(e):
                a = e["articles"][0]
                return (media[a["publisher"]], seen[a["language"]], -e["ts"])

            event = min(pool, key=cost)
            pool.remove(event)
            a = event["articles"][0]
            seen[a["language"]] += 1
            media[a["publisher"]] += 1
            result.append(event["id"])
    return result
