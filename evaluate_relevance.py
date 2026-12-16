"""Regression evaluation against hand-labeled headlines."""

from collections import Counter
import json
from pathlib import Path

from relevance import route


def evaluate():
    path = Path(__file__).parent / "domains/semiconductor/relevance_gold.json"
    cases = json.loads(path.read_text())
    counts = Counter()
    details = []
    for case in cases:
        result = route(case["title"], case.get("organizations", ""), "")
        actual = result["tier"] if result else "none"
        counts[case["label"], actual] += 1
        details.append(dict(case, actual=actual))
    return {
        "total": len(cases),
        "passed": sum(
            count for (expected, actual), count in counts.items() if expected == actual
        ),
        "cases": details,
    }


if __name__ == "__main__":
    report = evaluate()
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(report["total"] != report["passed"])
