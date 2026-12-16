"""GDELT 2.1 GKG and translated GKG quarter-hour partitions."""

import html
import re
import zipfile
import zlib
from datetime import UTC, datetime
from tempfile import SpooledTemporaryFile
from urllib.parse import urlsplit

import httpx
from domain import groups
from taxonomy import knowledge

BASE = "https://data.gdeltproject.org/gdeltv2/"
STEP = 900
RAW = "gkg"
TITLE = re.compile(r"<PAGE_TITLE>(.*?)</PAGE_TITLE>")
LANG = re.compile(r"srclc:([a-z]{3})")
# Short and diversified company names need independent semiconductor context.
TERMS = [
    "semiconductor",
    "semiconductors",
    "chipmaker",
    "chipmakers",
    "chipmaking",
    "chips",
    "foundry",
    "wafer",
    "wafers",
    "DRAM",
    "NAND",
    "HBM",
    "EUV",
    "半導體",
    "半导体",
    "半導体",
    "晶片",
    "芯片",
    "반도체",
    "메모리칩",
]
for category, names in groups.items():
    if category not in {"Cloud", "EndMarkets", "Government", "Infrastructure"}:
        TERMS.extend(
            alias
            for name in names
            for alias in name.split("/")
            if len(alias) >= 3 and alias != "Intel"
        )
for record in knowledge["records"]:
    if record["type"] in {"product", "technology"}:
        TERMS.extend([record["name"], *record["aliases"].get("en", [])])
MATCH = re.compile(
    "|".join(
        (
            r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])"
            if term.isascii()
            else re.escape(term)
        )
        for term in sorted(set(TERMS))
    ),
    re.I,
)


def tasks(start, end):
    # Assign slots by GDELT timestamp. Retry late files by exact URL next run.
    for ts in range(((start + STEP - 1) // STEP) * STEP, end, STEP):
        stamp = datetime.fromtimestamp(ts, UTC).strftime("%Y%m%d%H%M%S")
        for suffix in (".gkg.csv.zip", ".translation.gkg.csv.zip"):
            yield ("source", BASE + stamp + suffix, RAW)


def parse(stream, url):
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
                if not MATCH.search(headline + " " + orgs):
                    continue
                lang = LANG.search(fields[25].decode(errors="replace"))
                rows.append(
                    dict(
                        title=headline,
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
                )
    if not total:
        raise ValueError("empty GKG archive")
    return rows, ([f"{skipped} unusable records"] if skipped else []), total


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
                rows, issues, total = parse(stream, url)
                return (
                    rows,
                    issues,
                    attempt,
                    dict(scanned=total, bytes=stream.seek(0, 2)),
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
