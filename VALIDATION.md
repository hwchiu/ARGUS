# Engineering validation · 2026-12-16

Local experimental run. No private datasets, provider keys or saved feeds included. Network responses change. Counts describe one sample only.

| Phase | Evidence | Remaining work |
|---|---|---|
| P0 | Google News semiconductor RSS snapshot, Nov 16–Dec 15, 100 articles across 25 UTC dates. GDELT probe HTTP 503. | Independent 300-event gold set, time-aware replay, equal-budget A–E and research agent comparisons |
| P1 | 108 company seeds, 6 public bodies or infrastructure entities, 12 groups, 14 event classes, 110 triggers, 20 relation definitions | Curate aliases, technology, product, policy and relationship data. Trigger terms are not subtypes |
| P2 | 74 queries, 2057 overlapping results, 5 incomplete. Five fallback queries. 79 total queries, 2328 results, 6 incomplete | More official sources, retention-aware paging, coverage recovery, licensed source validation |
| P3 | 1960 evidence records, 1792 candidate clusters. Numeric discrepancy and correction tests | Multilingual clustering, claim verification, graph impact and materiality evaluation |
| P4 | Frozen live main-channel responses passed to daily() with live fallback, 743 NEW, 1049 older first-load records, Partial. Unit tests exercise replay and checkpoint recovery | Full unattended schedule, provider-backed gap research and editorial summaries |
| P5 | Browser checks at 390 and 1440 CSS pixels, 11 tabs with inline evidence. | Configuration editing, role controls, formal timed UAT |
| P6 | SQLite backup, restore, integrity and report equality passed locally | Container test, performance targets, security review, seven and fourteen day unattended runs and enterprise adapters |

The sample was collected on demand outside the proposed schedule. The 72-hour overlap increases raw counts. No recall or precision claim can be made from the counts. Checkpoints use SQLite on one host. The Python workflow and plain JS reader deliberately minimize dependencies during evaluation. PostgreSQL, React, Airflow and Neo4j integration are outstanding.

## Evaluator

Run python replay.py snapshot.xml 2026-11-16 to inspect publication-date occupancy only. Run python benchmark.py labels.json with independently matched event IDs in this shape.

```json
{"gold":["a","b"],"groups":{"broad":["a"],"source":[],"entity":[],"gap":["b"],"reconcile":[]}}
```

This example only checks arithmetic. Record false positives and missed IDs. Freeze the last seven days before tuning. Preserve observed-at times for each result. Do not substitute retrospective search for historical availability.
