"""Bounded lexical ranking hints; neither legal relevance nor claim support is verified."""
from __future__ import annotations

import re
from typing import Any
import unicodedata

from alr_tw.research.query_preparation import prepare_query

RELEVANCE_VERSION = "alr-tw.lexical-relevance/v1"
MAX_QUERY_LENGTH = 2_048
MAX_TEXT_LENGTH = 8_192
MAX_MATCHED_TERMS = 16
MAX_NGRAM_TERMS = 256
MAX_SCORE = 100_000

# These frequent procedural/question words provide no useful topic distinction.
# Split at them rather than joining their neighbors into invented n-grams.
_GENERIC = (
    "請求", "聲請", "終止", "給付", "關係", "事務", "契約", "判決", "裁定", "法院",
    "法律", "法規", "相關", "問題", "請問", "是否", "如何", "怎麼", "可以", "應該",
    "需要", "情況", "規定", "處理", "目前", "現在", "因為", "依據", "有關",
)
_GENERIC_SPLIT = re.compile("|".join(sorted(_GENERIC, key=len, reverse=True)))
_SEGMENTS = re.compile(r"[\u3400-\u9fff]+|[a-z][a-z0-9_]{2,31}")

# Reviewed retrieval vocabulary only. A query's labor cue permits a small,
# lower-weight topic expansion; this is not a legal equivalence assertion.
_LABOR_CUES = ("資遣", "解僱", "勞工", "雇主", "勞動", "預告工資", "退休金", "加班")
_LABOR_TERMS = (
    "資遣費", "勞動契約", "預告工資", "預告期間", "勞動基準法", "勞工退休金條例",
    "解僱", "資遣", "勞工", "雇主", "工資",
)


def _normalize(value: str, limit: int) -> str:
    # Bound before normalization as a compatibility expansion can increase size.
    return unicodedata.normalize("NFKC", value[:limit]).lower()[:limit]


def _ngrams(value: str) -> set[str]:
    grams: set[str] = set()
    for fragment in _GENERIC_SPLIT.split(value):
        for match in _SEGMENTS.finditer(fragment):
            segment = match.group(0)
            for size in (4, 3, 2):
                for offset in range(max(0, len(segment) - size + 1)):
                    grams.add(segment[offset:offset + size])
                    if len(grams) == MAX_NGRAM_TERMS:
                        return grams
    return grams


def score_relevance(query: str, text: str) -> dict[str, Any]:
    """Return a transparent ranking hint without retaining raw query or source text.

    A zero score means that this limited heuristic found no informative overlap,
    not that a source is irrelevant. Scores are ordinal hints, not probabilities.
    Only reviewed vocabulary is returned in ``matched_terms``; unknown n-grams
    affect the numeric score without copying possibly sensitive text to metadata.
    The caller must still verify source identity and every claim's support.
    """
    result: dict[str, Any] = {
        "schema_version": RELEVANCE_VERSION,
        "status": "unconfirmed",
        "matched_terms": [],
        "score": 0,
        "candidate_only": True,
        "claim_support_authorized": False,
        "warnings": [],
    }
    if type(query) is not str or type(text) is not str or not query.strip() or not text.strip():
        result["warnings"] = ["RELEVANCE_INPUT_INVALID"]
        return result
    if len(query) > MAX_QUERY_LENGTH or len(text) > MAX_TEXT_LENGTH:
        result["warnings"].append("RELEVANCE_INPUT_TRUNCATED")
    normalized_query = _normalize(query, MAX_QUERY_LENGTH)
    normalized_text = _normalize(text, MAX_TEXT_LENGTH)
    try:
        preparation = prepare_query(normalized_query)
    except ValueError:
        result["warnings"].append("RELEVANCE_INPUT_INVALID")
        return result

    direct_terms: set[str] = set()
    for item in preparation["term_candidates"][:MAX_MATCHED_TERMS]:
        for key in ("surface", "term"):
            term = item.get(key)
            if isinstance(term, str) and 2 <= len(term) <= 32 and term not in _GENERIC:
                direct_terms.add(_normalize(term, 32))
    direct_matches = {term for term in direct_terms if term in normalized_text}
    topic_matches = (
        {term for term in _LABOR_TERMS if term in normalized_text}
        if any(cue in normalized_query for cue in _LABOR_CUES) else set()
    ) - direct_matches
    overlap = _ngrams(normalized_query) & _ngrams(normalized_text)
    score = (
        sum(len(term) ** 2 * 10 for term in direct_matches)
        + sum(len(term) ** 2 * 2 for term in topic_matches)
        + sum(len(term) ** 2 for term in overlap)
    )
    result["matched_terms"] = sorted(
        direct_matches | topic_matches, key=lambda term: (-len(term), term)
    )[:MAX_MATCHED_TERMS]
    result["score"] = min(score, MAX_SCORE)
    if score:
        result["status"] = "lexical_match"
    return result


def judgment_relevance(
    query: str, *, title: str = "", case_reason: str = "", excerpt: str = "",
) -> dict[str, Any]:
    """Prefer subject clues to incidental body mentions; never confirm relevance.

    Only reviewed vocabulary can establish a subject clue. Arbitrary n-gram
    overlap remains a secondary ordering hint. No raw text is returned.
    The same bounded assessment can classify a law's title versus its body.
    """
    subject = " ".join(value[:512] for value in (title, case_reason) if isinstance(value, str))
    body = excerpt[:MAX_TEXT_LENGTH] if isinstance(excerpt, str) else ""
    result = score_relevance(query, subject + " " + body)
    subject_hint = score_relevance(query, subject)
    subject_match = bool(subject_hint["matched_terms"])
    text_match = bool(result["matched_terms"])
    result["priority"] = 2 if subject_match else int(text_match)
    result["basis"] = (
        "subject_match" if subject_match else "text_only" if text_match else "unconfirmed"
    )
    return result
