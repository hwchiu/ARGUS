"""High-recall GKG candidate routing. Review candidates stay searchable."""

import re
import unicodedata
from domain import groups
from glossary import sense
from taxonomy import knowledge, subtypes


def compile_terms(terms):
    # Unicode alphabetic boundaries prevent "dram" matching Romanian "dramă".
    # Allow Latin brands adjacent to CJK text.
    boundary = r"[a-z0-9\u00c0-\u024f]"
    return re.compile(
        "|".join(
            (
                f"(?<!{boundary}){re.escape(term)}(?!{boundary})"
                if term.isascii()
                else re.escape(term)
            )
            for term in sorted(set(terms), key=lambda s: (-len(s), s))
            if term
        ),
        re.I,
    )


def hits(rule, text):
    return sorted(set(rule.findall(text)))


companies = compile_terms(
    ["英伟达", "英特尔"]
    + [
        alias
        for category, names in groups.items()
        if category not in {"Cloud", "EndMarkets", "Government", "Infrastructure"}
        for name in names
        for alias in name.split("/")
    ]
)
technologies = compile_terms(
    [
        "semiconductor",
        "semiconductors",
        "chipmaker",
        "chipmakers",
        "chipmaking",
        "microchip",
        "microchips",
        "DRAM",
        "NAND",
        "HBM",
        "EUV",
        "GPU",
        "GPUs",
        "AI chip",
        "AI chips",
        "chip fab",
        "silicon wafer",
        "memory prices",
        "半導體",
        "半导体",
        "半導体",
        "晶片",
        "芯片",
        "晶圓",
        "晶圆",
        "반도체",
        "메모리칩",
        "chip bán dẫn",
        "chip nhớ",
        "chip facilities",
        "晶圓代工",
        *[
            term
            for row in knowledge["records"]
            if row["type"] in {"technology", "product", "policy"}
            for term in [
                row["name"],
                *(t for terms in row["aliases"].values() for t in terms),
            ]
        ],
    ]
)
ambiguous = compile_terms(["chips", "chip", "foundry", "wafer", "wafers", "Intel"])
business = compile_terms(
    [
        t
        for row in subtypes
        if row["category"] not in {"地緣政治", "法律"}
        for t in row["terms"].split("|")
    ]
    + [
        "data center",
        "資料中心",
        "fab",
        "facilities",
        "shipments",
        "出貨",
        "工廠",
        "伺服器",
        "账期",
        "2nm",
        "奈米",
        "製程",
        "供应链",
        "供應鏈",
        "fab expansion",
        "wafer capacity",
    ]
)
policy = compile_terms(
    [
        "export controls",
        "export control",
        "輸出規制",
        "出口管制",
        "수출 규제",
        "CHIPS Act",
    ]
)
sector_theme = re.compile(r"SEMICONDUCTOR|MICROCHIP", re.I)


def route(title, organizations, themes):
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
    if not (technical or brands or weak or mentioned or policy_terms or labels):
        return None
    context = hits(business, title)
    senses = {
        term: sense(term, title) for term in set(technical + brands + weak + mentioned)
    }
    rejected = [term for term, status in senses.items() if status == "other"]
    technical = [term for term in technical if senses[term] != "other"]
    brands = [term for term in brands if senses[term] in {"unlisted", "industry"}]
    weak = [term for term in weak if senses[term] != "other"]
    if (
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
        glossary={
            term: status for term, status in senses.items() if status != "unlisted"
        },
        reason=reason,
        title_terms=technical + brands + weak + policy_terms,
        organization_terms=mentioned,
        theme_terms=labels,
        context=context,
    )
