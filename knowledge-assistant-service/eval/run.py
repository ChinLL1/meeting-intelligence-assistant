"""Wires every other file in /eval together
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import qmsum
from baseline import BM25Retriever, retrieved_turns  
from chunking import chunk_turns 
from metrics import aggregate, format_report, score_one 


def evaluate(meetings: list[dict], k: int, max_words: int) -> tuple[list[dict], int]:
    """loop over meetings, split them into chunks, build a BM25 retriever for it, then 
    run every question through it. Each result gets scored against that question's
    'answer key' (QMSum gold_spans)
    """
    scores = []
    n_chunks = 0

    for meeting in meetings:
        chunks = chunk_turns(meeting["turns"], max_words=max_words)
        n_chunks += len(chunks)
        retriever = BM25Retriever(chunks)

        for query in meeting["queries"]:
            top = retriever.search(query["question"], k=k)
            scores.append(score_one(retrieved_turns(top), qmsum.gold_turns(query)))

    return scores, n_chunks


def main() -> int:
    """COMMAND LINE ARGUMENTS:
    --split: default="val",
    --k: chunks retrieved per question, default=5
    --max-words: chunk size, default=250
    """
    parser = argparse.ArgumentParser(description="Score the BM25 baseline on QMSum.")
    parser.add_argument("--split", default="val", choices=["val", "test", "train"])
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--max-words", type=int, default=250)
    args = parser.parse_args()

    started = time.perf_counter()
    meetings = qmsum.load_split(args.split)
    n_queries = sum(len(m["queries"]) for m in meetings)
    print(f"split={args.split}  meetings={len(meetings)}  queries={n_queries}")

    if n_queries == 0:
        print("No scoreable queries found.", file=sys.stderr)
        return 1

    scores, n_chunks = evaluate(meetings, k=args.k, max_words=args.max_words)
    print(f"retriever=BM25  max_words={args.max_words}  chunks={n_chunks}\n")
    print(format_report(aggregate(scores, k=args.k)))
    print(f"\n  took {time.perf_counter() - started:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
