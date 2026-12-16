"""Project the run ledger into the daily coverage report."""

from acquisition import plan_domains


def coverage_matrix(report):
    plans = dict(plan_domains())
    rows = {}
    for task in report["ledger"]:
        channel = task["channel"]
        area = task.get("domain") or plans.get(
            (channel, task["target"], task["lang"]), "跨領域"
        )
        group = rows.setdefault(
            area,
            {"domain": area, "broad": [], "source": [], "entity": [], "research": []},
        )
        if task["issues"]:
            status = (
                "source_error"
                if any(
                    issue.startswith("HTTP ") or issue.endswith(("Error", "Timeout"))
                    for issue in task["issues"]
                )
                else "pending"
            )
        else:
            status = "checked" if task["count"] else "no_results"
        group["research" if channel == "gap" else channel].append(
            {
                "target": task["target"],
                "language": task["lang"],
                "status": status,
                "count": task["count"],
                "issues": task["issues"],
            }
        )

    def totals(channel):
        tasks = [task for row in rows.values() for task in row[channel]]
        return {
            "completed": sum(
                task["status"] in {"checked", "no_results"} for task in tasks
            ),
            "planned": len(tasks),
        }

    gaps = [
        task for task in report["ledger"] if task["issues"] and task["channel"] != "gap"
    ]
    critical = [
        task
        for task in gaps
        if task["channel"] == "source"
        or (
            task.get("domain")
            or plans.get((task["channel"], task["target"], task["lang"]))
        )
        == "Government"
        or "export control" in task["target"]
    ]
    raw = [t for t in report["ledger"] if t["lang"] == "gkg"]
    return dict(
        gkg=dict(
            planned=len(raw),
            downloaded=sum(bool(t.get("scanned")) for t in raw),
            scanned=sum(t.get("scanned", 0) for t in raw),
            matched=sum(t["count"] for t in raw),
            bytes=sum(t.get("bytes", 0) for t in raw),
        ),
        sources=totals("source"),
        entities=totals("entity"),
        unresolved=len(gaps),
        critical_gaps=len(critical),
        gate="passed" if report["status"] == "Complete" and not gaps else "incomplete",
        rows=list(rows.values()),
    )
