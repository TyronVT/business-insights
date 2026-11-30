"""Decide the report type from headers (and status-like values), and map columns to fields.

Deterministic weighted scoring: each header is matched to canonical field synonyms; matched
fields add their weight to the type's score. A type wins only with a clear lead.
"""

import re
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import cache

from app.features.report_types.base import FieldSpec, Vocabulary
from app.features.report_types.registry import PLUGINS, plugin_for
from app.features.reports.models import ReportType
from app.processing.errors import Rejected
from app.processing.extract import RawTable
from app.processing.normalize import label_key, text

MIN_MATCH = 0.5  # header-to-synonym similarity needed to count as a match
MIN_SCORE = 3.0  # roughly one distinctive field (weight >= 2.5) plus a little more
AMBIGUITY_RATIO = 0.8  # runner-up within 80% of the winner means "ambiguous"
EVIDENCE_BONUS = 2.0
EVIDENCE_SHARE = 0.6  # share of a column's values that must be vocabulary words
_SAMPLE = 200
_CURRENCY_TOKENS = {"usd", "eur", "gbp", "php", "jpy", "aud", "cad", "chf", "inr", "sgd"}


@dataclass
class Classification:
    report_type: ReportType
    mapping: dict[str, str]  # canonical field -> header
    scores: dict[str, float]


def normalize_header(header: str) -> str:
    """'Amount ($)' -> 'amount', '% Complete' -> 'percent complete', 'empID' -> 'emp id'."""
    h = re.sub(r"_\d+$", "", header)  # suffix added when de-duplicating headers
    h = re.sub(r"([a-z])([A-Z])", r"\1 \2", h).lower()
    h = h.replace("%", " percent ").replace("&", " and ").replace("#", " number ")
    tokens = re.sub(r"[^0-9a-z]+", " ", h).split()
    return " ".join(t for t in tokens if t not in _CURRENCY_TOKENS)


@cache
def _synonyms(report_type: ReportType) -> list[tuple[FieldSpec, str, frozenset[str]]]:
    return [
        (spec, syn, frozenset(syn.split()))
        for spec in plugin_for(report_type).fields
        for syn in spec.synonyms
    ]


def _similarity(
    header: str, tokens: frozenset[str], synonym: str, syn_tokens: frozenset[str]
) -> float:
    if header == synonym:
        return 1.0
    jaccard = len(tokens & syn_tokens) / len(tokens | syn_tokens) if tokens else 0.0
    fuzzy = SequenceMatcher(None, header, synonym).ratio()  # typos: "ammount", "emplyee"
    return max(jaccard, fuzzy * 0.9 if fuzzy >= 0.85 else 0.0)


def _vocabulary_share(values: list[str], vocabulary: Vocabulary) -> float:
    # Single letters (P/A/L) are too weak to prove a type on their own.
    words = {label for labels in vocabulary.values() for label in labels if len(label) > 1}
    keys = [label_key(v) for v in values]
    return sum(k in words for k in keys) / len(keys) if keys else 0.0


def _match(report_type: ReportType, table: RawTable) -> tuple[dict[str, str], float]:
    """Greedy best-first assignment of headers to fields for one type; returns mapping, score."""
    columns = list(zip(*(cells for _, cells in table.rows), strict=True))
    has_values = [any(c is not None for c in col) for col in columns]
    candidates = []
    for idx, header in enumerate(table.headers):
        norm = normalize_header(header)
        tokens = frozenset(norm.split())
        best: dict[str, float] = {}
        for spec, syn, syn_tokens in _synonyms(report_type):
            score = _similarity(norm, tokens, syn, syn_tokens)
            if score >= MIN_MATCH and score > best.get(spec.name, 0.0):
                best[spec.name] = score
        for field_name, score in best.items():
            # Ties go to the first column that actually has values (duplicate headers).
            candidates.append((score, has_values[idx], -idx, field_name, header))
    candidates.sort(reverse=True)

    plugin = plugin_for(report_type)
    weights = {spec.name: spec.weight for spec in plugin.fields}
    mapping: dict[str, str] = {}
    total = 0.0
    for score, _, _, field_name, header in candidates:
        if field_name not in mapping and header not in mapping.values():
            mapping[field_name] = header
            total += weights[field_name] * score

    field_name, vocabulary = plugin.evidence.field, plugin.evidence.vocabulary
    for idx, header in enumerate(table.headers):
        values = [v for c in columns[idx][:_SAMPLE] if (v := text(c)) is not None]
        if _vocabulary_share(values, vocabulary) >= EVIDENCE_SHARE:
            total += EVIDENCE_BONUS
            # Values prove what the column is even when the header wording is unknown.
            if field_name not in mapping and header not in mapping.values():
                mapping[field_name] = header
            break
    return mapping, round(total, 2)


def map_columns(report_type: ReportType, table: RawTable) -> dict[str, str]:
    return _match(report_type, table)[0]


def classify(table: RawTable) -> Classification:
    results = {t: _match(t, table) for t in PLUGINS}
    scores = {t.value: score for t, (_, score) in results.items()}
    ranked = sorted(results, key=lambda t: results[t][1], reverse=True)
    best, runner_up = ranked[0], ranked[1]
    best_score, runner_score = results[best][1], results[runner_up][1]

    if best_score < MIN_SCORE:
        labels = [p.label for p in PLUGINS.values()]
        raise Rejected(
            f"The columns do not match {', '.join(labels[:-1])} or {labels[-1]}. "
            f"Columns in the file: {', '.join(table.headers)}."
        )
    if runner_score >= best_score * AMBIGUITY_RATIO:
        raise Rejected(
            f"The columns match two report types almost equally: {PLUGINS[best].label} "
            f"(score {best_score:g}) and {PLUGINS[runner_up].label} (score {runner_score:g}). "
            "The system does not guess the type."
        )
    return Classification(report_type=best, mapping=results[best][0], scores=scores)
