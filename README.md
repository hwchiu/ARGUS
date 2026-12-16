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

## Language, coverage and domain research

Daily headlines use ISO language metadata (pycountry), script checks, OpenCC and statistical detection (langid with langdetect fallback). Traditional Chinese and English remain readable as supplied. Other languages use English translation. Raw titles and language metadata stay in the JSON evidence. The UI and Markdown use display_title only. A failed headline is marked pending, makes an otherwise complete batch partial and is retried in the next morning runs (up to 100 events within seven days). Legacy snapshots need re-enrichment. Short, mixed-script and all-Han titles still require auditing.

Set ARGUS_TRANSLATE_URL to a full OpenAI-compatible chat completions endpoint and ARGUS_TRANSLATE_MODEL to its model ID. ARGUS_TRANSLATE_TOKEN is optional for trusted local servers. Use secrets in the runtime environment only. Without a configured endpoint or local pack directory the batch submits public titles and available excerpts to the existing Google Translate web endpoint, which has no availability guarantee. A configured model failure never forwards data to a second service. SQLite caches successful outputs. The English language check cannot verify factual fidelity.

### Multi-market discovery · F17–F19

The shared registry is [sources.json](domains/semiconductor/sources.json). Set ARGUS_SOURCES to a trusted replacement JSON path readable by both agent and web. Restart after a change. Add an HTTPS RSS/Atom feed with a unique name and URL and an existing domain. HTML pages or arbitrary JSON require a new adapter. Editions and localized topic terms live separately from URLs. The first part of the market budget rotates localized probes. Company Master coverage over seven days allocates remaining slots. An edition is a retrieval parameter, never proof of geography.

**Provision CPU models once** on a Python 3.12 Linux x86-64 host. The installer downloads the SHA-256 pinned multilingual MiniLM tokenizer and quantized ONNX weights plus three Argos CTranslate2 packages. Check model licenses before redistribution. Do not commit weights or raw news. The default job does not download models.

```sh
python install_models.py state/models
export ARGUS_MODEL_DIR="$PWD/state/models" ARGUS_MT_DIR="$PWD/state/models"
export OPENBLAS_NUM_THREADS=1
python discovery_probe.py de-DE ja-JP ko-KR --output state/probe.json
```

The probe retains one full provider response per selected edition, strips summaries, reports the actual 24-hour subset separately and uses an in-memory translation cache. Use a new output name per run. Exit 2 means incomplete, capped, empty or pending. Inspect raw headlines in the private probe file for false matches. It never advances the daily watermark. For Compose, provision the agent volume with `docker compose run --rm agent python install_models.py /data/models` and persist ARGUS_MODEL_DIR and ARGUS_MT_DIR as /data/models for the scheduled job.

- F17 uses [multilingual MiniLM](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) with masked mean pooling and cosine similarity against ontology records and retrieval queries. ARGUS_SIMILARITY defaults to 0.45 for review only. Each GKG ZIP uses deterministic reservoir sampling of up to ARGUS_GKG_SAMPLE (96) lexical misses. The report records sample size, eligible misses and matches. This limits compute and leaves unsampled misses. Model errors degrade to rule processing and mark affected runs partial. An unset directory disables embeddings.
- F18 local [Argos packages](https://github.com/argosopentech/argospm-index) use SentencePiece and CTranslate2 for German, Japanese and Korean. With a local directory, other languages stay pending unless a repair endpoint is configured. Translation gates check English, digit sequences, detected companies, repeated text, and original-to-English cosine of at least 0.65 when embeddings are enabled. These experimental thresholds do not certify factual correctness. Failed local titles may use the configured OpenAI-compatible endpoint up to ARGUS_MT_REPAIR_LIMIT (12) calls per batch. The first service failure stops repairs. Without a local directory the legacy endpoint selection below applies.
- F19 keeps publisher location, company location, search edition and GKG location mentions distinct. Publisher host uses RSS source metadata when available. Exact publisher and canonical company records require ISO codes and an evidence URL. GeoNamesCache converts GKG FIPS codes to ISO. Unmapped countries remain unknown. Current seeds cover TechNews, DieSachsen, ad-hoc-news.de, NVIDIA and ASML. Store verified additions in the registry.
- Identical URL, title and summary in one batch retain acquisition task references in discovered_via. RSS transient errors get up to three attempts within nine total requests per query. Invalid entries flag the feed but valid siblings survive. An exhausted source leaves a coverage gap. No continuous listener is introduced.

Validation on 2026-12-16 used raw RSS samples of 48 German, 100 Japanese and 100 Korean headlines. 83 reached the vector threshold. 122 passed automated translation gates and 126 remained pending without live LLM credentials. Both 100-item responses were capped. Four GKG archives contributed 384 sampled misses and four additional review candidates. These are retrieval diagnostics, not estimates of accuracy or recall.

### Global exploration


The original plan is supplemented at runtime with up to ARGUS_MARKET_BUDGET queries (default 24). ARGUS_EDITIONS contains comma-separated language-region codes validated by Babel. Check provider support independently. global_news.expansion rotates ties, groups company master entries and prioritizes low coverage over seven days. This is additional retrieval cost, not a guaranteed recall gain. Market results are scored before and after translation. English-only evidence still needs review. GKG AllNames requires both company and technology evidence for additional review. Lead selection spreads attention across publishers and languages within priority bands. Publication market, publisher identity and company geography are distinct.

Dec 16 pre-production validation used four archived GKG files plus a separate 24-query market sample. Market counts were 1003 raw, 633 in 24 hours, 614 distinct headlines, 46 direct candidates, all English. Six queries reached the cap. Only direct market hits were imported. The snapshot includes 40 assisted translations and one verified English language correction. It does not demonstrate unattended translation, daily publishing, full-day archive coverage or independently measured precision and recall. Compare seven matched daily windows against an independent regional benchmark before release.

The daily Coverage Matrix groups recorded Source, Entity and Research tasks by domain. Broad discovery appears under the matching domain. Counts refer to tasks, and checked with zero results means only that the query returned nothing. Source failures and unresolved government or export-control tasks are prioritized as critical gaps. Research hits do not clear a primary collection failure. Legacy reports build the matrix from their recorded ledger at read time.

Run `python knowledge_audit.py` to inspect progress against the proposed v1 inventory. The curated registry can be inspected under Domain Knowledge. A source-backed entry in the registry does not enable a live source or change classifier behavior by itself.

## Knowledge 0.2 and GDELT raw ingestion

The daily plan now includes category-specific alias searches. Each new article receives matched registry IDs, subtype IDs, version and review prompts. Prompts are hypotheses. Review counts separately from verified impact rules. Historical reports retain the classifications produced at collection time.

The default morning run downloads both standard and translated GKG ZIP archives from https://data.gdeltproject.org/gdeltv2/ over HTTPS. No DOC API or enable flag is needed. A 24-hour UTC interval contains 96 quarter-hour slots and 192 files. Each run uses the previous cutoff inclusive and current cutoff exclusive. First use starts at the previous published run cutoff or 24 hours earlier on a clean database.

The reader checks archive name, ZIP CRC on full read, 27 columns and slot timestamp. It filters PAGE_TITLE and V2Organizations against semiconductor terms and records the GKG ID, source language when supplied, themes, organizations and archive URL. The timestamp is GDELT observation time. Archive bytes are temporary. Only matches, batch checkpoints and coverage metadata are retained.

A missing or corrupt file stays in raw_retry until a future morning run succeeds. Rows without usable titles or web links count as quality gaps and are excluded. A parsed file with these gaps is marked Partial and is not repeatedly downloaded. Review the GKG counters and individual ledger rows before interpreting the daily report. File counts include both streams and any recovery files. Full-day throughput and event recall require separate measurement.

## Alias glossary and optional Graph RAG service

Maintain ambiguous terms and context phrases in `domains/semiconductor/glossary.json`.
The glossary is shared by GKG relevance and company classification. Positive
context can resolve a listed alias. Negative context suppresses the alias.
Conflicting or missing context leaves it unresolved. Unlisted aliases continue
to resolve through the local Company Master. This approach is suitable for
known ambiguities such as UMC and BESI. New senses and headlines without enough
context still need review.

Set `ARGUS_ALIAS_SERVICE_URL` on the agent to the internal Graph RAG HTTP
endpoint. Pass it to the worker environment with `docker compose run --rm -e
ARGUS_ALIAS_SERVICE_URL -e ARGUS_ALIAS_SERVICE_TOKEN agent` when using Compose.
`ARGUS_ALIAS_SERVICE_TOKEN` is optional and sent as a Bearer token. Do not commit
the endpoint credentials.

The agent POSTs the public headline and unresolved glossary aliases, for example
`{"title":"UMC announces results","aliases":["UMC"]}`. The adapter should reply
with `{"matches":[{"alias":"UMC","canonical_name":"UMC"}]}` or
`{"matches":[]}` for insufficient evidence. Return public Company Master names.
ARGUS validates that each returned alias/name pair matches its local public
registry. Internal IDs and arbitrary service response fields are not persisted.

With no URL configured, the agent runs locally. Misses, invalid responses and
HTTP errors retain the local decision. Local negative matches are not sent.
Each request has a two-second HTTP timeout and a run allows up to 30 calls.
The first service error suspends remote calls for that run. Report evidence
records the resolution provider or fallback status in `alias_resolution`.
The HTTP contract is ready for an adapter to the existing Graph RAG service.
Live service compatibility requires verification when an endpoint is supplied.

## F07 screening configuration and F08 matcher

Edit `domains/semiconductor/filter_rules.json` to maintain supplementary
company aliases, technology and context terms, policy phrases, theme stems and
category exclusions. Maintain positive and negative alias context in
`domains/semiconductor/glossary.json`. The filtering configuration is
validated and compiled on process startup. Company Master and the domain
taxonomy still supply their existing terms. Theme entries contribute
candidates for review. An empty theme list disables that signal.

GDELT screening defaults to Aho–Corasick with the existing boundary and
leftmost-longest matching behavior. Set `ARGUS_MATCHER=regex` for the
comparison implementation. To replay both engines and compare decision hashes
and median archive scan time, run `python benchmark_filtering.py path/to/*.zip`.
The measured scan includes ZIP decode and filtering. It excludes downloading
and later daily-agent steps. Filter changes apply to subsequent runs.

F10 covers indirect impact discovery. Its inputs include a verified mapping
from places and infrastructure to facilities and operators, plus event
patterns such as earthquakes and power outages. F07 and F08 prepare filtering
and evidence handling for that work.

## F09–F12 intelligence validation

- F09 maps Chinese, Japanese, Korean and English phrases into shared industry
  concepts. Concept similarity can recover candidates into review without an
  external model. The initial vocabulary is curated and requires expansion.
- F10 matches operational hazards with known locations from the headline or
  GKG location field. The seed graph links Kumamoto and Kikuyo to JASM using a
  public TSMC source. Results are flagged as potential exposure. Neither the
  location match nor the facility relationship verifies a production outage.
- F11 preserves all review candidates. Set ARGUS_REVIEW_URL to a compatible
  chat completions endpoint, ARGUS_REVIEW_MODEL to the model name and optionally
  ARGUS_REVIEW_TOKEN_LLM to its token. Compose users can pass these with -e.
  Only public headlines are sent, up to 12 unique headlines per batch.
  Suggestions require an exact quote, stay advisory and never hide a candidate.
  With no endpoint the review state is pending. An error stops remote review
  for that run and leaves remaining candidates pending.
- F12 runs with `python evaluate_relevance.py`. The checked-in headline labels
  cover expected routing, cross-language concepts, geographic false matches
  and ambiguity. Treat these as regression cases. Production precision and
  recall require a larger independently labeled holdout sampled from GKG.
