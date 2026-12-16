import calendar, feedparser, httpx
from datetime import datetime, UTC
from urllib.parse import urlencode, urlsplit
import os
import gdelt
from taxonomy import searches
from domain import groups
from trafilatura import extract

DAY = 86400
feeds = {
    "TechNews": "https://technews.tw/category/semiconductor/feed/",
    "NVIDIA Blog": "https://feeds.feedburner.com/nvidiablog",
    "Semiconductor Digest": "https://www.semiconductor-digest.com/feed/",
}


def plan_domains():
    yield from searches()
    if os.getenv("ARGUS_GDELT") == "1":
        yield ("broad", "semiconductor", "gdelt"), "跨領域"
    yield ("broad", "semiconductor", "en"), "跨領域"
    yield ("broad", "半導體", "zh"), "跨領域"
    yield ("broad", "半導体", "ja"), "跨領域"
    yield ("broad", "반도체", "ko"), "跨領域"
    yield ("broad", "semiconductor export controls", "en"), "Government"
    for url in feeds.values():
        yield ("source", url, ""), (
            "Fabless" if url == feeds["NVIDIA Blog"] else "跨領域"
        )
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


def parse(data):
    f = feedparser.parse(data)
    if not f.version or f.bozo:
        raise ValueError("invalid feed")
    rows = []
    for e in f.entries:
        stamp = e.get("published_parsed") or e.get("updated_parsed")
        url = e.get("link", "")
        if (
            not stamp
            or urlsplit(url).scheme not in ("http", "https")
            or not e.get("title")
        ):
            raise ValueError("invalid item")
        rows.append(
            dict(
                title=e.title,
                url=url,
                ts=calendar.timegm(stamp),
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
    region = {"zh": "TW", "en": "US", "ja": "JP", "ko": "KR"}[lang]
    code = "zh-TW" if lang == "zh" else lang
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
    is_gdelt = lang == "gdelt"
    pending = [(start - 3 * DAY, end)]
    rows = {}
    issues = set()
    calls = 0
    while pending and calls < 9:
        lo, hi = pending.pop()
        url = (
            gdelt.endpoint(q, lo, hi)
            if is_gdelt
            else (q if channel == "source" else search(q, lang, lo, hi))
        )
        calls += 1
        try:
            batch = gdelt.articles(fetch(url)) if is_gdelt else parse(fetch(url))
        except Exception as exc:
            issues.add(type(exc).__name__)
            continue
        for row in batch:
            if lo <= row["ts"] < hi:
                rows[row["url"], row["title"], row["summary"]] = row
        if channel == "source":
            if not batch or min(x["ts"] for x in batch) > lo:
                issues.add("short history")
        elif len(batch) >= (250 if is_gdelt else 100):
            if hi - lo >= (1800 if is_gdelt else DAY + 1):
                mid = (hi + lo) // 2
                pending.extend([(lo, mid), (mid, hi)])
            else:
                issues.add("result cap")
    if pending:
        issues.add("request limit")
    return list(rows.values()), sorted(issues), calls
