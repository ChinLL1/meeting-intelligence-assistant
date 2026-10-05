"""Is retriever B really better than retriever A, or is the gap just luck?

Runs both on the same questions and reports the difference in each metric with a 95%
confidence interval. The interval comes from a cluster bootstrap: whole meetings are
re-drawn with replacement many times, because questions about the same meeting are not
independent of each other. An interval that includes 0 means the data cannot tell the two
retrievers apart.

    python eval/compare.py --a dense:bge-m3 --b dense:openai-large
    python eval/compare.py --a dense:bge-m3 --b hybrid:bge-m3:0.565

A retriever is written  name:embedder[:dense_weight]  (bm25 needs no embedder).
"""

import argparse
import random
import sys
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR))          # qmsum, metrics, run
sys.path.insert(0, str(EVAL_DIR.parent))   # src.retrieval

import qmsum
from metrics import score_one
from run import make_retriever_factory
from src.retrieval.chunking import chunk_turns, retrieved_turns

METRICS = ("hit", "precision", "recall")
RESAMPLES = 10_000


def parse_spec(spec: str) -> dict:
    """ "hybrid:bge-m3:0.565" -> {name, embedder, dense_weight}."""
    parts = spec.split(":")
    return {
        "name": parts[0],
        "embedder": parts[1] if len(parts) > 1 else "bge-m3",
        "dense_weight": float(parts[2]) if len(parts) > 2 else 0.5,
    }


def scores_by_meeting(meetings: list[dict], spec: dict, k: int, max_words: int) -> list[list[dict]]:
    """One list of per-question scores for each meeting, in meeting order."""
    make_retriever = make_retriever_factory(
        spec["name"], meetings, max_words, spec["embedder"], dense_weight=spec["dense_weight"])
    result = []
    for meeting in meetings:
        retriever = make_retriever(chunk_turns(meeting["turns"], max_words=max_words))
        result.append([
            score_one(retrieved_turns(retriever.search(q["question"], k=k)), qmsum.gold_turns(q))
            for q in meeting["queries"]
        ])
    return result


def mean_difference(a: list[list[dict]], b: list[list[dict]], meetings: list[int], metric: str) -> float:
    """Average of (B - A) over every question of the given meetings."""
    total, count = 0.0, 0
    for m in meetings:
        for score_a, score_b in zip(a[m], b[m]):
            total += float(score_b[metric]) - float(score_a[metric])
            count += 1
    return total / count


def bootstrap(a: list[list[dict]], b: list[list[dict]], metric: str,
              resamples: int = RESAMPLES, seed: int = 0) -> tuple[float, float, float]:
    """(difference, low, high): the observed B - A and its 95% interval."""
    rng = random.Random(seed)
    meetings = [m for m in range(len(a)) if a[m]]
    observed = mean_difference(a, b, meetings, metric)
    draws = sorted(
        mean_difference(a, b, rng.choices(meetings, k=len(meetings)), metric)
        for _ in range(resamples)
    )
    return observed, draws[int(0.025 * resamples)], draws[int(0.975 * resamples) - 1]


def main() -> int:
    parser = argparse.ArgumentParser(description="Compare two retrievers on QMSum.")
    parser.add_argument("--a", required=True, help="baseline, e.g. dense:bge-m3")
    parser.add_argument("--b", required=True, help="challenger, e.g. dense:openai-large")
    parser.add_argument("--split", default="val", choices=["val", "test", "train"])
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--max-words", type=int, default=250)
    args = parser.parse_args()

    meetings = qmsum.load_split(args.split)
    a = scores_by_meeting(meetings, parse_spec(args.a), args.k, args.max_words)
    b = scores_by_meeting(meetings, parse_spec(args.b), args.k, args.max_words)
    n_questions = sum(len(scores) for scores in a)

    print(f"\nA = {args.a}    B = {args.b}    split={args.split}  k={args.k}  "
          f"{n_questions} questions in {len(meetings)} meetings\n")
    print(f"  {'metric':<10} {'A':>7} {'B':>7} {'B - A':>8}   95% interval       better / worse")
    for metric in METRICS:
        mean_a = sum(float(s[metric]) for scores in a for s in scores) / n_questions
        mean_b = sum(float(s[metric]) for scores in b for s in scores) / n_questions
        difference, low, high = bootstrap(a, b, metric)
        pairs = [(float(x[metric]), float(y[metric])) for sa, sb in zip(a, b) for x, y in zip(sa, sb)]
        better = sum(y > x for x, y in pairs)
        worse = sum(y < x for x, y in pairs)
        verdict = "" if low <= 0 <= high else "   <- interval excludes 0"
        print(f"  {metric:<10} {mean_a:>7.3f} {mean_b:>7.3f} {difference:>+8.3f}   "
              f"[{low:+.3f}, {high:+.3f}]   {better:>3} / {worse:<3}{verdict}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
