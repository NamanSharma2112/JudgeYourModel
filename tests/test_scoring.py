import pytest

from judgeyourmodel import UserError
from judgeyourmodel.scoring import field_matches, find_json, score_fields
from judgeyourmodel.summary import paired_p_value, wilson


@pytest.mark.parametrize("kind, expected, got, same", [
    ("text", "Halden & Sons", " halden &  sons", True),
    ("text", "Halden & Sons", "Halden", False),
    ("exact", "Halden", "halden", False),
    ("number", "1483.57", "$1,483.57", True),
    ("number", "1483.57", "1,483.57 USD", True),
    ("number", "1483.5", "1483.50", True),
    ("number", "-5", "-$5.00", True),
    ("number", "543", "543 billion", False),
    ("number", "1483.57", "1,48357", False),
    ("date", "2026-03-19", "19-Mar-2026", True),
    ("date", "2026-03-19", "March 19th, 2026", True),
    ("date", "2026-04-03", "03/04/2026", False),  # ambiguous, so never accepted
    ("text", "", "", True),
    ("text", "", "PO-1", False),
    ("number", "5", "", False),
])
def test_field_matches(kind, expected, got, same):
    assert field_matches(kind, expected, got) is same


def test_unparseable_label_is_an_error_not_a_miss():
    with pytest.raises(UserError, match="Fix the label"):
        field_matches("date", "03/04/2026", "2026-04-03")


@pytest.mark.parametrize("text", [
    '{"total": 5.10}', 'Sure! Here:\n```json\n{"total": 5.10}\n```', 'a {b} c {"total": 5.10}'])
def test_find_json_ignores_wrapping(text):
    assert find_json(text) == {"total": "5.10"}


def test_score_fields_reports_what_is_wrong():
    fields = {"total": "number", "po": "text"}
    score = score_fields(fields, {"total": "5", "po": ""}, '{"total": 6, "po": null}')
    assert (score.value, score.wrong, score.passed) == (0.5, ["total"], False)
    assert score_fields(fields, {"total": "5", "po": ""}, '{"total": 5}').passed


def test_no_json_fails_even_when_every_field_should_be_empty():
    assert score_fields({"po": "text"}, {"po": ""}, "I can't find one").value == 0


def test_wilson_interval_matches_published_values():
    low, high = wilson(8, 10)
    assert (round(low, 3), round(high, 3)) == (0.490, 0.943)
    assert wilson(10, 10)[1] == 1 and wilson(0, 10)[0] == 0


def test_paired_p_value():
    assert paired_p_value([True] * 6, [False] * 6) == pytest.approx(2 / 64)
    assert paired_p_value([True] * 5, [True] * 5) == 1
