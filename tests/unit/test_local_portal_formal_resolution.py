from copy import deepcopy
import asyncio
from pathlib import Path
from types import SimpleNamespace

import pytest
from alr_tw.providers.local_portal import LocalPortalJudgmentProvider
from alr_tw.research.provider_executor import ProviderObligationExecutor
from test_local_portal_provider import (
    ExplodingOfficial, FakeOfficial, _verified_lookup_payload,
)


JID = "TSTV,130,測,1,20990101,1"
CITATION = "合成測試地方法院130年度測字第1號民事判決"


@pytest.fixture(autouse=True)
def synthetic_court(monkeypatch):
    from alr_tw.providers.official import judgments
    monkeypatch.setitem(judgments._COURT_CODES, "合成測試地方法院", "TST")


class FormalPortal:
    def __init__(self, *, rows=None, tamper_text=False, partial=False):
        self.payload = _verified_lookup_payload()
        row = self.payload["results"][0]
        row.update(jid=JID, source_id=JID, title="合成測試地方法院130年度測字第1號民事判決")
        self.rows = rows if rows is not None else [row]
        self.tamper_text = tamper_text
        self.partial = partial
        self.calls = []

    def call_capability(self, name, arguments):
        self.calls.append(name)
        payload = deepcopy(self.payload)
        if name == "judgment_keyword_search":
            assert arguments == {
                "keyword": "", "court": "合成測試地方法院", "year_from": 130,
                "year_to": 130, "case_word": "測", "case_number": "1", "top_k": 20,
            }
            payload["results"] = deepcopy(self.rows)
            payload["coverage"]["partial"] = self.partial
            payload.pop("trusted_text")
            payload.pop("trusted_text_hash")
        else:
            assert name == "judgment_lookup"
            assert arguments == {"jid": JID, "limit": 1}
            if self.tamper_text:
                payload["trusted_text_hash"] = "sha256:" + "e" * 64
        return payload


def test_unique_formal_docket_requires_second_trusted_lookup():
    portal = FormalPortal()
    provider = LocalPortalJudgmentProvider(
        Path("/tmp/legal"), portal=portal, official_provider=ExplodingOfficial(),
    )
    result, source, evidence = asyncio.run(provider.exact_lookup(CITATION))
    assert source is not None and evidence
    assert source.official_identifier == JID
    assert result.metadata["retrieval"] == "local_catalog_verified_cache"
    assert portal.calls == ["judgment_keyword_search", "judgment_lookup"]


@pytest.mark.parametrize("jid,title", [
    ("DEMO,130,測,1,20990101,1", "合成判決"),
    ("TSTV,129,測,1,20990101,1", "合成判決"),
    ("TSTV,130,他,1,20990101,1", "合成判決"),
    ("TSTV,130,測,2,20990101,1", "合成判決"),
    (JID, "民事裁定"),
])
def test_formal_resolution_rejects_mismatched_identity(jid, title):
    portal = FormalPortal(rows=[{"jid": jid, "source_id": jid, "title": title}])
    provider = LocalPortalJudgmentProvider(
        Path("/tmp/legal"), portal=portal, official_provider=FakeOfficial(),
    )
    _, source, evidence = asyncio.run(provider.exact_lookup(CITATION))
    assert source is None and evidence == []
    assert portal.calls == ["judgment_keyword_search"]


def test_duplicate_formal_candidates_remain_ambiguous():
    row = {"jid": JID, "source_id": JID, "title": "合成判決"}
    portal = FormalPortal(rows=[row, row])
    provider = LocalPortalJudgmentProvider(
        Path("/tmp/legal"), portal=portal, official_provider=FakeOfficial(),
    )
    _, source, evidence = asyncio.run(provider.exact_lookup(CITATION))
    assert source is None and evidence == []
    assert portal.calls == ["judgment_keyword_search"]


def test_partial_formal_search_cannot_establish_unique_match():
    portal = FormalPortal(partial=True)
    provider = LocalPortalJudgmentProvider(
        Path("/tmp/legal"), portal=portal, official_provider=FakeOfficial(),
    )
    _, source, evidence = asyncio.run(provider.exact_lookup(CITATION))
    assert source is None and evidence == []
    assert portal.calls == ["judgment_keyword_search"]


def test_formal_match_does_not_bypass_trusted_text_hash():
    portal = FormalPortal(tamper_text=True)
    provider = LocalPortalJudgmentProvider(
        Path("/tmp/legal"), portal=portal, official_provider=FakeOfficial(),
    )
    _, source, evidence = asyncio.run(provider.exact_lookup(CITATION))
    assert source is None and evidence == []
    assert portal.calls == ["judgment_keyword_search", "judgment_lookup"]


@pytest.mark.parametrize("text", [JID, CITATION])
def test_judgment_lookup_does_not_load_unrelated_law_catalog(text):
    class NoLawNetwork:
        async def resolve_citations(self, *args, **kwargs):
            raise AssertionError("judgment lookup must not fetch the law catalog")

    portal = FormalPortal()
    provider = LocalPortalJudgmentProvider(
        Path("/tmp/legal"), portal=portal, official_provider=ExplodingOfficial(),
    )
    providers = SimpleNamespace(
        laws=NoLawNetwork(), judgments=provider,
        constitutional=SimpleNamespace(normalize_identifier=lambda text: None),
    )
    result = ProviderObligationExecutor(None, providers).lookup(text)
    assert result["status"] == "found"
    assert result["source"]["metadata"]["retrieval"] == "local_catalog_verified_cache"
    assert result["claim_verified"] is False


@pytest.mark.parametrize("problem", ["missing_kind", "lookup_kind", "lookup_jid", "truncated", "projection_loss", "unknown_partial", "wrong_system"])
def test_formal_resolution_fails_closed(problem):
    row = {"jid": JID, "source_id": JID, "title": "合成判決"}
    portal = FormalPortal(rows=[row])
    citation = CITATION
    if problem == "missing_kind":
        portal.rows[0]["title"] = "案由"
    elif problem == "lookup_kind":
        portal.payload["results"][0]["title"] = "合成裁定"
    elif problem == "lookup_jid":
        portal.payload["results"][0]["jid"] = "TSTV,130,測,2,20990101,1"
    elif problem == "truncated":
        portal.rows = [row] + [{}] * 19 + [dict(row, jid="TSTV,130,測,1,20990201,1")]
    elif problem == "projection_loss":
        portal.rows.append({})
    elif problem == "unknown_partial":
        portal.partial = None
    else:
        citation = CITATION.replace("民事", "刑事")
    provider = LocalPortalJudgmentProvider(
        Path("/tmp/legal"), portal=portal, official_provider=FakeOfficial(),
    )
    _, source, evidence = asyncio.run(provider.exact_lookup(citation))
    assert source is None and not evidence


def test_mixed_law_and_judgment_keeps_law_resolution():
    class LawResolutionReached(Exception):
        pass

    class Laws:
        async def load(self):
            return SimpleNamespace(status=None)

        async def resolve_citations(self, *args, **kwargs):
            raise LawResolutionReached

    executor = ProviderObligationExecutor(None, SimpleNamespace(laws=Laws()))
    with pytest.raises(LawResolutionReached):
        executor.lookup("民法第184條 " + CITATION)


@pytest.mark.parametrize("problem", ["invalid_identifier", "exact_limit"])
def test_uniqueness_requires_every_candidate_and_uncapped_search(problem):
    row = {"jid": JID, "source_id": JID, "title": "合成判決"}
    rows = [row, {"jid": "invalid", "source_id": "invalid", "title": "合成判決"}]
    if problem == "exact_limit":
        rows = [dict(row, jid=f"TSTV,130,測,{i},20990101,1", source_id=f"synthetic-{i}")
                for i in range(1, 21)]
    portal = FormalPortal(rows=rows)
    provider = LocalPortalJudgmentProvider(
        Path("/tmp/legal"), portal=portal, official_provider=FakeOfficial(),
    )
    _, source, evidence = asyncio.run(provider.exact_lookup(CITATION))
    assert source is None and not evidence
    assert portal.calls == ["judgment_keyword_search"]


@pytest.mark.parametrize("stage", ["judgment_keyword_search", "judgment_lookup"])
def test_local_failure_preserves_error_through_official_fallback(stage):
    from alr_tw.contracts.providers import ProviderResultStatus, ProviderErrorCode

    class UnavailablePortal(FormalPortal):
        def call_capability(self, name, arguments):
            if name == stage:
                return {"writes_performed": False, "status": "source_unavailable", "success": False}
            return super().call_capability(name, arguments)

    provider = LocalPortalJudgmentProvider(
        Path("/tmp/legal"), portal=UnavailablePortal(), official_provider=FakeOfficial(),
    )
    local = provider._local_lookup(CITATION)
    assert local.status is ProviderResultStatus.ERROR
    assert local.error_code is ProviderErrorCode.EXTERNAL_PROVIDER_UNAVAILABLE
    result, source, evidence = asyncio.run(provider.exact_lookup(CITATION))
    assert source is None and not evidence
    assert result.metadata["local_portal_lookup_status"] == "error"
    assert result.metadata["local_portal_error_code"] == "EXTERNAL_PROVIDER_UNAVAILABLE"
