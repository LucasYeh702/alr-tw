"""Synthetic subject/body separation and brief migration regressions."""
from datetime import UTC, datetime, timedelta

import pytest

from alr_tw.contracts.providers import DataMode
from alr_tw.contracts.research import ResearchDepth
from alr_tw.contracts.sources import EvidenceSpan, MaterialType, SourceRecord, SourceTier, TrustStatus
from alr_tw.research.relevance import judgment_relevance
from test_v060_provider_research_integration import _service

QUERY = '合成雇主裁員的預告期間與資遣費爭議'
BODY = '合成背景提及資遣費、預告期間、預告工資、勞動契約與雇主工資。'


def test_subject_clue_beats_richer_incidental_body_without_authorizing_support():
    direct = judgment_relevance(QUERY, title='給付資遣費', excerpt='合成理由')
    incidental = judgment_relevance(QUERY, title='給付貨款', excerpt=BODY)
    unknown = judgment_relevance(QUERY, title='聲請收養', excerpt='合成程序')
    assert direct['priority'] == 2
    assert incidental['priority'] == 1 and incidental['score'] > 0
    assert unknown['priority'] == 0
    assert [v['basis'] for v in (direct, incidental, unknown)] == [
        'subject_match', 'text_only', 'unconfirmed']
    assert all(v['candidate_only'] and not v['claim_support_authorized']
               for v in (direct, incidental, unknown))
    assert judgment_relevance(QUERY, case_reason='給付資遣費')['priority'] == 2


def source(identifier, title, *, text=BODY, material=MaterialType.JUDGMENT):
    now = datetime.now(UTC)
    return SourceRecord(
        source_id=identifier, source_key=identifier, source_version_id=identifier + '-v1',
        provider_id='synthetic-provider', material_type=material, source_tier=SourceTier.OFFICIAL,
        trust_status=TrustStatus.EVIDENCE_ELIGIBLE, official_identifier=identifier,
        citation='合成引用-' + identifier, title=title,
        fetched_at=now, verified_at=now, expires_at=now + timedelta(hours=1),
        content_hash=EvidenceSpan.hash_text(text), normalized_content_hash=EvidenceSpan.hash_text(text),
        normalized_text=text,
    )


def test_brief_separates_pending_sources_without_deleting_or_promoting_them(tmp_path):
    service = _service(tmp_path)
    run = service.create_run(QUERY, mode=DataMode.OFFICIAL_ONLY, depth=ResearchDepth.QUICK)
    items = [source('direct-topic', '資遣費'), source('background-only', '給付貨款'),
             source('unknown-topic', '聲請收養', text='合成程序'),
             source('peripheral-law', '合成其他法', material=MaterialType.LAW)]
    for item in items:
        service.store.save_source(run.run_id, item)
    before = service.store.list_sources(run.run_id)
    brief = service.get_state(run.run_id)['research_brief']
    assert brief['schema_version'] == 'alr-tw.research-brief/v2'
    assert [s['source_id'] for s in brief['verified_sources']] == ['direct-topic']
    assert {s['source_id'] for s in brief['pending_relevance_sources']} == {
        'background-only', 'unknown-topic', 'peripheral-law'}
    assert brief['verified_source_count'] == 1
    assert brief['pending_relevance_source_count'] == 3
    assert brief['source_verification_passed_count'] == 4
    assert 'SOURCE_RELEVANCE_REVIEW_REQUIRED' in brief['reason_codes']
    for item in brief['verified_sources'] + brief['pending_relevance_sources']:
        assert item['source_verification_passed']
        assert not item['relevance_confirmed'] and not item['claim_support_authorized']
    assert not brief['safe_to_present'] and not brief['answer_authorized']
    assert service.store.list_sources(run.run_id) == before


def test_explicit_identifier_keeps_off_topic_source_visible(tmp_path):
    service = _service(tmp_path)
    run = service.create_run(QUERY + ' synthetic-requested-source', mode=DataMode.OFFICIAL_ONLY)
    service.store.save_source(run.run_id, source('synthetic-requested-source', '其他主題'))
    brief = service.get_state(run.run_id)['research_brief']
    assert brief['verified_sources'][0]['selection_basis'] == 'direct_reference'
    assert not brief['pending_relevance_sources']


@pytest.mark.parametrize('title,group', [('資遣費', 'verified'), ('貨款', 'pending_relevance')])
def test_each_brief_group_is_bounded_and_counts_omissions(tmp_path, title, group):
    service = _service(tmp_path)
    run = service.create_run(QUERY, mode=DataMode.OFFICIAL_ONLY)
    for index in range(66):
        service.store.save_source(run.run_id, source(f'synthetic-{index}', title))
    brief = service.get_state(run.run_id)['research_brief']
    assert len(brief[group + '_sources']) == 64
    assert brief[group + '_source_count'] == 66
    assert brief['omitted_' + group + '_source_count'] == 2
    assert brief['source_verification_passed_count'] == 66


def test_exact_verification_budget_prefers_subject_over_body(tmp_path, monkeypatch):
    from alr_tw.contracts.providers import ProviderCandidate, ProviderResult, ProviderResultStatus
    from alr_tw.contracts.research import ResearchObligationKind

    service = _service(tmp_path)
    run = service.create_run(QUERY + '裁判', mode=DataMode.OFFICIAL_ONLY,
                             depth=ResearchDepth.QUICK, max_judgment_verifications=1)
    provider = service.executor.providers.judgments
    for index, title, text in [(1, '買賣貨款', BODY * 3), (2, '給付資遣費', '合成理由')]:
        candidate = ProviderCandidate(candidate_id=f'candidate-{index}', provider_id=provider.provider_id,
            title=title, excerpt=text, official_identifier=f'DEMO,130,測,{index},20990101,1')
        service.store.save_candidate(run.run_id, candidate, expires_at=run.expires_at)
    calls = []

    async def exact(identifier, **kwargs):
        calls.append(identifier)
        return ProviderResult(status=ProviderResultStatus.NOT_FOUND, provider_id=provider.provider_id), None, None

    monkeypatch.setattr(provider, 'exact_lookup', exact)
    obligation = next(item for item in run.obligations
                      if item.kind is ResearchObligationKind.JUDGMENT_OFFICIAL_VERIFICATION)
    service.executor.execute(run, obligation)
    assert calls == ['DEMO,130,測,2,20990101,1']
