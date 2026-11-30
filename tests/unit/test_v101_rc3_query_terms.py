"""Synthetic bounded topic extraction without changing original search facts."""
from datetime import date
import socket

import pytest

from alr_tw.research.query_preparation import (
    CORE_TERMS,
    LEXICON_VERSION,
    MAX_EXPANDED_LENGTH,
    MAX_EXPANSIONS,
    TERMS,
    prepare_query,
)


def test_natural_labor_question_has_independent_literal_law_queries(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('query preparation attempted network')
    monkeypatch.setattr(socket, 'socket', forbidden)
    query = '雇主預告終止勞動契約時，資遣費如何計算？'
    result = prepare_query(query)
    candidates = {item['term']: item for item in result['term_candidates']}
    assert {'資遣費', '預告', '勞動契約'} <= candidates.keys()
    assert all(item['surface'] == item['term'] and item['relation'] == 'surface'
               for item in candidates.values())
    assert [item['query'] for item in result['law_search_queries']] == [
        query, '資遣費', '預告', '終止勞動契約',
    ]
    assert result['search_queries'] == [
        {'query': query, 'relation': 'original', 'weight': 1.0},
    ]
    assert result['lexicon_version'] == LEXICON_VERSION == 'alr-tw.search-terms/v3'
    assert result['candidate_only'] and not result['answer_authorized']


def test_topic_spans_do_not_rewrite_negation_role_or_event_date():
    query = '雇主甲於2020年5月1日不得以預告終止勞動契約，資遣費如何計算？'
    explicit = date(2022, 2, 2)
    result = prepare_query(query, as_of_date=explicit)
    assert result['original_query'] == query
    assert result['search_queries'][0]['query'] == query
    assert result['law_search_queries'][0]['query'] == query
    assert result['time_hints']['explicit_as_of_date'] == explicit.isoformat()
    assert result['time_hints']['date_mentions'][0]['value'] == '2020-05-01'
    assert not result['time_hints']['automatically_applied']
    assert 'EXPLICIT_DATE_REQUIRES_RECONCILIATION' in result['time_hints']['warnings']
    assert all(item['surface'] in query for item in result['term_candidates'])


def test_many_topic_spans_are_bounded_and_deduplicated():
    query = '、'.join(CORE_TERMS * 3)
    result = prepare_query(query)
    law_queries = [item['query'] for item in result['law_search_queries']]
    assert len(law_queries) == len(set(law_queries)) == MAX_EXPANSIONS
    assert len(result['term_candidates']) <= len(CORE_TERMS)
    assert all(len(value) <= MAX_EXPANDED_LENGTH for value in law_queries[1:])
    assert result['search_queries'] == [
        {'query': query, 'relation': 'original', 'weight': 1.0},
    ]


def test_long_original_is_retained_without_topic_search_amplification():
    query = '甲' * (MAX_EXPANDED_LENGTH + 1) + '資遣費、預告與勞動契約'
    result = prepare_query(query)
    assert result['original_query'] == query
    assert [row['query'] for row in result['law_search_queries']] == [query]
    assert [row['query'] for row in result['search_queries']] == [query]


@pytest.mark.parametrize('citation', [
    '示範勞動法第7條', '示範法院130年度測字第42號',
])
def test_exact_citations_disable_both_search_expansions(citation):
    query = citation + '：預告終止勞動契約後資遣費如何計算？'
    result = prepare_query(query)
    assert result['exact_citation']
    assert [row['query'] for row in result['law_search_queries']] == [query]
    assert [row['query'] for row in result['search_queries']] == [query]
    assert 'EXACT_CITATION_EXPANSION_SKIPPED' in result['warnings']


@pytest.mark.parametrize('query', ['明天天氣如何？', '這段電影預告有什麼特色？'])
def test_unrelated_question_does_not_gain_labor_topics(query):
    result = prepare_query(query)
    assert not result['term_candidates']
    assert [row['query'] for row in result['law_search_queries']] == [query]
    assert [row['query'] for row in result['search_queries']] == [query]


def test_specific_notice_wage_span_suppresses_redundant_short_span():
    result = prepare_query('預告工資與資遣費如何區分？')
    terms = {row['term'] for row in result['term_candidates']}
    assert terms == {'預告工資', '資遣費'}
    assert not result['requires_clarification']


def test_previous_vocabulary_and_search_order_remain_unchanged():
    query = '房東押金'
    result = prepare_query(query)
    assert len(TERMS) == 14
    assert [row['query'] for row in result['search_queries']] == [
        query, query + ' 出租人', query + ' 押租金', query + ' 押租金返還',
    ]
    assert [row['query'] for row in result['law_search_queries']] == [
        query, '出租人', '押租金', '押租金返還',
    ]
