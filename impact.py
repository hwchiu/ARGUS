"""Multilingual concept matching and evidence-backed facility exposure."""

import json
from pathlib import Path

from filtering import compile_terms

config = json.loads(
    (Path(__file__).parent / "domains/semiconductor/impact.json").read_text()
)
concepts = {name: compile_terms(terms) for name, terms in config["concepts"].items()}
hazards = {name: compile_terms(terms) for name, terms in config["hazards"].items()}
facilities = [(compile_terms(row["places"]), row) for row in config["facilities"]]
anchors = {"memory", "accelerator", "fabrication", "packaging"}
profiles = [
    {"memory", "accelerator"},
    {"memory", "shortage"},
    {"fabrication", "production"},
    {"fabrication", "expansion"},
    {"packaging", "production"},
]


def signals(title, locations=""):
    matched = {name for name, pattern in concepts.items() if pattern.findall(title)}
    # Model-free semantic similarity over language-neutral concept dimensions.
    score = max(
        (
            len(matched & profile) / (len(matched) * len(profile)) ** 0.5
            for profile in profiles
            if profile <= matched
        ),
        default=0.0,
    )
    events = {name for name, pattern in hazards.items() if pattern.findall(title)}
    exposure = []
    if events:
        for pattern, row in facilities:
            places = sorted(set(pattern.findall(title + " " + locations)))
            if places:
                exposure.append(
                    dict(
                        facility=row["name"],
                        operator=row["operator"],
                        places=places,
                        hazards=sorted(events),
                        source=row["source"],
                        status="potential_exposure",
                    )
                )
    return (
        sorted(matched & anchors) if not score else sorted(matched),
        round(score, 3),
        exposure,
    )
