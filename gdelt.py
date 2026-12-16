"""GDELT 2.1 GKG and translated GKG quarter-hour partitions."""

import html, os, random
from discovery import mentions
import semantic
import re
import zipfile
import zlib
from datetime import UTC, datetime
from tempfile import SpooledTemporaryFile
from urllib.parse import urlsplit

import httpx
from relevance import route, companies, technologies

BASE = "https://data.gdeltproject.org/gdeltv2/"
STEP = 900
RAW = "gkg"
TITLE = re.compile(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>")
LANG = re.compile(r"srclc:([a-z]{3})")


def tasks(start, end):
    # Assign slots by GDELT timestamp. Retry late files by exact URL next run.
    for ts in range(((start + STEP - 1) // STEP) * STEP, end, STEP):
        stamp = datetime.fromtimestamp(ts, UTC).strftime("%Y%m%d%H%M%S")
        for suffix in (".gkg.csv.zip", ".translation.gkg.csv.zip"):
            yield ("source", BASE + stamp + suffix, RAW)


def parse(stream, url, metrics=None):
    pool = []
    misses = 0
    budget = (
        int(os.getenv("ARGUS_GKG_SAMPLE", "96")) if os.getenv("ARGUS_MODEL_DIR") else 0
    )
    rng = random.Random(url)
    name = url.rsplit("/", 1)[1]
    stamp = name[:14]
    ts = int(datetime.strptime(stamp, "%Y%m%d%H%M%S").replace(tzinfo=UTC).timestamp())
    rows = []
    skipped = total = 0
    with zipfile.ZipFile(stream) as archive:
        if (
            archive.namelist() != [name[:-4]]
            or archive.infolist()[0].file_size > 512 * 1024**2
        ):
            raise ValueError("unexpected GKG archive")
        with archive.open(name[:-4]) as records:
            for line in records:
                if not line.strip():
                    continue
                total += 1
                fields = line.rstrip(b"\r\n").split(b"\t")
                if len(fields) != 27 or fields[1] != stamp.encode():
                    raise ValueError("unexpected GKG record")
                link = fields[4].decode(errors="replace")
                if not link.startswith(("http://", "https://")):
                    skipped += 1
                    continue
                title = TITLE.search(fields[26].decode(errors="replace"))
                headline = html.unescape(title[1]).strip() if title else ""
                orgs = fields[13].decode(errors="replace")
                if not headline:
                    skipped += 1
                    continue
                locations = fields[9].decode(errors="replace")
                decision = route(
                    headline, orgs, fields[7].decode(errors="replace"), locations
                )
                if not decision:
                    # V2.1 ALLNAMES contains name,offset pairs. Never promote these to direct.
                    names = fields[23].decode(errors="replace")
                    if (
                        names
                        and companies.findall(names)
                        and technologies.findall(names)
                    ):
                        decision = route(headline, names, "", locations)
                        if decision and decision["tier"] != "noise":
                            decision.update(
                                tier="review",
                                reason="GKG AllNames 補充線索，需核對原文",
                            )
                            decision["all_names"] = decision["organization_terms"]
                            decision["organization_terms"] = []
                if not decision:
                    misses += 1
                    slot = len(pool) if len(pool) < budget else rng.randrange(misses)
                    if slot >= budget:
                        continue
                lang = LANG.search(fields[25].decode(errors="replace"))
                row = dict(
                    mentioned_countries=mentions(locations),
                    title=headline,
                    relevance=decision,
                    url=link,
                    publisher=fields[3].decode(errors="replace")
                    or urlsplit(link).hostname,
                    summary="",
                    provider="GDELT",
                    time_basis="gdelt_seen",
                    ts=ts,
                    source_language=lang[1] if lang else "und",
                    gkg_id=fields[0].decode(),
                    archive=url,
                    organizations=orgs.split(";")[:20],
                    themes=fields[7].decode(errors="replace").split(";")[:20],
                )
                if decision:
                    rows.append(row)
                elif slot == len(pool):
                    pool.append(row)
                else:
                    pool[slot] = row
    stats = semantic.score(pool)
    if metrics is not None:
        metrics.update(semantic=dict(stats, eligible=misses))
    rows.extend(a for a in pool if a.get("relevance"))
    if not total:
        raise ValueError("empty GKG archive")
    issues = [f"{skipped} unusable records"] if skipped else []
    if stats["status"] == "unavailable":
        issues.append("embedding unavailable")
    return rows, issues, total


def collect(url):
    for attempt in (1, 2):
        try:
            with SpooledTemporaryFile(max_size=8 * 1024**2) as stream:
                with httpx.stream("GET", url, timeout=30) as response:
                    response.raise_for_status()
                    for chunk in response.iter_bytes():
                        stream.write(chunk)
                        if stream.tell() > 64 * 1024**2:
                            raise ValueError("archive too large")
                metrics = {}
                rows, issues, total = parse(stream, url, metrics)
                return (
                    rows,
                    issues,
                    attempt,
                    dict(scanned=total, bytes=stream.seek(0, 2), **metrics),
                )
        except httpx.HTTPStatusError as exc:
            error = "HTTP " + str(exc.response.status_code)
            if exc.response.status_code < 500:
                break
        except (
            httpx.HTTPError,
            zipfile.BadZipFile,
            zlib.error,
            NotImplementedError,
            ValueError,
            RuntimeError,
            EOFError,
        ) as exc:
            error = type(exc).__name__
    return [], [error], attempt, dict(scanned=0, bytes=0)
