# Discovery Quality Benchmark · 2026-12-18

**Decision — keep pre-production status.** This diagnostic does not establish global event recall. Baseline 6f451df. No production progress or report was written.

## What was measured

Cutoff 07:00 Asia/Taipei, 18 December 2026. The primary interval starts 07:00 on 17 December. One search response per probe, no 72-hour expansion in the diagnostic. Retrieval took place after the cutoff, so a provider could fill the response with newer results. The 30-day check repeats one US semiconductor query at daily boundaries, November 19 through December 18 inclusive. No original arrival history is available. The historical probe and the daily panel are separate requests. Do not sum them as independent articles.

| Panel | Probes | Raw | In window | Exact distinct titles | At cap | Errors |
|---|---:|---:|---:|---:|---:|---:|
| Broad | 24 | 1,449 | 564 | 373 | 11 | 0 |
| Direct feeds | 3 | 158 | 17 | 17 | 0 | 0 |
| Supplemental entity probes | 14 | 667 | 217 | 207 | 4 | 2 |
| Gap probes | 8 | 412 | 213 | 152 | 2 | 0 |
| US retrospective | 30 | 2,900 | 1,076 | 1,007 | 29 | 1 |

One feed had short history. Entity probes used empty prior history and exclude base company tasks. Gap probes used the same fallback formula on this smaller panel. GKG and production translations are outside this test. Distinct titles strip the publisher suffix and deduplicate exact text, not events. The live production collector on one US query used seven calls in 33.43 seconds, found 242 rows including overlap, 77 in the primary window, and still recorded a cap. The diagnostic and collector do not have equal budgets.

## Source cross-check

17 direct-feed headlines yielded 15 reference events after grouping two TSMC Texas angles and excluding one generic developer story. A single assistant reviewed titles and used multilingual keyword screening to identify corresponding stories. Six were identifiable in Broad, including policy, factory investment and chip diversion. The supplemental entity panel matched one and Gap matched three, all already seen by Broad. No match was confirmed for nine, including NoMIS Power, yieldWerx and ST optical interconnects. These are candidate misses. Title screening can miss other coverage. The reference feeds themselves are part of ARGUS, so adding them would guarantee 100% against this list by construction. This is not an independent A–E test. The [evidence manifest](coverage-2026-12-18.json) stores one example title hash per matched channel and event plus all source references.

## Routing audit

Take at most ten titles per sorted query locale, ascending SHA-256 of the stripped title, excluding titles already selected. This stratifies by query setting, not language, and overweights smaller pools. One assistant labeled before computing prediction scores. Relevant means actionable supply, operational, technical, investment, demand or policy content. Price-only moves, investment picks, ETF profiles, generic archives and data fields are negatives. Unclear headlines are excluded. Repeated events may appear under different titles. The sample is not externally adjudicated.

111 titles, 13 unclear, 55 relevant, 43 irrelevant. Direct rules produced 40 true positives and 30 false positives, missing 15. Adding vector matches as an experimental review pool recovered four for one additional false positive. It is not the production promotion rule.

| Method | Precision | Recall within labeled titles |
|---|---:|---:|
| Direct rules | 57.14% | 72.73% |
| Embeddings only | 60.61% | 36.36% |
| Direct or embedding | 58.67% | 80.00% |

English query locales accounted for 24 of 30 direct false positives, including ETFs and market-data pages. The other query locales accounted for 12 of 15 direct misses. No Korean broad title fell within this sample window. Per-locale small samples support diagnosis only.

## Controlled market comparison

One query per arm per edition. Same time filter, different collection instants. Columns of comparison in the evidence manifest are edition, raw in-window local and English counts, local-only distinct titles, English-only distinct titles and overlap. Counts do not establish relevance.

| Edition | Local term | English term | Shared titles |
|---|---:|---:|---:|
| France | 52 | 51 | 0 |
| Italy | 27 | 21 | 2 |
| Japan | 19 | 18 | 3 |
| Korea | 0 | 20 | 0 |
| Netherlands | 1 | 14 | 0 |
| Germany | 21 | 32 | 2 |

The Korean response contained 100 rows, all at or after cutoff. This supports a second-language probe when a capped query has poor window coverage. It does not prove Korean sources were unavailable in the morning.

## Reproduce

Run from repository root. Frozen [labels and predictions](2026-12-18.json) omit news text. Recalculate metrics without network or model downloads.

```sh
python quality_benchmark.py benchmarks/2026-12-18.json --rescore
python -m unittest -q
```

For a fresh sample use a new private path and a past date. Keep raw provider data outside Git. The first pass exposes only hashes, query locale and titles. Create a JSON object keyed by every hash with one of "+", "-" or "?" before scoring. Use the pinned weights described in the repository README. New queries can return different articles.

```sh
mkdir -p state
python quality_capture.py 2026-12-18 state/new.jsonl --days 30 --compare
python quality_benchmark.py state/new.jsonl > state/blind.txt
ARGUS_MODEL_DIR=state/models python quality_benchmark.py state/new.jsonl --labels state/labels.json > state/scored.json
```

The original capture hash covers the main panel and history before control and fallback requests were appended separately. Raw source snapshots are not distributed. Re-scoring validates arithmetic, not a fresh inference run. The source cross-check requires independent editorial review for each new sample.

## Performance and release gates

First 5,000 returned rows in capture order, including repeats, without summaries. Preparation and exact dedup took 0.31 s, leaving 3,036 candidates. CPU ONNX scoring including model load took 15.14 s. This excludes collection, translation, grouping and publication. No paid LLM was called. Full infrastructure and licensing costs were not measured.

Outstanding P0 evidence includes 300 independently labeled events, critical-event strata, 30 days of as-observed snapshots, time-aware A–E runs at equal cost, and adjudication of disputed labels. The proposed 100% critical recall, 98% overall recall, 95% precision and 75-minute end-to-end targets remain unverified.
