"""Tests for the QMSum answer key and the metrics every findings number depends on."""

import pytest

from eval.metrics import aggregate, score_one
from eval.qmsum import clean_text, gold_turns, parse_meeting, parse_queries


def test_gold_spans_are_inclusive_at_both_ends():
    assert gold_turns({"gold_spans": [(2, 4)]}) == {2, 3, 4}
    assert gold_turns({"gold_spans": [(7, 7)]}) == {7}


def test_multiple_and_overlapping_spans_union_without_duplicates():
    assert gold_turns({"gold_spans": [(0, 1), (5, 6)]}) == {0, 1, 5, 6}
    assert gold_turns({"gold_spans": [(0, 3), (2, 5)]}) == {0, 1, 2, 3, 4, 5}


def test_qmsum_string_bounds_become_integers():
    # QMSum stores span bounds as strings: "10" must not compare like text ("10" < "9")
    raw = [{"query": "q", "answer": "a", "relevant_text_span": [["9", "10"]]}]
    query = parse_queries(raw)[0]
    assert query["gold_spans"] == [(9, 10)]
    assert gold_turns(query) == {9, 10}


def test_clean_text_removes_annotation_tags_without_gluing_words():
    assert clean_text("so {vocalsound} we {disfmarker}{disfmarker} ship") == "so we ship"


def test_span_past_the_end_of_the_transcript_is_rejected():
    raw = {
        "meeting_transcripts": [{"speaker": "A", "content": "hi"}, {"speaker": "B", "content": "yo"}],
        "specific_query_list": [{"query": "q", "answer": "a", "relevant_text_span": [["1", "2"]]}],
    }
    with pytest.raises(AssertionError, match="outside 0..1"):
        parse_meeting("m", raw)


@pytest.mark.parametrize("retrieved, gold, ceiling", [
    ({1, 2}, {1, 2, 3, 4}, 0.5),       # 2 turns retrieved can cover at most half of 4 gold
    ({1, 2, 3, 4, 5, 6}, {1, 2}, 1.0),  # retrieving more than the gold span caps at 1
    (set(), {1, 2}, 0.0),
    ({1}, set(), 0.0),                 # no gold span: no ceiling, no division by zero
])
def test_ceiling_is_the_best_recall_possible_with_that_many_turns(retrieved, gold, ceiling):
    assert score_one(retrieved, gold)["ceiling"] == pytest.approx(ceiling)


def test_ceiling_is_independent_of_which_turns_were_retrieved():
    # all wrong turns: recall 0, but the ceiling only depends on how many were retrieved
    got = score_one({10, 11}, {1, 2, 3, 4})
    assert got["recall"] == 0.0
    assert got["ceiling"] == pytest.approx(0.5)


def test_aggregate_macro_averages_over_questions():
    scores = [score_one({1, 2}, {1, 2}), score_one({7, 8}, {1, 2, 3, 4})]
    report = aggregate(scores, k=5)
    assert report["n_queries"] == 2
    assert report["hit_rate"] == pytest.approx(0.5)
    assert report["precision"] == pytest.approx(0.5)   # (1.0 + 0.0) / 2
    assert report["recall"] == pytest.approx(0.5)      # (1.0 + 0.0) / 2
    assert report["ceiling"] == pytest.approx(0.75)    # (1.0 + 0.5) / 2
    assert report["avg_retrieved"] == pytest.approx(2.0)
    assert report["median_gold"] == pytest.approx(3.0)


def test_aggregate_refuses_an_empty_run():
    with pytest.raises(ValueError):
        aggregate([], k=5)
