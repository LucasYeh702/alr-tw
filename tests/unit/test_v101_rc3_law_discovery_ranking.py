"""Synthetic law discovery ranks matching text without creating evidence."""
import asyncio
import io
import json
import zipfile

import pytest

from alr_tw.budget import ACTIVE_BUDGET, BudgetExceeded, BudgetScope
from alr_tw.contracts.budget import ResearchBudget
from alr_tw.contracts.providers import ProviderResultStatus as Status
from alr_tw.providers.official.http import HttpResponse
from alr_tw.providers.official.laws import OfficialLawProvider
from alr_tw.research.relevance import score_relevance


def _law(name, *contents):
    return {
        'LawName': name,
        'LawURL': 'https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=DEMO0099',
        'LawModifiedDate': '20990101',
        'LawArticles': [
            {'ArticleNo': f'第 {index} 條', 'ArticleContent': content}
            for index, content in enumerate(contents, 1)
        ],
    }


def _provider(laws):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w') as archive:
        archive.writestr('ChLaw.json', json.dumps({'Laws': laws, 'UpdateDate': '20990101'}))
    payload = buffer.getvalue()

    class Transport:
        async def get(self, url, **kwargs):
            return HttpResponse(200, payload, {}, url)

    return OfficialLawProvider(Transport(), verify_webpage=False)


def test_later_labor_match_precedes_first_five_incidental_severance_mentions():
    laws = [_law(f'合成退職制度{index}條例', '合成退職給付含資遣費。') for index in range(8)]
    laws.append(_law('合成勞動法', '雇主終止勞動契約時，應向勞工給付資遣費。'))
    laws.append(_law('合成退休法', '勞工另依合成退休制度請求資遣費。'))
    result = asyncio.run(_provider(laws).search('資遣費'))
    assert result.status is Status.FOUND
    assert result.metadata['matches'][0]['law_name'] == '合成勞動法'
    assert result.metadata['article_locators'][:2] == [
        {'law_name': '合成勞動法', 'article_no': '1'},
        {'law_name': '合成退休法', 'article_no': '1'},
    ]
    assert len(result.metadata['article_locators']) == 5
    assert not result.source_ids and not result.evidence_ids
    assert result.metadata['article_locators_candidate_only']
    assert result.metadata['lexical_ranking_candidate_only']


@pytest.mark.parametrize('limit,expected', [(1, 1), (3, 3), (100, 50)])
def test_law_and_article_limits_remain_bounded_with_stable_equal_scores(limit, expected):
    laws = [
        _law(f'合成制度{index}法', *['合成制度給付資遣費。'] * 8)
        for index in range(60)
    ]
    result = asyncio.run(_provider(laws).search('資遣費', limit=limit))
    assert [row['law_name'] for row in result.metadata['matches']] == [
        f'合成制度{index}法' for index in range(expected)
    ]
    assert result.metadata['article_locators'] == [
        {'law_name': '合成制度0法', 'article_no': str(index)} for index in range(1, 6)
    ]


def test_later_matching_article_is_ranked_by_its_own_text():
    provider = _provider([_law(
        '合成給付制度法',
        *['合成退職給付含資遣費。'] * 6,
        '雇主依勞動契約向勞工給付資遣費。',
        '無關的合成說明。',
    )])
    result = asyncio.run(provider.search('資遣費'))
    locators = result.metadata['article_locators']
    assert locators[0] == {'law_name': '合成給付制度法', 'article_no': '7'}
    assert locators[1:] == [
        {'law_name': '合成給付制度法', 'article_no': str(index)} for index in range(1, 5)
    ]
    assert all(row['article_no'] != '8' for row in locators)


def test_name_only_match_never_invents_an_article_locator():
    result = asyncio.run(_provider([
        _law('資遣費合成制度法', '本條僅為合成說明。'),
    ]).search('資遣費'))
    assert result.status is Status.FOUND
    assert len(result.metadata['matches']) == 1
    assert result.metadata['article_locators'] == []
    assert not result.source_ids and not result.evidence_ids


def test_nonmatching_and_invalid_article_number_cannot_become_locator():
    law = _law('合成制度法', '本條僅為合成說明。', '資遣費之合成條文。')
    law['LawArticles'][1]['ArticleNo'] = '合成附錄'
    result = asyncio.run(_provider([law]).search('資遣費'))
    assert result.status is Status.FOUND
    assert result.metadata['article_locators'] == []


def test_unknown_search_keeps_not_found_and_empty_discovery():
    result = asyncio.run(_provider([_law('合成制度法', '合成說明。')]).search('不存在詞'))
    assert result.status is Status.NOT_FOUND
    assert result.metadata['matches'] == result.metadata['article_locators'] == []


@pytest.mark.parametrize('law_count,article_count,deadline,expected_scores', [
    (250, 1, 2.5, 3), (1, 250, 2.5, 3), (1, 1, 0.5, 1),
])
def test_sync_scan_stops_at_budget_deadline_and_persists_exhaustion(
    monkeypatch, law_count, article_count, deadline, expected_scores,
):
    provider = _provider([
        _law(f'合成制度{index}法', *['雇主向勞工給付資遣費。'] * article_count)
        for index in range(law_count)
    ])
    # Prime the snapshot before installing the scope to isolate synchronous scan
    # cancellation from transport and archive parsing.
    asyncio.run(provider.load())
    clock = [0.0]
    scored = []
    persisted = []

    def advancing_score(query, text):
        scored.append(text)
        clock[0] += 1.0
        return score_relevance(query, text)

    monkeypatch.setattr('alr_tw.budget.monotonic', lambda: clock[0])
    monkeypatch.setattr('alr_tw.research.relevance.score_relevance', advancing_score)
    scope = BudgetScope(ResearchBudget(max_seconds=deadline), deadline, persisted.append)
    context_handle = ACTIVE_BUDGET.set(scope)
    result = None
    try:
        with pytest.raises(BudgetExceeded, match='^TIMEOUT_BUDGET_EXHAUSTED$'):
            result = asyncio.run(provider.search('資遣費'))
    finally:
        ACTIVE_BUDGET.reset(context_handle)

    assert result is None  # Partially ranked candidates must not escape.
    assert len(scored) == expected_scores
    if law_count * article_count > 1:
        assert len(scored) < law_count * article_count
    assert scope.budget.exhausted_reason == 'TIMEOUT_BUDGET_EXHAUSTED'
    assert len(persisted) == 1 and persisted[0] == scope.budget
    assert persisted[0].used_http_requests == 0
