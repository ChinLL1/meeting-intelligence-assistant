"""Tests for the arithmetic behind the evaluation numbers: the bootstrap that says whether
two retrievers differ, and the tallies of the judge's verdicts. No model is called."""

import json

import pytest

from eval import judge
from eval.compare import bootstrap


def scores(hits_per_meeting: list[list[bool]]) -> list[list[dict]]:
    return [[{"hit": hit} for hit in meeting] for meeting in hits_per_meeting]


def test_bootstrap_interval_sits_on_the_difference_when_every_meeting_agrees():
    worse = scores([[False] * 5] * 8)
    better = scores([[True] * 5] * 8)
    assert bootstrap(worse, better, "hit", resamples=300) == (1.0, 1.0, 1.0)
    assert bootstrap(worse, worse, "hit", resamples=300) == (0.0, 0.0, 0.0)


def test_bootstrap_interval_spans_zero_when_meetings_disagree():
    # B wins every question in half the meetings and loses every question in the other half
    a = scores([[False] * 5, [True] * 5] * 4)
    b = scores([[True] * 5, [False] * 5] * 4)
    difference, low, high = bootstrap(a, b, "hit", resamples=2000)
    assert difference == 0.0
    assert low < 0 < high


def test_bootstrap_weighs_questions_not_meetings():
    # one big meeting where B wins 9 questions, one small one where it loses 1: +8 over 10
    a = scores([[False] * 9, [True]])
    b = scores([[True] * 9, [False]])
    assert bootstrap(a, b, "hit", resamples=10)[0] == pytest.approx(0.8)


def write(path, rows):
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")


def verdict(meeting, index, correctness, support):
    return {"meeting_id": meeting, "query_index": index, "question": "q", "answer": "a",
            "reference": "r", "correctness": correctness, "support": support, "reason": "why"}


def test_summary_counts_abstentions_as_not_correct_and_leaves_them_out_of_support(tmp_path, monkeypatch):
    monkeypatch.setattr(judge, "ANSWERS_DIR", tmp_path)
    write(tmp_path / "run.judged.jsonl", [
        verdict("m1", 0, "correct", "full"),
        verdict("m1", 1, "correct", "partial"),
        verdict("m1", 2, "partial", "full"),
        verdict("m2", 0, "incorrect", "full"),
        verdict("m2", 1, "abstained", "none"),
    ])
    summary = judge.summarise("run")

    assert (summary["questions"], summary["answered"], summary["abstained"]) == (5, 4, 1)
    assert (summary["correct"], summary["partial"], summary["incorrect"]) == (2, 1, 1)
    # support is counted over the 4 answers given: the abstention's "none" is not an answer
    assert (summary["support_full"], summary["support_partial"], summary["support_none"]) == (3, 1, 0)
    assert summary["correct_and_fully_supported"] == 1


def test_a_retried_question_is_counted_once_and_failures_are_ignored(tmp_path):
    path = tmp_path / "run.jsonl"
    write(path, [
        {"meeting_id": "m1", "query_index": 0, "answer": "", "error": "gpt: APITimeoutError"},
        {"meeting_id": "m1", "query_index": 0, "answer": "second try", "error": None},
        {"meeting_id": "m1", "query_index": 1, "answer": "other", "error": None},
    ])
    rows = judge.load_rows(path)
    assert sorted(row["answer"] for row in rows) == ["other", "second try"]
    assert judge.load_rows(tmp_path / "missing.jsonl") == []


def test_judge_prompt_cuts_an_endless_citation_list():
    row = {"question": "Q?", "reference": "R.", "answer": "A.",
           "cited_text": [f"[{i}] A: " + "word " * 400 for i in range(10)]}
    prompt = judge.judge_prompt(row)
    assert prompt.startswith("Question: Q?\n\nReference answer: R.\n\nAssistant's answer: A.\n\nCited turns:\n[0] A:")
    assert "(more cited turns were left out here)" in prompt
    assert "[9] A:" not in prompt
    assert len(prompt.split()) < judge.MAX_CITED_WORDS + 500
