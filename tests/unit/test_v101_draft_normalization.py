from copy import deepcopy

import pytest

from alr_tw.contracts.providers import DataMode
from alr_tw.research.draft_workspace import _text_ranges, review_draft
from test_v080_finalization_integration import NOW, _prepared_service


@pytest.mark.parametrize('answer,claim,expected', [
    ('가\u11a8責任', '각責任', (0, 4)),
    ('\u1100\u1161\u1102\u1161責任', '가', (0, 2)),
    ('甲 應負責', '甲應負責', (0, 5)),
    ('Ａ應負責', 'A 應負責', (0, 4)),
    ('e\u0301應負責', 'é應負責', (0, 5)),
    ('甲\n應負責', '甲應負責', None),
    ('²應負責', '2應負責', None),
    ('甲不應負責', '甲應負責', None),
])
def test_original_offsets_preserve_strict_equivalence(answer, claim, expected):
    ranges, truncated = _text_ranges(answer, claim)
    assert not truncated
    assert ranges == ([] if expected is None else [{'start': expected[0], 'end': expected[1]}])


def test_range_limit_reports_truncation():
    ranges, truncated = _text_ranges('Ａ。' * 33, 'A')
    assert len(ranges) == 32 and truncated


def test_preflight_accepts_strict_normalization_without_authorization(tmp_path):
    service, run_id, eid = _prepared_service(tmp_path, mode=DataMode.OFFICIAL_ONLY)
    answer = '合成責任法第1條規定，行為人應負合成責任。'
    bindings = [{'claim_id': 'probe', 'claim_text': answer.replace('行為人', '行為人 '),
                 'claim_type': 'law_rule', 'evidence_ids': [eid]}]
    original = deepcopy(bindings)
    before = service.store.validation_material_digest(run_id)
    result = review_draft(service.store, run_id, answer, bindings, now=NOW)
    assert not result['safe_to_present'] and not result['final_answer_authorized']
    assert result['annotations'][0]['text_ranges'] == [{'start': 0, 'end': len(answer)}]
    assert bindings == original
    assert service.store.validation_material_digest(run_id) == before
    strict = service.validate_answer(run_id, answer, 'new-operation', now=NOW,
                                     claim_bindings=bindings)
    assert strict['safe_to_present']


def test_separate_decomposed_syllables_have_separate_ranges():
    text = '\u1100\u1161\u1100\u1161'
    ranges, truncated = _text_ranges(text, '가')
    assert ranges == [{'start': 0, 'end': 2}, {'start': 2, 'end': 4}]
    assert not truncated
