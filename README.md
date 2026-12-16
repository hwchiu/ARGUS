# ARGUS · Domain News Intelligence

Semiconductor morning batch • experimental, single Linux host • Python 3.12

Run once per Taiwan morning. The web process only reads reports and records review decisions. It never schedules searches. No hosted service, credentials or active schedule are included.

## Quick start

```sh
python3.12 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python domain.py
python -m unittest -v
python agent.py
# 0 completed queries, 2 partial report, 1 failed. Inspect partial results too.
python snapshot.py
uvicorn web:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000 and /docs. ARGUS_DB selects a persistent SQLite file (default state/argus.db). Keep it and offline snapshots private. Optional ARGUS_REVIEW_TOKEN enables review writes. Reviews record disposition only. They do not rewrite published evidence. Never expose this local reader directly to the Internet. Read endpoints have no authentication.

For Compose run docker compose build, docker compose up -d web and docker compose run --rm agent. See daily.cron for a 07:00 Asia/Taipei example. Use one scheduler only. Persist the same local volume across runs. Docker and cron require validation on the intended host. Monitor nonzero exits. Do not retry partial reports blindly.

## Data flow

1. domain.py loads public names, event trigger terms and ontology from domains/semiconductor. Edit those files to tune the batch. Keep internal identifiers outside this public repository.
2. acquisition.py builds four-language broad RSS searches, direct feeds and grouped entity queries. Feedparser handles RSS. Trafilatura extracts feed descriptions only. No publisher full-text bypass or unrestricted crawling. A result cap triggers bounded time subdivision. Short history, malformed items and HTTP errors mark gaps. Up to eight failed tasks receive an alternate keyword search. Fallback evidence never proves the primary query complete.
3. intelligence.py uses aliases and RapidFuzz. Different numbers flag review. Source timestamps are publication times. Event titles reflect first evidence. Inspect subsequent articles for corrections. Similar titles can be unrelated and translations can remain separate.
4. agent.py freezes the initial cutoff. Each query covers [last successful cutoff, current cutoff) plus 72 hours of overlap. First run starts at cutoff minus one day with extra overlap. RECOVERED on the first run means older material, not a proven prior miss. Each completed task is checkpointed. Restart an interrupted run that day to reuse it. A published day is immutable, including Partial or Failed. Failed query marks stay behind for the next morning. Publication and progress commit together. Linux flock prevents concurrent CLI runs. A 75-minute alarm terminates stuck runs. Long outages can exceed provider retention and query caps. Investigate repeated gaps manually.
5. web.py and index.html provide a Traditional Chinese reader, evidence, search, review, ledger, configuration inspection and exports. snapshot.py creates a standalone read-only HTML in state/. Browser print covers the current visible selection. JSON and Markdown cover the report.

## Quality checks

```sh
python -m unittest -v
pip install playwright
playwright install chromium
python ui_check.py http://127.0.0.1:8000
```

UI check assumes populated semiconductor data including TSMC. CHROMIUM can specify a local binary. For backups use SQLite online backup, run PRAGMA integrity_check on the restored database and compare reports before switching volumes.

See [validation](VALIDATION.md) for evidence and outstanding gates. Query completion cannot guarantee event recall.
