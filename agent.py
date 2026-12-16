import gdelt
from editorial_review import review_articles
import json, sqlite3, os, time, sys, signal
from pathlib import Path
from datetime import datetime, timezone, timedelta
from concurrent.futures import ThreadPoolExecutor
from domain import validate
from acquisition import plan, plan_domains, collect, DAY, feeds
from intelligence import merge, key
from translation import enrich
from coverage_matrix import coverage_matrix

TAIPEI = timezone(timedelta(hours=8))


def connect():
    path = Path(os.getenv("ARGUS_DB", "state/argus.db"))
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=5)
    db.executescript("""
    pragma journal_mode=wal;
    create table if not exists reports(day text primary key,body text);
    create table if not exists marks(id text primary key,ts integer);
    create table if not exists events(id text primary key,body text);
    create table if not exists checkpoints(day text,id text,result text,primary key(day,id));
    create table if not exists runs(day text primary key, cutoff integer);
    create table if not exists raw_retry(url text primary key);
    create table if not exists reviews(id text primary key,choice text);
    """)
    return db


def daily(db, end=None, collector=collect, tasks=None):
    validate()
    end = end or int(time.time())
    day = datetime.fromtimestamp(end, TAIPEI).date().isoformat()
    previous = db.execute("select body from reports where day=?", (day,)).fetchone()
    if previous:
        return json.loads(previous[0])
    with db:
        db.execute("insert or ignore into runs values(?,?)", (day, end))
    end = db.execute("select cutoff from runs where day=?", (day,)).fetchone()[0]
    prior = (
        db.execute("select max(cutoff) from runs join reports using(day)").fetchone()[0]
        or end - DAY
    )
    if prior >= end:
        raise ValueError("nonmonotonic cutoff")
    marks = dict(db.execute("select * from marks"))
    cache = dict(db.execute("select id,result from checkpoints where day=?", (day,)))
    ledger = []
    rows = []
    domains = dict(plan_domains())

    def run(task):
        i = key(task)
        start = marks.get(i, prior)
        if i in cache:
            return json.loads(cache[i])
        if task[2] == gdelt.RAW:
            return gdelt.collect(task[1])
        return collector(task, start, end)

    def execute(todo):
        with ThreadPoolExecutor(4) as pool:
            for task, result in zip(todo, pool.map(run, todo)):
                items, issues, calls, *stats = result
                metadata = stats[0] if stats else {}
                i = key(task)
                if i not in cache:
                    with db:
                        db.execute(
                            "insert into checkpoints values(?,?,?)",
                            (day, i, json.dumps(result)),
                        )
                ledger.append(
                    dict(
                        id=i,
                        channel=task[0],
                        domain=domains.get(task, "跨領域"),
                        target=task[1],
                        lang=task[2],
                        start=marks.get(i, prior),
                        issues=issues,
                        count=len(items),
                        calls=calls,
                        **metadata,
                    )
                )
                rows.extend(items)

    execute(list(plan()) if tasks is None else tasks)
    if tasks is None:
        outstanding = [
            ("source", url, gdelt.RAW)
            for url, in db.execute("select url from raw_retry")
        ]
        execute(list(dict.fromkeys([*gdelt.tasks(prior, end), *outstanding])))
    gaps = [l for l in ledger if l["issues"]]
    reverse = {v: k for k, v in feeds.items()}
    repairs = []
    for l in [gap for gap in gaps if gap["lang"] != gdelt.RAW][:8]:
        q = reverse.get(l["target"], l["target"])
        repair = (
            "gap",
            q + " chip" if l["lang"] != "zh" else q + " 晶片",
            l["lang"] or "en",
        )
        repairs.append(repair)
        domains[repair] = l["domain"]
    execute(list(dict.fromkeys(repairs)))
    history = [json.loads(v) for v, in db.execute("select body from events")]
    review_articles(rows)
    changed = merge(history, rows, prior)
    if not ledger or not all(e["articles"] for e in changed):
        raise ValueError("invalid batch")
    status = (
        "Failed"
        if all(l["issues"] for l in ledger) and not rows
        else "Partial" if gaps else "Complete"
    )
    enrich(db, changed)
    report = dict(
        day=day, start=prior, end=end, status=status, ledger=ledger, events=changed
    )
    report["coverage_matrix"] = coverage_matrix(report)
    with db:
        for l in ledger:
            if l["lang"] == gdelt.RAW:
                if l["issues"] and not l["scanned"]:
                    db.execute(
                        "insert or ignore into raw_retry values(?)", (l["target"],)
                    )
                else:
                    db.execute("delete from raw_retry where url=?", (l["target"],))
                continue
            db.execute(
                "insert or replace into marks values(?,?)",
                (l["id"], l["start"] if l["issues"] else end),
            )
        for e in changed:
            db.execute(
                "insert or replace into events values(?,?)",
                (e["id"], json.dumps(e, ensure_ascii=False)),
            )
        db.execute(
            "insert into reports values(?,?)",
            (day, json.dumps(report, ensure_ascii=False)),
        )
        db.execute("delete from checkpoints where day<=?", (day,))
    return report


if __name__ == "__main__":
    import fcntl

    db = connect()
    lock = open(os.getenv("ARGUS_DB", "state/argus.db") + ".lock", "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    signal.alarm(4500)
    r = daily(db)
    print(r["day"], r["status"], len(r["events"]), flush=True)
    sys.exit({"Failed": 1, "Partial": 2, "Complete": 0}[r["status"]])
