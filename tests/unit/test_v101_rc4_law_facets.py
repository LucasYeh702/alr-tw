"""Synthetic counterexamples for bounded, contextual multi-facet law discovery."""
from dataclasses import replace
import asyncio
import io
import json
import zipfile

import pytest

from alr_tw.budget import charge_http_request
from alr_tw.contracts.providers import (
    DataMode, ProviderErrorCode, ProviderResult, ProviderResultStatus as Status,
)
from alr_tw.contracts.research import ResearchDepth
from alr_tw.providers.official.http import HttpResponse
from alr_tw.providers.official.laws import OfficialLawProvider
from alr_tw.providers.law_search import search_law_with_context
from alr_tw.research.query_preparation import MAX_EXPANSIONS, prepare_query
from test_v060_provider_research_integration import _service


QUESTION = '合成情境：雇主裁員後的資遣費及預告如何處理？'


def _catalog(*, reverse=False):
    articles = [
        ('7', '雇主依合成事由預告勞工終止勞動契約。'),
        ('8', '雇主終止勞動契約前，依合成期間預告。'),
        ('9', '雇主終止勞動契約後，依合成年資計算給付。'),
        *[(str(index), '合成基金清償雇主積欠勞工之資遣費、工資及退休金。')
          for index in range(80, 88)],
    ]
    if reverse:
        articles.reverse()
    return {'UpdateDate': '20990101', 'Laws': [{
        'LawName': '合成勞動法',
        'LawURL': 'https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=DEMO0099',
        'LawArticles': [{'ArticleNo': f'第 {number} 條', 'ArticleContent': text}
                        for number, text in articles],
    }]}


def _provider(document):
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, 'w') as handle:
        handle.writestr('ChLaw.json', json.dumps(document))

    class Transport:
        async def get(self, url, **kwargs):
            charge_http_request()
            return HttpResponse(200, archive.getvalue(), {}, url)

    return OfficialLawProvider(Transport(), verify_webpage=False)


def _service_with_catalog(tmp_path, **kwargs):
    service = _service(tmp_path)
    service.executor.providers = replace(service.executor.providers, laws=_provider(_catalog(**kwargs)))
    return service


def _run_law(service, query=QUESTION):
    run = service.create_run(query, mode=DataMode.OFFICIAL_ONLY, depth=ResearchDepth.QUICK)
    service.continue_run(run.run_id, 'understand')
    result = service.continue_run(run.run_id, 'law')
    return run, result['outcome']


@pytest.mark.parametrize('reverse', [False, True])
def test_incidental_first_facet_cannot_hide_later_normative_facets(tmp_path, reverse):
    service = _service_with_catalog(tmp_path, reverse=reverse)
    first = asyncio.run(service.executor.providers.laws.search('資遣費'))
    assert all(int(row['article_no']) >= 80 for row in first.metadata['article_locators'])

    run, outcome = _run_law(service)
    sources = service.store.list_sources(run.run_id)
    numbers = {source.metadata['article_no'] for source in sources}
    assert {'7', '8', '9'} <= numbers
    assert len(sources) == len(numbers) == 8
    assert outcome['metadata']['discovery_candidate_count'] == 8
    assert not outcome['metadata']['discovery_truncated']
    assert outcome['metadata']['discovery_verification_limit'] == 8
    assert outcome['metadata']['discovery_candidate_only']
    assert not outcome['metadata']['discovery_incomplete']
    assert outcome['metadata']['discovery_attempt_count'] == len(prepare_query(QUESTION)['law_search_queries'])
    assert not service.get_state(run.run_id)['research_brief']['answer_authorized']


@pytest.mark.parametrize('surface', ['裁員', '資遣', '解僱'])
def test_ordinary_termination_words_add_related_discovery_without_rewriting(surface):
    question = f'合成公司不得{surface}員工，於2020年5月1日發生爭議。'
    prepared = prepare_query(question)
    related = [row for row in prepared['term_candidates'] if row['term'] == '終止勞動契約']
    assert related == [{'surface': surface, 'term': '終止勞動契約',
                        'relation': 'related', 'weight': 0.3}]
    assert prepared['original_query'] == question
    assert prepared['search_queries'] == [{'query': question, 'relation': 'original', 'weight': 1.0}]
    assert prepared['requires_clarification'] and not prepared['answer_authorized']
    assert len(prepared['law_search_queries']) <= MAX_EXPANSIONS
    assert prepared['law_search_queries'][0]['query'] == question
    assert prepared['time_hints']['date_mentions'][0]['value'] == '2020-05-01'


@pytest.mark.parametrize('question', ['合成電影預告如何剪輯？', '合成資遣費之用語說明。'])
def test_unrelated_or_fee_only_spans_do_not_gain_termination_relation(question):
    assert not any(row['term'] == '終止勞動契約' for row in prepare_query(question)['term_candidates'])


def test_original_ranking_context_never_broadens_keyword_match():
    document = _catalog()
    document['Laws'][0]['LawArticles'] = [
        {'ArticleNo': '第 1 條', 'ArticleContent': '資遣費與勞動契約之合成說明。'},
        {'ArticleNo': '第 2 條', 'ArticleContent': '資遣費與職業災害之合成說明。'},
        {'ArticleNo': '第 3 條', 'ArticleContent': '職業災害之合成規範。'},
    ]
    provider = _provider(document)
    result = asyncio.run(provider.search_with_context(
        '資遣費', ranking_query='合成職業災害情境之資遣費', limit=10,
    ))
    assert result.metadata['article_locators'] == [
        {'law_name': '合成勞動法', 'article_no': '2'},
        {'law_name': '合成勞動法', 'article_no': '1'},
    ]
    assert not result.source_ids and not result.evidence_ids
    assert 'ranking_query' not in result.metadata


def test_subject_title_outranks_long_incidental_topic_lists():
    document = _catalog()
    document['Laws'] = [
        {'LawName': '合成其他管理法',
         'LawURL': 'https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=DEMO0098',
         'LawArticles': [{'ArticleNo': '第 1 條', 'ArticleContent':
                          '合成管理附帶提及資遣費、預告工資、預告期間、勞動契約、退休金、勞工與雇主。'}]},
        {'LawName': '合成勞動契約法',
         'LawURL': 'https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=DEMO0099',
         'LawArticles': [{'ArticleNo': '第 2 條', 'ArticleContent': '資遣費之合成條件。'}]},
    ]
    result = asyncio.run(_provider(document).search_with_context('資遣費', ranking_query=QUESTION))
    assert result.metadata['article_locators'][0] == {'law_name': '合成勞動契約法', 'article_no': '2'}
    assert not result.source_ids and not result.evidence_ids


def test_every_facet_receives_original_context_and_exact_lookup_still_required(tmp_path, monkeypatch):
    service = _service_with_catalog(tmp_path)
    provider = service.executor.providers.laws
    original = provider.search_with_context
    calls = []

    async def contextual(query, *, ranking_query, limit):
        calls.append((query, ranking_query, limit))
        return await original(query, ranking_query=ranking_query, limit=limit)

    async def unavailable(*args, **kwargs):
        return ProviderResult(status=Status.ERROR, provider_id=provider.provider_id,
                              error_code=ProviderErrorCode.OFFICIAL_SOURCE_UNAVAILABLE), None, None

    monkeypatch.setattr(provider, 'search_with_context', contextual)
    monkeypatch.setattr(provider, 'exact_lookup', unavailable)
    run, outcome = _run_law(service)
    assert [row[0] for row in calls] == [row['query'] for row in prepare_query(QUESTION)['law_search_queries']]
    assert all(context == QUESTION and limit == 10 for _, context, limit in calls)
    assert not service.store.list_evidence(run.run_id)
    assert outcome['metadata']['discovered_locator_count'] == 8
    assert not service.get_run(run.run_id).coverage.law_checked


def test_legacy_search_only_provider_remains_supported(tmp_path):
    service = _service_with_catalog(tmp_path)
    delegate = service.executor.providers.laws

    class LegacyProvider:
        provider_id = delegate.provider_id
        load = delegate.load
        resolve_citations = delegate.resolve_citations
        exact_lookup = delegate.exact_lookup

        async def search(self, query, *, limit=10):
            return await delegate.search(query, limit=limit)

    service.executor.providers = replace(service.executor.providers, laws=LegacyProvider())
    run, outcome = _run_law(service)
    assert {'7', '8', '9'} <= {row.metadata['article_no'] for row in service.store.list_sources(run.run_id)}
    assert outcome['metadata']['discovery_attempt_count'] == 4


@pytest.mark.parametrize('terminal', ['error', 'partial', 'foreign', 'found_error', 'not_found_error'])
def test_failed_later_facet_stops_without_promoting_earlier_candidates(tmp_path, monkeypatch, terminal):
    service = _service_with_catalog(tmp_path)
    provider = service.executor.providers.laws
    calls = []

    async def search(query, **kwargs):
        calls.append(query)
        if len(calls) == 1:
            return ProviderResult(status=Status.NOT_FOUND, provider_id=provider.provider_id)
        if len(calls) == 2:
            return ProviderResult(status=Status.FOUND, provider_id=provider.provider_id,
                                  metadata={'article_locators': [{'law_name': '合成勞動法', 'article_no': '80'}]})
        return ProviderResult(
            status={'error': Status.ERROR, 'partial': Status.PARTIAL,
                    'not_found_error': Status.NOT_FOUND}.get(terminal, Status.FOUND),
            provider_id='foreign-provider' if terminal == 'foreign' else provider.provider_id,
            error_code=ProviderErrorCode.OFFICIAL_SOURCE_UNAVAILABLE
            if terminal in {'error', 'found_error', 'not_found_error'} else None,
            metadata={'article_locators': [{'law_name': '合成勞動法', 'article_no': '7'}]},
        )

    async def forbidden(*args, **kwargs):
        raise AssertionError('failed discovery batch reached exact verification')

    monkeypatch.setattr(provider, 'search_with_context', search)
    monkeypatch.setattr(provider, 'exact_lookup', forbidden)
    run, outcome = _run_law(service)
    assert len(calls) == 3
    assert outcome['metadata']['discovery_incomplete']
    assert 'LAW_DISCOVERY_INCOMPLETE' in outcome['warnings']
    assert not service.store.list_sources(run.run_id)


def test_exact_citation_still_bypasses_all_discovery(tmp_path, monkeypatch):
    service = _service_with_catalog(tmp_path)

    async def forbidden(*args, **kwargs):
        raise AssertionError('exact citation reached keyword discovery')

    monkeypatch.setattr(service.executor.providers.laws, 'search_with_context', forbidden)
    run, outcome = _run_law(service, '合成勞動法第9條關於裁員之規範')
    assert outcome['metadata']['discovery_attempt_count'] == 0
    assert [source.metadata['article_no'] for source in service.store.list_sources(run.run_id)] == ['9']


def test_budget_exhaustion_in_later_facet_does_not_start_exact_lookup(tmp_path, monkeypatch):
    service = _service_with_catalog(tmp_path)
    service.budget_defaults = service.budget_defaults.model_copy(update={'max_http_requests': 3})
    provider = service.executor.providers.laws
    calls = []

    async def search(query, **kwargs):
        charge_http_request()
        calls.append(query)
        return ProviderResult(status=Status.FOUND, provider_id=provider.provider_id,
                              metadata={'article_locators': [{'law_name': '合成勞動法', 'article_no': '80'}]})

    async def forbidden(*args, **kwargs):
        raise AssertionError('exhausted batch reached exact lookup')

    monkeypatch.setattr(provider, 'search_with_context', search)
    monkeypatch.setattr(provider, 'exact_lookup', forbidden)
    run, outcome = _run_law(service)
    assert len(calls) == 2  # The catalog load consumed the other shared request.
    assert 'HTTP_BUDGET_EXHAUSTED' in outcome['warnings']
    assert not service.store.list_evidence(run.run_id)
    assert service.get_run(run.run_id).budget.used_http_requests == 3


@pytest.mark.parametrize('override', ['subclass', 'instance'])
def test_existing_search_override_cannot_be_bypassed_by_inherited_context(tmp_path, override):
    delegate = _provider(_catalog())
    calls = []

    async def reject(query, *, limit=10):
        calls.append(query)
        return ProviderResult(status=Status.ERROR, provider_id=delegate.provider_id,
                              error_code=ProviderErrorCode.OFFICIAL_SOURCE_UNAVAILABLE)

    class ExistingProvider(OfficialLawProvider):
        async def search(self, query, *, limit=10):
            return await reject(query, limit=limit)

    if override == 'subclass':
        provider = ExistingProvider(delegate.transport, verify_webpage=False)
    else:
        provider = delegate
        provider.search = reject
    service = _service(tmp_path)
    service.executor.providers = replace(service.executor.providers, laws=provider)
    run, outcome = _run_law(service)
    assert calls == [QUESTION]
    assert outcome['metadata']['discovery_incomplete']
    assert not service.store.list_sources(run.run_id)


def test_legacy_override_can_call_super_search_without_recursive_dispatch():
    delegate = _provider(_catalog())
    calls = []

    class ExtendingProvider(OfficialLawProvider):
        async def search(self, query, *, limit=10):
            calls.append(query)
            return await super().search(query, limit=limit)

    result = asyncio.run(search_law_with_context(
        ExtendingProvider(delegate.transport, verify_webpage=False),
        '資遣費', ranking_query=QUESTION, limit=3,
    ))
    assert calls == ['資遣費']
    assert result.status is Status.FOUND


@pytest.mark.parametrize('override', ['subclass', 'instance'])
def test_more_specific_context_method_is_an_explicit_opt_in(override):
    delegate = _provider(_catalog())
    calls = []

    class ExistingProvider(OfficialLawProvider):
        async def search(self, query, *, limit=10):
            raise AssertionError('explicit contextual opt-in was ignored')

    class ContextProvider(ExistingProvider):
        async def search_with_context(self, query, *, ranking_query, limit=10):
            calls.append((query, ranking_query, limit))
            return await super().search_with_context(query, ranking_query=ranking_query, limit=limit)

    if override == 'subclass':
        provider = ContextProvider(delegate.transport, verify_webpage=False)
    else:
        provider = ExistingProvider(delegate.transport, verify_webpage=False)

        async def context(query, *, ranking_query, limit=10):
            calls.append((query, ranking_query, limit))
            return await delegate.search_with_context(query, ranking_query=ranking_query, limit=limit)

        provider.search_with_context = context
    result = asyncio.run(search_law_with_context(provider, '資遣費', ranking_query=QUESTION, limit=3))
    assert calls == [('資遣費', QUESTION, 3)]
    assert result.status is Status.FOUND
