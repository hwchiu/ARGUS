import json, os, secrets
from fastapi import FastAPI, HTTPException, Header, Depends
from fastapi.responses import FileResponse, PlainTextResponse
from pathlib import Path
from agent import connect
from domain import groups, events, ontology
from acquisition import feeds, plan
from coverage_matrix import coverage_matrix
from knowledge_audit import knowledge, audit
from typing import Literal

app = FastAPI(title="ARGUS")


def connection():
    db = connect()
    try:
        yield db
    finally:
        db.close()


@app.get("/")
def home():
    return FileResponse(Path(__file__).with_name("index.html"))


@app.get("/api/catalog")
def catalog(db=Depends(connection)):
    return dict(
        days=[x[0] for x in db.execute("select day from reports order by day desc")],
        reviews=dict(db.execute("select * from reviews")),
        groups=groups,
        events=events,
        ontology=ontology,
        knowledge=knowledge,
        knowledge_audit=audit(),
        feeds=feeds,
        queries=list(plan()),
    )


@app.put("/api/review/{event}/{choice}")
def review(
    event: str,
    choice: Literal["accept", "reject", "pending"],
    authorization: str = Header(""),
    db=Depends(connection),
):
    token = os.getenv("ARGUS_REVIEW_TOKEN")
    if not token or not secrets.compare_digest(
        authorization.encode(), ("Bearer " + token).encode()
    ):
        raise HTTPException(403)
    if not db.execute("select 1 from events where id=?", (event,)).fetchone():
        raise HTTPException(404)
    with db:
        db.execute("insert or replace into reviews values(?,?)", (event, choice))
    return {"choice": choice}


@app.get("/api/report/{day}")
def report(day: str, markdown: bool = False, db=Depends(connection)):
    data = db.execute("select body from reports where day=?", (day,)).fetchone()
    if not data:
        raise HTTPException(404)
    r = json.loads(data[0])
    matrix = r.setdefault("coverage_matrix", coverage_matrix(r))
    if not markdown:
        return r
    lines = [
        "# ARGUS · " + day,
        r["status"],
        "## Coverage Matrix",
        f"Gate {matrix['gate']} · 重大缺口 {matrix['critical_gaps']} · 未解缺口 {matrix['unresolved']}",
    ]
    for row in matrix["rows"]:
        lines.append("### " + row["domain"])
        for channel in ("broad", "source", "entity", "research"):
            for task in row[channel]:
                lines.append(
                    f"- {channel} · {task['target']} · {task['status']} ({task['count']})"
                )
    lines.append("## 來源缺口")
    lines.extend(
        l["target"] + " — " + ", ".join(l["issues"]) for l in r["ledger"] if l["issues"]
    )
    lines.append("## 事件")
    for e in r["events"]:
        lines.append(
            "### "
            + e["change"]
            + " · "
            + (e.get("translation", {}).get("title") or e["title"]).replace("<", "&lt;")
        )
        for a in e["articles"]:
            lines.append(a["url"])
            if a.get("language") in {"ja", "ko"}:
                t = a.get("translation", {})
                if t.get("title"):
                    lines.append("English · " + t["title"].replace("<", "&lt;"))
                if t.get("summary"):
                    lines.append(t["summary"].replace("<", "&lt;"))
                lines.append(
                    a["language"].upper() + " · " + a["title"].replace("<", "&lt;")
                )
                if a.get("summary"):
                    lines.append(a["summary"].replace("<", "&lt;"))
    return PlainTextResponse("\n\n".join(lines))
