"""Expanded Indian generic & brand catalog (spelling/autocomplete/duplicate-ingredient helper only)."""
import difflib
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

CATALOG_PATH = Path(__file__).resolve().parents[3] / "data" / "medicines.json"


@lru_cache(maxsize=1)
def load_catalog() -> list[dict[str, Any]]:
    if not CATALOG_PATH.exists():
        return []
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _lookup_index() -> dict[str, dict[str, Any]]:
    idx: dict[str, dict[str, Any]] = {}
    for entry in load_catalog():
        idx[entry["generic"].lower()] = entry
        for b in entry.get("brands", []):
            idx[b.lower()] = entry
    return idx


def resolve_generic(name: str) -> str | None:
    """Return canonical generic name for an exact or fuzzy-matched generic/brand name."""
    key = (name or "").strip().lower()
    if not key:
        return None
    idx = _lookup_index()
    if key in idx:
        return idx[key]["generic"]
    matches = difflib.get_close_matches(key, list(idx.keys()), n=1, cutoff=0.82)
    if matches:
        return idx[matches[0]]["generic"]
    return None


def search_catalog(query: str = "", limit: int = 20) -> list[dict[str, Any]]:
    q = (query or "").strip().lower()
    items = load_catalog()
    if not q:
        return items[:limit]
    out = []
    for entry in items:
        if q in entry["generic"].lower() or any(q in b.lower() for b in entry.get("brands", [])):
            out.append(entry)
            if len(out) >= limit:
                break
    return out


def find_duplicate_ingredients(medicines: list[dict[str, Any]]) -> list[str]:
    """Return neutral notice strings when >=2 entries map to the same active ingredient."""
    counts: dict[str, list[str]] = {}
    for m in medicines:
        g = m.get("generic_name") or resolve_generic(m.get("name", ""))
        if g:
            counts.setdefault(g, []).append(m.get("name", g))
    warnings = []
    for generic, names in counts.items():
        if len(names) >= 2:
            warnings.append(
                f"Entries {', '.join(names)} may contain the same ingredient ({generic}) — check with your pharmacist."
            )
    return warnings
