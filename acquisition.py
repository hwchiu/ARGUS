import calendar, feedparser, httpx
from datetime import datetime, UTC
from urllib.parse import urlencode, urlsplit
from taxonomy import searches
from domain import groups
from trafilatura import extract

DAY = 86400
from discovery import by_url, registry

feeds = {row["name"]: url for url, row in by_url.items()}


def plan_domains():
    yield from searches()
    for topic in registry["topics"]:
        for lang, term in topic["terms"].items():
            if lang in registry["base_markets"]:
                yield ("broad", term, lang), topic["domain"]
    for url, spec in by_url.items():
        yield ("source", url, ""), spec["domain"]
    for category, names in groups.items():
        for i in range(0, len(names), 4):
            batch = names[i : i + 4]
            for lang, idx, term in [("en", 0, "semiconductor"), ("zh", -1, "半導體")]:
                yield (
                    "entity",
                    "("
                    + " OR ".join('"' + s.split("/")[idx] + '"' for s in batch)
                    + ") "
                    + term,
                    lang,
                ), category


def plan():
    for task, _ in plan_domains():
        yield task


def read(url):
    with httpx.stream(
        "GET",
        url,
        timeout=10,
        follow_redirects=True,
        headers={"User-Agent": "ARGUS/0.1 RSS reader"},
    ) as r:
        r.raise_for_status()
        data = bytearray()
        for chunk in r.iter_bytes():
            data.extend(chunk)
            if len(data) > 5000000:
                raise ValueError("oversize")
        return bytes(data)


def parse(data, issues=None):
    f = feedparser.parse(data)
    if not f.version or f.bozo:
        raise ValueError("invalid feed")
    rows = []
    for e in f.entries:
        stamp = e.get("published_parsed") or e.get("updated_parsed")
        url = e.get("link", "")
        if (
            not stamp
            or not urlsplit(url).hostname
            or urlsplit(url).scheme not in ("http", "https")
            or not e.get("title")
        ):
            if issues is None:
                raise ValueError("invalid item")
            issues.add("invalid item")
            continue
        rows.append(
            dict(
                title=e.title,
                url=url,
                ts=calendar.timegm(stamp),
                publisher_url=e.get("source", {}).get("href"),
                publisher=e.get("source", {}).get("title")
                or f.feed.get("title")
                or urlsplit(url).hostname,
                summary=extract(
                    "<html><body><article><p>"
                    + e.get("summary", "")[:6000]
                    + "</p></article></body></html>",
                    fast=True,
                )
                or "",
            )
        )
    return rows


def search(q, lang, lo, hi):
    lang, _, market = lang.partition("-")
    region = market or registry["base_markets"][lang]
    code = "zh-TW" if lang == "zh" else (lang + "-" + market if market else lang)
    date = lambda t: datetime.fromtimestamp(t, UTC).date().isoformat()
    return "https://news.google.com/rss/search?" + urlencode(
        dict(
            q=f"{q} after:{date(lo-DAY)} before:{date(hi+DAY)}",
            hl=code,
            gl=region,
            ceid=region + ":" + ("zh-Hant" if lang == "zh" else lang),
        )
    )


def collect(task, start, end, fetch=read):
    channel, q, lang = task
    pending = [(start - 3 * DAY, end)]
    rows = {}
    issues = set()
    calls = 0
    while pending and calls < 9:
        lo, hi = pending.pop()
        url = q if channel == "source" else search(q, lang, lo, hi)
        calls += 1
        try:
            for retry in range(3):
                try:
                    batch = parse(fetch(url), issues)
                    break
                except (httpx.TransportError, httpx.HTTPStatusError) as err:
                    if (
                        retry == 2
                        or calls >= 9
                        or (
                            isinstance(err, httpx.HTTPStatusError)
                            and err.response.status_code not in (408, 429)
                            and err.response.status_code < 500
                        )
                    ):
                        raise
                    import time

                    time.sleep(0.25 * 2**retry)
                    calls += 1
        except Exception as exc:
            issues.add(
                "HTTP " + str(exc.response.status_code)
                if isinstance(exc, httpx.HTTPStatusError)
                else type(exc).__name__
            )
            continue
        for row in batch:
            if lo <= row["ts"] < hi:
                if channel != "source":
                    row.update(edition=lang, provider="Google News RSS")
                else:
                    row.update(feed_url=q, provider="RSS")
                rows[row["url"], row["title"], row["summary"]] = row
        if channel == "source":
            if not batch or min(x["ts"] for x in batch) > lo:
                issues.add("short history")
        elif len(batch) >= 100:
            if hi - lo > DAY:
                mid = (hi + lo) // 2
                pending.extend([(lo, mid), (mid, hi)])
            else:
                issues.add("result cap")
    if pending:
        issues.add("request limit")
    return list(rows.values()), sorted(issues), calls
