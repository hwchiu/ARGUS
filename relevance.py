"""High-recall GKG candidate routing. Review candidates stay searchable."""

import re
import unicodedata
from domain import groups
from glossary import sense
from impact import signals
from taxonomy import knowledge, subtypes


from filtering import compile_terms, load_rules

config = load_rules()
companies = compile_terms(
    config["company_aliases"]
    + [
        alias
        for category, names in groups.items()
        if category not in config["excluded_company_categories"]
        for name in names
        for alias in name.split("/")
    ]
)
technologies = compile_terms(
    config["technology_terms"]
    + [
        term
        for row in knowledge["records"]
        if row["type"] in config["knowledge_types"]
        for term in [
            row["name"],
            *(alias for terms in row["aliases"].values() for alias in terms),
        ]
    ]
)
ambiguous = compile_terms(config["ambiguous_terms"])
business = compile_terms(
    config["business_terms"]
    + [
        term
        for row in subtypes
        if row["category"] not in config["excluded_event_categories"]
        for term in row["terms"].split("|")
    ]
)
policy = compile_terms(config["policy_terms"])
sector_theme = (
    re.compile("|".join(map(re.escape, config["theme_terms"])), re.I)
    if config["theme_terms"]
    else re.compile(r"(?!)")
)


def hits(rule, text):
    return sorted(set(rule.findall(text)))


def route(title, organizations, themes, locations=""):
    title = unicodedata.normalize("NFKC", title)
    organizations = unicodedata.normalize("NFKC", organizations)
    technical = hits(technologies, title)
    brands = hits(companies, title)
    weak = hits(ambiguous, title)
    mentioned = (
        hits(companies, organizations)
        + hits(technologies, organizations)
        + hits(ambiguous, organizations)
    )
    policy_terms = hits(policy, title)
    labels = sorted(
        {x.split(",")[0] for x in themes.split(";") if sector_theme.search(x)}
    )
    concepts, score, exposure = signals(title, locations)
    if not (
        technical
        or brands
        or weak
        or mentioned
        or policy_terms
        or labels
        or score
        or exposure
    ):
        return None
    context = hits(business, title)
    senses = {
        term: sense(term, title) for term in set(technical + brands + weak + mentioned)
    }
    rejected = [term for term, status in senses.items() if status == "other"]
    technical = [term for term in technical if senses[term] != "other"]
    brands = [term for term in brands if senses[term] in {"unlisted", "industry"}]
    weak = [term for term in weak if senses[term] != "other"]
    if exposure:
        tier, reason = "review", "地點與營運風險相符，待查證廠區影響"
    elif score and not (technical or (brands and context)):
        tier, reason = "review", "跨語言產業概念相符"
    elif (
        rejected
        and not (technical or brands or weak or policy_terms or labels)
        and all(senses[term] == "other" for term in mentioned)
    ):
        tier, reason = "noise", "同名或非產業語境"
    elif (
        technical
        or (brands and context)
        or (policy_terms and (brands or weak or labels))
    ):
        tier, reason = "direct", (
            "標題含技術詞" if technical else "公司與營運事件或政策交叉命中"
        )
    else:
        tier, reason = "review", (
            "標題訊號待確認" if brands or weak or policy_terms else "僅組織或主題命中"
        )
    return dict(
        tier=tier,
        semantic_concepts=concepts,
        semantic_score=score,
        potential_exposure=exposure,
        glossary={
            term: status for term, status in senses.items() if status != "unlisted"
        },
        reason=reason,
        title_terms=technical + brands + weak + policy_terms,
        organization_terms=mentioned,
        theme_terms=labels,
        context=context,
    )
