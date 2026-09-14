"""Scoring retrieved turns against gold turns from QMSum.

Aggregation and reporting for batch of retrieved turns  
"""

from statistics import mean, median


def score_one(retrieved_turns: set[int], gold_turns: set[int]) -> dict:
    """Returns metrics to judge performance of retrieved_turns by testing against
    gold_turns from QMSum
    """
    n_overlaps = len(retrieved_turns & gold_turns)
    
    return {
        "hit": (n_overlaps > 0),
        "precision": n_overlaps / len(retrieved_turns) if len(retrieved_turns) != 0 else 0.0,
        "recall": n_overlaps / len(gold_turns) if len(gold_turns) != 0 else 0.0,
        # because recall alone isnt very telling, when len(gold_turns) can be alot larger 
        # than len(retrieved_turns), then recall will be low regardless of % hit
        "ceiling": ( 
            min(len(retrieved_turns), len(gold_turns)) / len(gold_turns)
            if len(gold_turns) != 0
            else 0.0
        ), 
        "n_retrieved": len(retrieved_turns),
        "n_gold": len(gold_turns)
    }


def aggregate(scores: list[dict], k: int) -> dict:
    """Takes a list of dicts (compiled from the output of score_one())
    to get overall aggregated metrics
    """
    if not scores:
        raise ValueError("No scores to aggregate.")

    return {
        "k": k,
        "n_queries": len(scores),
        "hit_rate": mean(s["hit"] for s in scores),
        "precision": mean(s["precision"] for s in scores),
        "recall": mean(s["recall"] for s in scores),
        "ceiling": mean(s["ceiling"] for s in scores),
        "avg_retrieved": mean(s["n_retrieved"] for s in scores),
        "median_gold": median(s["n_gold"] for s in scores),
    }


def format_report(report: dict) -> str:
    """Prints report.
    """
    k = report["k"]
    return "\n".join(
        [
            f"  queries           {report['n_queries']}",
            f"  hit_rate@{k:<9} {report['hit_rate']:.3f}   found the right region at all",
            f"  precision@{k:<8} {report['precision']:.3f}   retrieved turns that were gold",
            f"  recall@{k:<11} {report['recall']:.3f}   of ceiling {report['ceiling']:.3f}",
            f"  turns pulled      {report['avg_retrieved']:.1f} avg",
            f"  median gold span  {report['median_gold']:.0f} turns",
        ]
    )


def self_check() -> None:
    """its in the name lol... just for testing the function implementations
    """
    cases = [
        # retrieved,      gold,     hit,   precision, recall
        ({1, 2, 3},       {1, 2, 3}, True,  1.0,       1.0),
        ({7, 8},          {1, 2},    False, 0.0,       0.0),
        ({1, 2, 3, 4},    {1, 2},    True,  0.5,       1.0),
        ({1, 2},          {1, 2, 3, 4}, True, 1.0,     0.5),
        (set(),           {1, 2},    False, 0.0,       0.0),
    ]

    for retrieved, gold, want_hit, want_precision, want_recall in cases:
        got = score_one(retrieved, gold)
        assert got["hit"] == want_hit, f"{retrieved} vs {gold}: hit {got['hit']}, want {want_hit}"
        assert abs(got["precision"] - want_precision) < 1e-9, (
            f"{retrieved} vs {gold}: precision {got['precision']}, want {want_precision}"
        )
        assert abs(got["recall"] - want_recall) < 1e-9, (
            f"{retrieved} vs {gold}: recall {got['recall']}, want {want_recall}"
        )

    print(f"score_one passed all {len(cases)} cases")


if __name__ == "__main__":
    self_check()
