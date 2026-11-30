"""Synthetic core end-to-end acceptance; no real legal corpus or network."""
import asyncio
from datetime import UTC, datetime, timedelta
import io
import json
import zipfile

import pytest


from alr_tw.budget import charge_http_request
from alr_tw.contracts.providers import (
    CandidateIdentity, DataMode, ProviderCandidate, ProviderErrorCode, ProviderResult,
    ProviderResultStatus as Status,
)
from alr_tw.contracts.research import ResearchDepth, ResearchObligationKind as Kind
from alr_tw.contracts.sources import EvidenceSpan, MaterialType, SourceRecord, SourceTier, TrustStatus
from alr_tw.providers.official.http import HttpResponse
from alr_tw.research.query_preparation import prepare_query
from test_v060_provider_research_integration import _service

QUERY = '雇主預告終止勞動契約時，資遣費如何計算？'


class SyntheticCatalog:
    async def get(self, url, **kwargs):
        charge_http_request()
        document = {'UpdateDate': '2099/1/1', 'Laws': [
            {'LawName': '合成勞動法',
             'LawURL': 'https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=DEMO0099',
             'LawModifiedDate': '20990101', 'LawEffectiveDate': '20990101',
             'LawArticles': [{'ArticleType': 'A', 'ArticleNo': '第 17 條',
                              'ArticleContent': '雇主依合成制度支付資遣費，依年資計算。'},
                             {'ArticleType': 'A', 'ArticleNo': '第 16 條',
                              'ArticleContent': '雇主終止勞動契約時，應依合成期間預告。'}]},
            {'LawName': '合成退休條例',
             'LawURL': 'https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=DEMO0098',
             'LawModifiedDate': '20990101', 'LawEffectiveDate': '20990101',
             'LawArticles': [{'ArticleType': 'A', 'ArticleNo': '第 12 條',
                              'ArticleContent': '適用合成制度者之資遣費另依本條計算。'}]},
        ]}
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            archive.writestr('ChLaw.json', json.dumps(document))
        return HttpResponse(200, buffer.getvalue(), {}, url)


def labor_service(tmp_path):
    service = _service(tmp_path)
    service.executor.providers.laws.transport = SyntheticCatalog()
    return service


def test_natural_question_discovers_real_catalog_articles_then_exactly_verifies(tmp_path):
    service = labor_service(tmp_path)
    law = service.executor.providers.laws
    search = asyncio.run(law.search('資遣費'))
    assert search.metadata['article_locators_candidate_only']
    assert not search.evidence_ids and not search.source_ids
    assert {(r['law_name'], r['article_no']) for r in search.metadata['article_locators']} == {
        ('合成勞動法', '17'), ('合成退休條例', '12')}
    run = service.create_run(QUERY, mode=DataMode.OFFICIAL_ONLY, depth=ResearchDepth.QUICK)
    service.continue_run(run.run_id, 'understand')
    result = service.continue_run(run.run_id, 'law')
    assert result['outcome']['added_eligible_evidence_count'] == 3
    assert result['outcome']['metadata']['discovered_locator_count'] == 3
    assert service.get_run(run.run_id).coverage.law_checked
    sources = service.store.list_sources(run.run_id)
    assert len(sources) == 3
    assert {(s.title, s.metadata['article_no']) for s in sources} == {
        ('合成勞動法', '17'), ('合成勞動法', '16'), ('合成退休條例', '12')}
    assert {s.title for s in sources} == {'合成勞動法', '合成退休條例'}
    assert all(s.trust_status is TrustStatus.EVIDENCE_ELIGIBLE for s in sources)
    assert service.get_run(run.run_id).query == QUERY
    assert len(prepare_query(QUERY)['law_search_queries']) <= 6


def test_search_hit_alone_does_not_create_evidence(tmp_path, monkeypatch):
    service = labor_service(tmp_path)
    provider = service.executor.providers.laws

    async def unavailable(*args, **kwargs):
        return ProviderResult(status=Status.ERROR, provider_id=provider.provider_id,
                              error_code=ProviderErrorCode.OFFICIAL_SOURCE_UNAVAILABLE), None, None

    monkeypatch.setattr(provider, 'exact_lookup', unavailable)
    run = service.create_run(QUERY, mode=DataMode.OFFICIAL_ONLY, depth=ResearchDepth.QUICK)
    service.continue_run(run.run_id, 'understand')
    service.continue_run(run.run_id, 'law')
    assert not service.store.list_evidence(run.run_id)
    assert not service.get_run(run.run_id).coverage.law_checked


@pytest.mark.parametrize('direct', [False, True])
def test_relevance_ranking_spends_one_verification_on_topic_match_and_discloses_limits(tmp_path, monkeypatch, direct):
    service = labor_service(tmp_path)
    query = QUERY + (' DEMO,130,測,1,20990101,1' if direct else '請查相關裁判。')
    run = service.create_run(query, mode=DataMode.OFFICIAL_ONLY, depth=ResearchDepth.QUICK,
                             max_judgment_verifications=1)
    now = datetime.now(UTC)
    candidates = [
        ProviderCandidate(candidate_id='off-topic', provider_id=service.executor.providers.judgments.provider_id,
                          title='聲請終止收養關係', official_identifier='DEMO,130,測,1,20990101,1',
                          candidate_rank=1),
        ProviderCandidate(candidate_id='on-topic', provider_id='external-candidate',
                          title='資遣費與勞動契約終止', official_identifier='DEMO,130,測,2,20990101,1',
                          candidate_rank=99, identity=CandidateIdentity(canonical_jid='DEMO,130,測,2,20990101,1')),
    ]
    for candidate in candidates:
        service.store.save_candidate(run.run_id, candidate, expires_at=run.expires_at)
    calls = []

    async def verified(identifier, **kwargs):
        calls.append(identifier)
        text = '合成法院就資遣費與勞動契約之查核理由。'
        digest = EvidenceSpan.hash_text(text)
        provider_id = service.executor.providers.judgments.provider_id
        source = SourceRecord(
            source_id='synthetic-judgment-source', source_key='judgment:synthetic',
            source_version_id='synthetic-v1', provider_id=provider_id,
            material_type=MaterialType.JUDGMENT, source_tier=SourceTier.OFFICIAL,
            trust_status=TrustStatus.EVIDENCE_ELIGIBLE, official_identifier=identifier,
            official_url='https://example.test/judgment', citation='合成裁判', title='資遣費判決',
            fetched_at=now, verified_at=now, expires_at=now + timedelta(hours=1),
            content_hash=digest, normalized_content_hash=digest, normalized_text=text,
        )
        span = EvidenceSpan.from_exact_text(evidence_id='synthetic-judgment-evidence',
            source_id=source.source_id, section_id='reason', section_type='court_reasoning',
            exact_text=text, eligible_for_claim_support=True)
        return ProviderResult(status=Status.FOUND, provider_id=provider_id,
                              source_ids=[source.source_id], evidence_ids=[span.evidence_id]), source, [span]

    monkeypatch.setattr(service.executor.providers.judgments, 'exact_lookup', verified)
    obligation = next(o for o in run.obligations if o.kind is Kind.JUDGMENT_OFFICIAL_VERIFICATION)
    result = service.executor.execute(run, obligation)
    assert calls == ['DEMO,130,測,1,20990101,1' if direct else 'DEMO,130,測,2,20990101,1']
    assert result['metadata']['truncated']
    brief = service.get_state(run.run_id)['research_brief']
    item = brief['verified_sources'][0]
    assert item['source_verification_passed'] and item['relevance_status'] == 'lexical_match'
    assert item['source_tier'] == 'official'
    assert not item['relevance_confirmed'] and not item['claim_support_authorized']
    assert not brief['safe_to_present'] and not brief['answer_authorized']


@pytest.mark.parametrize('foreign,error', [(True, False), (False, True)])
def test_discovery_cannot_admit_foreign_or_failed_locator_metadata(tmp_path, monkeypatch, foreign, error):
    service = labor_service(tmp_path)
    provider = service.executor.providers.laws

    async def fake_search(*args, **kwargs):
        return ProviderResult(status=Status.ERROR if error else Status.FOUND,
            provider_id='untrusted' if foreign else provider.provider_id,
            error_code=ProviderErrorCode.OFFICIAL_SOURCE_UNAVAILABLE if error else None,
            metadata={'article_locators': [{'law_name': '合成勞動法', 'article_no': '17'}]})

    async def forbidden(*args, **kwargs):
        raise AssertionError('invalid discovery must not reach exact lookup')

    monkeypatch.setattr(provider, 'search_with_context', fake_search)
    monkeypatch.setattr(provider, 'exact_lookup', forbidden)
    run = service.create_run(QUERY, mode=DataMode.OFFICIAL_ONLY, depth=ResearchDepth.QUICK)
    service.continue_run(run.run_id, 'understand')
    service.continue_run(run.run_id, 'law')
    assert not service.store.list_evidence(run.run_id)


def test_new_discovery_uses_the_existing_request_budget(tmp_path, monkeypatch):
    service = labor_service(tmp_path)
    service.budget_defaults = service.budget_defaults.model_copy(update={'max_http_requests': 1})
    provider = service.executor.providers.laws
    original = provider.exact_lookup

    async def charge_exact(*args, **kwargs):
        charge_http_request()
        return await original(*args, **kwargs)

    monkeypatch.setattr(provider, 'exact_lookup', charge_exact)
    run = service.create_run(QUERY, mode=DataMode.OFFICIAL_ONLY, depth=ResearchDepth.QUICK)
    service.continue_run(run.run_id, 'understand')
    result = service.continue_run(run.run_id, 'law')
    assert 'HTTP_BUDGET_EXHAUSTED' in result['outcome']['warnings']
    assert not service.store.list_evidence(run.run_id)
    assert service.get_run(run.run_id).budget.used_http_requests == 1


def test_mcp_executes_natural_question_to_verified_material_without_answer_authorization(tmp_path):
    from alr_tw.config import Settings
    from tw_legal_rag_mcp.mcp_server.server import McpSession

    service = labor_service(tmp_path)
    session = McpSession(ready=True, settings=Settings(data_mode=DataMode.OFFICIAL_ONLY),
                         research_service=service)
    response = session.handle_message({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call',
        'params': {'name': 'execute_legal_research', 'arguments': {
            'query': QUERY, 'constraints': {'research_depth': 'quick'}, 'max_steps': 12}}})
    assert 'error' not in response, response
    payload = json.loads(response['result']['content'][0]['text'])['data']
    run_id = payload['run_id']
    state = service.get_state(run_id)
    assert state['query_preparation']['term_candidates']
    assert len(service.store.list_evidence(run_id)) == 3
    assert state['run']['query'] == QUERY
    brief = state['research_brief']
    assert not brief['safe_to_present'] and not brief['answer_authorized']
    assert all(not s['relevance_confirmed'] and not s['claim_support_authorized']
               for s in brief['verified_sources'])
