"""Answer a set of questions with the service's own pipeline and save the answers, so that
judge.py can score them.

    python eval/answers.py --name mini-top25 --generator openai:gpt-5.4-mini --context top25
    python eval/answers.py --name mini-full  --generator openai:gpt-5.4-mini --context full
    python eval/answers.py --name kestrel-gemini --generator gemini:gemini-3.8-flash \
        --transcript path/to/kestrel-sync.docx --questions path/to/questions.json

--context decides what the model is shown:
    top5 .. top25   the best 5, 10, 20 or 25 chunks from the hybrid retriever (top25 is
                    what the service does)
    full            the whole transcript, with no retrieval at all

Retrieval is the evaluated HybridRetriever with the service's settings, the prompt and the
citation rules are the service's own (src/answering.py), so only the HTTP and database
layers are left out. Answers go to eval/data/answers/<name>.jsonl, one line per question.
A run that stops halfway continues where it left off: questions already in the file are
skipped, so nothing is paid for twice.
"""

import argparse
import json
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR))          # qmsum, costs
sys.path.insert(0, str(EVAL_DIR.parent))   # src

import qmsum
from costs import dollars
from src.answering import NOT_FOUND, answer_from_turns
from src.generation.llm import GeminiGenerator, GenerationError, OpenAIGenerator
from src.generation.prompt import REWRITE_INSTRUCTIONS, build_rewrite_prompt
from src.parsing.transcript import MAX_TURN_WORDS, parse_transcript
from src.retrieval.chunking import chunk_turns, retrieved_turns
from src.retrieval.dense import DenseRetriever, make_embedder
from src.retrieval.hybrid import HybridRetriever
from src.retrieval.search import DENSE_WEIGHT, RRF_K

ANSWERS_DIR = EVAL_DIR / "data" / "answers"
CONTEXTS = {"top5": 5, "top10": 10, "top20": 20, "top25": 25, "full": None}


def make_generator(spec: str):
    """ "openai:gpt-5.4-mini" or "gemini:gemini-3.8-flash" -> a generator with .generate()."""
    provider, _, model = spec.partition(":")
    if provider == "openai":
        return OpenAIGenerator(model, max_retries=5)
    if provider == "gemini":
        return GeminiGenerator(models=[model])
    raise ValueError(f"unknown generator {spec!r}")


def load_transcript(transcript: Path, questions: Path) -> list[dict]:
    """One meeting from an uploaded-style transcript file plus a questions file
    ([{question, expected, follows?}], as in the Kestrel test set)."""
    turns = parse_transcript(transcript.name, transcript.read_bytes())["turns"]
    queries = [
        {"id": q["id"], "question": q["question"], "gold_answer": q["expected"], "follows": q.get("follows")}
        for q in json.loads(questions.read_text(encoding="utf-8"))
    ]
    return [{"meeting_id": transcript.stem, "turns": turns, "queries": queries}]


def shown_turns(meeting: dict, retriever, question: str, k: int | None) -> tuple[list[dict], list[dict]]:
    """(turns the model will see, the chunks they came from). k=None shows the whole meeting."""
    if k is None:
        return meeting["turns"], []
    chunks = retriever.search(question, k=k)
    wanted = retrieved_turns(chunks)
    return [t for t in meeting["turns"] if t["index"] in wanted], chunks


def answer_one(task: dict, generator) -> dict:
    """The model call for one prepared question. Runs in a worker thread."""
    started = time.perf_counter()
    try:
        answer, citations = answer_from_turns(task["standalone_question"], task.pop("turns"), generator)
        error = None
    except GenerationError as failure:
        answer, citations, error = "", [], str(failure)

    by_index = task.pop("by_index")
    cited = [i for c in citations for i in range(c["turn_start"], c["turn_end"] + 1)]
    return {
        **task,
        "answer": answer,
        "abstained": answer == NOT_FOUND,
        "error": error,
        "citations": citations,
        "cited_text": [f"[{i}] {by_index[i]['speaker']}: {by_index[i]['content']}" for i in cited],
        "seconds": round(time.perf_counter() - started, 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Answer evaluation questions with the service pipeline.")
    parser.add_argument("--name", required=True, help="output file name, without .jsonl")
    parser.add_argument("--generator", required=True, help="openai:<model> or gemini:<model>")
    parser.add_argument("--context", default="top25", choices=list(CONTEXTS))
    parser.add_argument("--retriever", default="hybrid", choices=["hybrid", "dense"],
                        help="hybrid is what the service does")
    parser.add_argument("--embedder", default="bge-m3", choices=["bge-m3", "openai-large", "openai-small"])
    parser.add_argument("--split", default="val", choices=["val", "test", "train"])
    parser.add_argument("--transcript", type=Path, help="a transcript file instead of a QMSum split")
    parser.add_argument("--questions", type=Path, help="questions file that goes with --transcript")
    parser.add_argument("--limit", type=int, help="stop after this many questions (for a trial run)")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--budget", type=float, default=5.0, help="stop if the run passes this many dollars")
    args = parser.parse_args()

    meetings = (load_transcript(args.transcript, args.questions) if args.transcript
                else qmsum.load_split(args.split))
    k = CONTEXTS[args.context]
    generator = make_generator(args.generator)
    model = args.generator.partition(":")[2]
    embedder = make_embedder(args.embedder) if k is not None else None

    ANSWERS_DIR.mkdir(parents=True, exist_ok=True)
    out_path = ANSWERS_DIR / f"{args.name}.jsonl"
    done = set()
    if out_path.exists():
        done = {(row["meeting_id"], row["query_index"])
                for row in map(json.loads, out_path.read_text(encoding="utf-8").splitlines())
                if not row.get("error")}

    # 1. retrieval, one question after another: the embedding cache is not safe to share
    #    between threads, and a follow-up needs the answer to the question before it
    tasks, previous_answers, sequential = [], {}, []
    for meeting in meetings:
        chunks = chunk_turns(meeting["turns"], max_words=MAX_TURN_WORDS)
        retriever = None
        if k is not None and args.retriever == "dense":
            retriever = DenseRetriever(chunks, embedder)
        elif k is not None:
            retriever = HybridRetriever(chunks, embedder, fusion="rrf",
                                        dense_weight=DENSE_WEIGHT, rrf_k=RRF_K)
        by_index = {t["index"]: t for t in meeting["turns"]}
        for query_index, query in enumerate(meeting["queries"]):
            if args.limit and len(tasks) + len(sequential) >= args.limit:
                break
            if (meeting["meeting_id"], query_index) in done:
                continue
            task = {
                "meeting_id": meeting["meeting_id"], "query_index": query_index,
                "question": query["question"], "standalone_question": query["question"],
                "reference": query["gold_answer"], "gold_spans": query.get("gold_spans"),
                "generator": args.generator, "context": args.context,
                "retriever": f"{args.retriever}:{args.embedder}" if k is not None else None,
                "by_index": by_index,
            }
            if query.get("follows") or any(q.get("follows") for q in meeting["queries"]):
                sequential.append((task, meeting, retriever, query))
                continue
            turns, used = shown_turns(meeting, retriever, query["question"], k)
            task.update(turns=turns, n_turns_shown=len(turns),
                        retrieved=[{"turn_start": c["turn_start"], "turn_end": c["turn_end"]} for c in used])
            tasks.append(task)

    print(f"{out_path.name}: {len(done)} already answered, {len(tasks) + len(sequential)} to do "
          f"({args.generator}, {args.context})")
    lock = threading.Lock()
    rows = []

    def save(row: dict) -> None:
        with lock, out_path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
        rows.append(row)

    def spent() -> float:
        usage = getattr(generator, "usage", {"input_tokens": 0, "output_tokens": 0})
        return dollars(model, usage["input_tokens"], usage["output_tokens"])

    # 2a. a meeting with follow-up questions is answered in order, one at a time
    for task, meeting, retriever, query in sequential:
        if query.get("follows"):
            parent = next(q for q in meeting["queries"] if q["id"] == query["follows"])
            history = [{"role": "user", "content": parent["question"]},
                       {"role": "assistant", "content": previous_answers.get(parent["id"], "")}]
            task["standalone_question"] = generator.generate(
                REWRITE_INSTRUCTIONS, build_rewrite_prompt(query["question"], history))
        turns, used = shown_turns(meeting, retriever, task["standalone_question"], k)
        task.update(turns=turns, n_turns_shown=len(turns),
                    retrieved=[{"turn_start": c["turn_start"], "turn_end": c["turn_end"]} for c in used])
        row = answer_one(task, generator)
        previous_answers[query["id"]] = row["answer"]
        save(row)

    # 2b. everything else: the model calls run a few at a time
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(answer_one, task, generator) for task in tasks]
        for count, future in enumerate(as_completed(futures), start=1):
            save(future.result())
            if count % 25 == 0:
                print(f"  {count}/{len(futures)} answered, ${spent():.2f} so far", flush=True)
            if spent() > args.budget:
                print(f"  stopping: passed the ${args.budget:.2f} budget", flush=True)
                pool.shutdown(cancel_futures=True)
                break

    answered = [r for r in rows if not r["error"]]
    usage = getattr(generator, "usage", None)
    print(f"done: {len(answered)} answered, {sum(r['abstained'] for r in answered)} of them "
          f"'not found', {len(rows) - len(answered)} failed")
    if answered:
        seconds = sorted(r["seconds"] for r in answered)
        print(f"  seconds per question: median {seconds[len(seconds) // 2]}, max {seconds[-1]}")
        print(f"  turns shown per question: {sum(r['n_turns_shown'] for r in answered) / len(answered):.0f} on average")
    if usage:
        print(f"  {usage['calls']} calls, {usage['input_tokens']:,} tokens in, "
              f"{usage['output_tokens']:,} out: ${spent():.2f} at {model} prices")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
