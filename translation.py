"""English translations of Japanese and Korean public feed text."""

import hashlib
import json
import re
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx

ENDPOINT = "https://translate.googleapis.com/translate_a/single"
SCRIPTS = {"ja": r"[ぁ-ゖァ-ヺ]", "ko": r"[가-힣ᄀ-ᇿ]"}


def language(article):
    text = article["title"] + " " + (article.get("summary") or "")
    counts = {code: len(re.findall(pattern, text)) for code, pattern in SCRIPTS.items()}
    if any(counts.values()):
        return max(counts, key=counts.get)
    if re.search(r"[㐀-鿿]", article["title"]):
        return "zh"
    return "und"


def translate(text, source):
    response = httpx.get(
        ENDPOINT,
        params={"client": "gtx", "sl": source, "tl": "en", "dt": "t", "q": text},
        timeout=5,
    )
    response.raise_for_status()
    result = "".join(piece[0] or "" for piece in response.json()[0]).strip()
    if not result or result == text:
        raise ValueError("English translation unavailable")
    return result


def enrich(db, events, translator=translate):
    """Store successful results by source language and exact text across batches."""
    db.execute(
        "create table if not exists translations (id text primary key, text text)"
    )
    cache = dict(db.execute("select * from translations"))
    jobs = {}
    pending = []
    for event in events:
        event.pop("translation", None)
        for article in event["articles"]:
            source = language(article)
            article["language"] = source
            article.pop("translation", None)
            if source not in SCRIPTS:
                continue
            article["translation"] = {"language": "en", "status": "unavailable"}
            for field in ("title", "summary"):
                text = article.get(field)
                if not text:
                    continue
                key = hashlib.sha256(json.dumps([source, text]).encode()).hexdigest()
                if key not in cache:
                    jobs[key] = (text, source)
                pending.append((article, field, key))

    deadline = time.monotonic() + 240

    def attempt(batch):
        if time.monotonic() >= deadline:
            return {}
        marker = "[ARGUS-" + uuid.uuid4().hex[:10] + "]"
        keys, texts = zip(*[(key, text) for key, (text, _) in batch])
        try:
            result = translator(("\n\n" + marker + "\n\n").join(texts), batch[0][1][1])
        except (httpx.HTTPError, ValueError, TypeError, KeyError, IndexError):
            result = ""
        parts = result.split(marker)
        if not result or len(parts) != len(keys):
            if len(batch) == 1:
                return {}
            midpoint = len(batch) // 2
            return attempt(batch[:midpoint]) | attempt(batch[midpoint:])
        return {
            key: part.strip()
            for key, part, text in zip(keys, parts, texts)
            if part.strip()
            and part.strip() != text
            and not re.search(SCRIPTS[batch[0][1][1]], part)
        }

    batches = []
    for source in SCRIPTS:
        batch, size = [], 0
        for key, job in jobs.items():
            if job[1] != source:
                continue
            length = len(job[0].encode()) + 40
            if batch and size + length > 1700:
                batches.append(batch)
                batch, size = [], 0
            batch.append((key, job))
            size += length
        if batch:
            batches.append(batch)
    successful = {}
    with ThreadPoolExecutor(max_workers=12) as pool:
        for results in pool.map(attempt, batches):
            successful.update(results)
    with db:
        db.executemany(
            "insert or replace into translations values (?,?)", successful.items()
        )
    cache.update(successful)
    for article, field, key in pending:
        if key in cache:
            article["translation"][field] = cache[key]
    for event in events:
        for article in event["articles"]:
            if trans := article.get("translation"):
                if trans.get("title") or trans.get("summary"):
                    trans["status"] = "partial"
                if trans.get("title") and (
                    not article.get("summary") or trans.get("summary")
                ):
                    trans["status"] = "translated"
        origin = next(
            (
                article
                for article in event["articles"]
                if article["title"].removesuffix(" - " + article["publisher"])
                == event["title"]
            ),
            None,
        )
        if origin and origin.get("translation"):
            event["translation"] = origin["translation"]
            event["language"] = origin["language"]
