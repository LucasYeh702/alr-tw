"""Synthetic complete-locator matching for the non-answer research brief."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

from alr_tw.contracts.research import AnswerMode
from alr_tw.contracts.sources import EvidenceSpan, MaterialType, SourceRecord, SourceTier, TrustStatus
from alr_tw.research.service import ResearchService


def source(citation, *, material=MaterialType.LAW, identifier="SYNTHETIC:17", title="合成來源"):
    now = datetime.now(UTC)
    text = "僅為合成測試內容。"
    return SourceRecord(
        source_id="synthetic-source", source_key="synthetic-source", source_version_id="v1",
        provider_id="synthetic-provider", material_type=material, source_tier=SourceTier.OFFICIAL,
        trust_status=TrustStatus.EVIDENCE_ELIGIBLE, official_identifier=identifier,
        citation=citation, title=title, fetched_at=now, verified_at=now,
        expires_at=now + timedelta(hours=1), content_hash=EvidenceSpan.hash_text(text),
        normalized_content_hash=EvidenceSpan.hash_text(text), normalized_text=text,
        metadata={"relevance_confirmed": True, "claim_support_authorized": True},
    )


def brief(query, item):
    owner = SimpleNamespace(store=SimpleNamespace(list_sources=lambda run_id: [item]))
    run = SimpleNamespace(run_id="synthetic-run", query=query, state=None,
                          obligations=[], coverage=SimpleNamespace(limitations=[]))
    contract = SimpleNamespace(workflow_complete=False, answer_mode=AnswerMode.REFUSAL_ONLY,
                               safe_next_actions=[], blockers=[])
    return ResearchService._research_brief(owner, run, contract, now=datetime.now(UTC))


@pytest.mark.parametrize("query,citation", [
    ("請查勞基法第17條", "勞動基準法第17條"),
    ("請查消保法第7條", "消費者保護法第7條"),
    ("請查民法第184條之1", "民法第184-1條"),
    ("請查民法第184之1條", "民法第184-1條"),
    ("請查民法第１８４－１條", "民法第184-1條"),
])
def test_law_alias_and_subarticle_forms_remain_direct(query, citation):
    result = brief(query, source(citation))
    assert result["verified_sources"][0]["selection_basis"] == "direct_reference"
    assert not result["pending_relevance_sources"]


@pytest.mark.parametrize("query,citation", [
    ("請查民法第184條之1", "民法第184條"),
    ("請查民法第184-1條", "民法第184條"),
    ("請查民法第184條之11", "民法第184-1條"),
    ("請查民法第1184條", "民法第184條"),
])
def test_other_articles_are_not_direct_substring_matches(query, citation):
    result = brief(query, source(citation))
    assert not result["verified_sources"]
    assert result["pending_relevance_sources"][0]["selection_basis"] == "unconfirmed"


@pytest.mark.parametrize("query,direct", [
    ("請查 SYNTHETIC:17", True),
    ("請查 SYNTHETIC:170", False),
    ("請查 SYNTHETIC:17-1", False),
    ("請查 XSYNTHETIC:17", False),
])
def test_official_identifier_requires_complete_token(query, direct):
    result = brief(query, source("合成法第17條"))
    assert bool(result["verified_sources"]) is direct


JUDGMENT = "臺灣臺北地方法院130年度測字第999999號民事判決"


@pytest.mark.parametrize("query,direct", [
    ("請查台灣台北地方法院130年測字第999999號民事判決", True),
    ("請查臺灣臺北地方法院130年度測字第999999號", True),
    ("請查臺灣臺北地方法院130年度測字第999999號民事裁定", False),
    ("請查臺灣臺北地方法院130年度測字第999999號刑事判決", False),
    ("請查臺灣臺北地方法院130年度測字第9999990號民事判決", False),
])
def test_formal_citation_keeps_system_kind_and_number(query, direct):
    item = source(JUDGMENT, material=MaterialType.JUDGMENT,
                  identifier="DEMO,130,測,999999,20990101,1", title=JUDGMENT)
    before = item.model_dump()
    result = brief(query, item)
    assert bool(result["verified_sources"]) is direct
    assert result["source_verification_passed_count"] == 1
    selected = (result["verified_sources"] + result["pending_relevance_sources"])[0]
    assert not selected["relevance_confirmed"] and not selected["claim_support_authorized"]
    assert not result["answer_authorized"] and not result["safe_to_present"]
    assert item.model_dump() == before


def test_missing_document_kind_does_not_accept_user_added_kind():
    item = source("臺灣臺北地方法院130年度測字第999999號", material=MaterialType.JUDGMENT,
                  identifier="DEMO,130,測,999999,20990101,1")
    result = brief("請查臺灣臺北地方法院130年度測字第999999號裁定", item)
    assert not result["verified_sources"]
    assert result["pending_relevance_source_count"] == 1


@pytest.mark.parametrize('suffix,selected', [('', True), ('裁定', False), ('之1', False)])
def test_exact_server_owned_summary_division_citation_stays_direct(suffix, selected):
    citation = '臺灣新北地方法院板橋簡易庭130年度測字第999999號民事判決'
    item = source(citation, material=MaterialType.JUDGMENT,
                  identifier='DEMO,130,測,999999,20990101,1')
    result = brief('請查' + citation + suffix, item)
    assert bool(result['verified_sources']) is selected
    assert bool(result['pending_relevance_sources']) is not selected
    assert not result['answer_authorized'] and not result['safe_to_present']


def test_case_reason_is_not_an_explicit_judgment_locator():
    item = source('聲請終止收養關係', material=MaterialType.JUDGMENT,
                  identifier='DEMO,130,測,999999,20990101,1')
    result = brief('請查聲請終止收養關係', item)
    assert not result['verified_sources']
    assert result['pending_relevance_sources'][0]['selection_basis'] == 'unconfirmed'
