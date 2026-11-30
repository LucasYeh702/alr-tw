"""Synthetic lexical hints cannot establish source relevance or claim support."""
import json
import socket

import pytest

from alr_tw.research.relevance import (
    MAX_MATCHED_TERMS,
    MAX_NGRAM_TERMS,
    MAX_QUERY_LENGTH,
    MAX_SCORE,
    MAX_TEXT_LENGTH,
    _ngrams,
    score_relevance,
)


@pytest.mark.parametrize("labor_title", ["給付資遣費", "確認勞動契約關係存在", "給付預告工資"])
def test_labor_hints_rank_above_shared_generic_procedural_words(labor_title):
    query = "雇主終止試用期間的工作，是否應該給付資遣費及預告工資？"
    labor = score_relevance(query, labor_title)
    unrelated = [
        score_relevance(query, text)
        for text in ("聲請終止收養關係", "請求給付買賣價金", "行政執行事務")
    ]
    assert labor["score"] > max(item["score"] for item in unrelated)
    assert labor["status"] == "lexical_match"
    assert all(item["status"] == "unconfirmed" for item in unrelated)
    assert labor["candidate_only"] is True
    assert labor["claim_support_authorized"] is False


@pytest.mark.parametrize("text", ["聲請終止收養關係", "請求給付買賣價金", "有關判決法律規定"])
def test_generic_words_cannot_establish_overlap(text):
    result = score_relevance("請問是否可以請求終止，相關法律如何規定？", text)
    assert result["status"] == "unconfirmed"
    assert result["score"] == 0
    assert result["matched_terms"] == []
    assert not result["claim_support_authorized"]


def test_unknown_topic_uses_lexical_overlap_without_echoing_sensitive_fragments():
    query = "示例甲借款到期未返還本息該如何處理"
    related = score_relevance(query, "示例甲請求返還借款本息")
    unrelated = score_relevance(query, "買賣價金")
    assert related["score"] > unrelated["score"]
    assert related["status"] == "lexical_match"
    assert related["matched_terms"] == []
    serialized = json.dumps(related, ensure_ascii=False)
    assert "示例甲" not in serialized and "借款" not in serialized
    assert "text" not in related and "query" not in related


def test_unconfirmed_is_not_an_irrelevance_or_answer_authorization_verdict():
    result = score_relevance("示例問題甲", "完全不同主題乙")
    assert result["status"] == "unconfirmed"
    assert result["candidate_only"]
    assert not result["claim_support_authorized"]
    assert "irrelevant" not in json.dumps(result)


def test_deterministic_pure_bounded_result_and_truncation(monkeypatch):
    def forbid_network(*args, **kwargs):
        raise AssertionError("lexical ranking attempted network access")
    monkeypatch.setattr(socket, "socket", forbid_network)
    query = "資遣費" + "甲" * MAX_QUERY_LENGTH
    text = "資遣費勞動契約預告工資" + "乙" * MAX_TEXT_LENGTH
    result = score_relevance(query, text)
    assert result == score_relevance(query, text)
    assert result["warnings"] == ["RELEVANCE_INPUT_TRUNCATED"]
    assert 0 < result["score"] <= MAX_SCORE
    assert len(result["matched_terms"]) <= MAX_MATCHED_TERMS
    assert len(_ngrams("".join(chr(0x4E00 + i) for i in range(512)))) <= MAX_NGRAM_TERMS


@pytest.mark.parametrize("query,text", [(None, "甲"), ("甲", 1), ("", "甲"), ("甲", " "),
                                       ("甲\x00乙", "甲乙"), ("甲\ud800乙", "甲乙")])
def test_invalid_inputs_are_content_free_and_do_not_authorize(query, text):
    result = score_relevance(query, text)
    assert result["score"] == 0
    assert result["status"] == "unconfirmed"
    assert result["warnings"] == ["RELEVANCE_INPUT_INVALID"]
    assert not result["claim_support_authorized"]
    assert "query" not in result and "text" not in result
