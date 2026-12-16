"""Shared source configuration, geographic evidence and candidate provenance."""

import json, os
from pathlib import Path
from urllib.parse import urlsplit
from collections import Counter
import geonamescache
from domain import groups
from relevance import route

countries = geonamescache.GeonamesCache().get_countries()
fips = {v["fips"]: k for k, v in countries.items() if v["fips"]}


def https(url):
    u = urlsplit(url)
    return (
        u.scheme == "https"
        and u.hostname
        and not u.username
        and not u.password
        and not u.fragment
    )


def load(path):
    config = json.loads(Path(path).read_text())
    if config["version"] != 1:
        raise ValueError("unsupported source registry")
    for field in ("name", "url"):
        if len({row[field] for row in config["feeds"]}) != len(config["feeds"]):
            raise ValueError("duplicate source " + field)
    for row in config["feeds"]:
        if (
            not row["name"].strip()
            or not https(row["url"])
            or row["domain"] not in {*groups, "跨領域"}
        ):
            raise ValueError("invalid feed")
        if "publisher_country" in row:
            check(row["publisher_country"], row)
    for section in ("publishers", "companies"):
        for row in config[section].values():
            check(row["country"], row)
    if (
        not config.get("editions")
        or not config.get("topics")
        or any(not row.get("terms", {}).get("en") for row in config["topics"])
    ):
        raise ValueError("missing editions or topic fallback")
    if not all(code in countries for code in config["base_markets"].values()):
        raise ValueError("invalid base market")
    return config


def check(code, row):
    if code not in countries or not https(row.get("evidence", "")):
        raise ValueError("missing ISO country or evidence URL")


registry = load(
    os.getenv("ARGUS_SOURCES")
    or Path(__file__).parent / "domains/semiconductor/sources.json"
)
by_url = {f["url"]: f for f in registry["feeds"]}


def mentions(value):
    codes = {
        parts[2] for chunk in value.split(";") if len(parts := chunk.split("#")) >= 3
    }
    return sorted({fips[c] for c in codes if c in fips})


def geographic(article, config=registry):
    try:
        host = urlsplit(article.get("publisher_url") or article["url"]).hostname or ""
    except ValueError:
        host = ""
    article["publisher_host"] = host
    proof = config["publishers"].get(host)
    feed = by_url.get(article.get("feed_url"), {})
    if not proof and feed.get("publisher_country"):
        proof = dict(country=feed["publisher_country"], evidence=feed["evidence"])
    article["source_country"] = proof["country"] if proof else None
    article["country_evidence"] = proof["evidence"] if proof else None
    article["market"] = article.get("edition", "").partition("-")[2] or None


def prepare(rows):
    # Preserve every retrieval channel while merging identical evidence only.
    unique = {}
    for a in rows:
        geographic(a)
        k = (a["url"], a["title"], a["summary"])
        item = unique.setdefault(k, a)
        paths = item.setdefault("discovered_via", [])
        trace = {
            key: a.get(key)
            for key in ("provider", "edition", "feed_url", "gkg_id", "task_id")
        }
        if trace not in paths:
            paths.append(trace)
        if not item.get("relevance") and a.get("relevance"):
            item["relevance"] = a["relevance"]
        if a.get("source_country") and not item.get("source_country"):
            item.update(
                source_country=a["source_country"],
                country_evidence=a["country_evidence"],
            )
        item["mentioned_countries"] = sorted(
            set(item.get("mentioned_countries", []))
            | set(a.get("mentioned_countries", []))
        )
    result = list(unique.values())
    for a in result:
        if not a.get("relevance"):
            a["relevance"] = route(a["title"], "", "") or dict(
                tier="review",
                reason="來源命中，待核實產業關聯",
                title_terms=[],
                organization_terms=[],
                theme_terms=[],
                context=[],
            )
    return result


def geo_stats(events):
    articles = [a for e in events for a in e["articles"]]
    for e in events:
        e["company_locations"] = {
            n: registry["companies"][n]
            for n in e["entities"]
            if n in registry["companies"]
        }
    return dict(
        publisher_countries=dict(
            Counter(a.get("source_country") or "unknown" for a in articles)
        ),
        mentioned_countries=dict(
            Counter(c for a in articles for c in a.get("mentioned_countries", []))
        ),
        company_countries=dict(
            Counter(
                registry["companies"].get(n, {}).get("country", "unknown")
                for n in {n for e in events for n in e["entities"]}
            )
        ),
    )
