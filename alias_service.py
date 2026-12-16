"""Optional HTTP adapter for unresolved company aliases."""

import os

import httpx

from domain import aliases, normalize
from glossary import contains, rules, sense


def resolution(title, client, available=True):
    candidates = {
        alias: name
        for alias, name in aliases.items()
        if alias.casefold() in rules
        and contains(alias, title)
        and sense(alias, title) == "unresolved"
    }
    if not candidates:
        return [], None
    endpoint = os.getenv("ARGUS_ALIAS_SERVICE_URL")
    if not available:
        return [], "local_fallback_budget_or_error"
    if not endpoint:
        return [], "local_fallback_disabled"
    token = os.getenv("ARGUS_ALIAS_SERVICE_TOKEN")
    try:
        response = client.post(
            endpoint,
            json={"title": normalize(title), "aliases": list(candidates)},
            headers={"Authorization": f"Bearer {token}"} if token else {},
        )
        response.raise_for_status()
        matches = response.json()["matches"]
        if not isinstance(matches, list):
            raise ValueError("matches must be a list")
        resolved = set()
        for match in matches:
            alias = match["alias"]
            name = match["canonical_name"]
            if alias not in candidates or candidates[alias] != name:
                raise ValueError("unexpected alias or canonical name")
            resolved.add(name)
        return sorted(resolved), "graph_rag" if resolved else "local_fallback_miss"
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        return [], "local_fallback_error"
