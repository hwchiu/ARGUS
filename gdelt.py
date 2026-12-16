"""GDELT DOC discovery uses first-seen time, not publisher time."""

import json
from datetime import datetime, UTC
from urllib.parse import urlencode, urlsplit


def endpoint(query, start, end):
    stamp = lambda ts: datetime.fromtimestamp(ts, UTC).strftime("%Y%m%d%H%M%S")
    return "https://api.gdeltproject.org/api/v2/doc/doc?" + urlencode(
        dict(
            query=query,
            mode="ArtList",
            format="json",
            maxrecords=250,
            startdatetime=stamp(start),
            enddatetime=stamp(end),
        )
    )


def articles(data):
    docs = json.loads(data)["articles"]
    if not isinstance(docs, list):
        raise ValueError("Malformed GDELT response")
    rows = []
    for doc in docs:
        url = urlsplit(doc["url"])
        if url.scheme not in {"http", "https"} or not url.hostname or not doc["title"]:
            raise ValueError("Invalid GDELT article")
        seen = datetime.strptime(doc["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        rows.append(
            dict(
                title=doc["title"],
                url=doc["url"],
                publisher=doc.get("domain") or url.hostname,
                ts=int(seen.timestamp()),
                time_basis="gdelt_seen",
                summary="",
                provider="GDELT",
                source_country=doc.get("sourcecountry"),
                source_language=doc.get("language"),
            )
        )
    return rows
