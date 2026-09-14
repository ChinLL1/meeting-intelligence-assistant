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


def make_retriever_factory(name: str, meetings: list[dict], max_words: int, embedder_name: str):
    if name == "bm25":
        return BM25Retriever
    if name == "dense":
        from dense import DenseRetriever, make_embedder

        embedder = make_embedder(embedder_name, verbose=True)
        embedder.embed(
            [c["content"] for m in meetings for c in chunk_turns(m["turns"], max_words=max_words)],
            task_type="RETRIEVAL_DOCUMENT",
        )
        embedder.embed(
            [q["question"] for m in meetings for q in m["queries"]],
            task_type="RETRIEVAL_QUERY",
        )
        return lambda chunks: DenseRetriever(chunks, embedder)
    raise ValueError(f"unknown retriever {name!r}")


def evaluate(meetings: list[dict], k: int, max_words: int, make_retriever) -> tuple[list[dict], int]:
    """loop over meetings, split them into chunks, build a retriever (BM25 or dense) for it,
    then run every question through it. Each result gets scored against that question's
    'answer key' (QMSum gold_spans)
    """
    scores = []
    n_chunks = 0

    for meeting in meetings:
        chunks = chunk_turns(meeting["turns"], max_words=max_words)
        n_chunks += len(chunks)
        retriever = make_retriever(chunks)

        for query in meeting["queries"]:
            top = retriever.search(query["question"], k=k)
            scores.append(score_one(retrieved_turns(top), qmsum.gold_turns(query)))

    return scores, n_chunks


def main() -> int:
    """COMMAND LINE ARGUMENTS:
    --split: default="val",
    --retriever: bm25 or dense, default="bm25"
    --embedder: bge-m3 or gemini (dense only), default="bge-m3"
    --k: chunks retrieved per question, default=5
    --max-words: chunk size, default=250
    """
    parser = argparse.ArgumentParser(description="Score a retriever on QMSum.")
    parser.add_argument("--split", default="val", choices=["val", "test", "train"])
    parser.add_argument("--retriever", default="bm25", choices=["bm25", "dense"])
    parser.add_argument("--embedder", default="bge-m3", choices=["bge-m3", "gemini"])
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

    make_retriever = make_retriever_factory(args.retriever, meetings, args.max_words, args.embedder)
    scores, n_chunks = evaluate(meetings, args.k, args.max_words, make_retriever)
    label = args.retriever if args.retriever == "bm25" else f"dense ({args.embedder})"
    print(f"retriever={label}  max_words={args.max_words}  chunks={n_chunks}\n")
    print(format_report(aggregate(scores, k=args.k)))
    print(f"\n  took {time.perf_counter() - started:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
