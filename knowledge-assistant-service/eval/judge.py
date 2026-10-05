"""Have a model judge the answers that answers.py saved, and summarise the verdicts.

    python eval/judge.py mini-top5                      judge one run
    python eval/judge.py mini-top5 mini-top10           judge both, then compare them
    python eval/judge.py mini-top5 --summary            only print what is already judged

Each answer gets two verdicts:

    correctness   against the reference answer a person wrote for that question
                  correct / partial / incorrect
    support       reading only the turns the answer cites: do they back what it says?
                  full / partial / none

An answer of "not found" is not sent to the judge: it counts as "abstained". An answer
with no citations cannot be supported and counts as support "none".

The judge is a different model family from the one that runs the service (Gemini), so a
model is not marking its own work. It is still a model: read a sample of its reasons
before quoting a number. Verdicts go to eval/data/answers/<name>.judged.jsonl.
"""

import argparse
import json
import random
import sys
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR))
sys.path.insert(0, str(EVAL_DIR.parent))

from costs import dollars
from src.retrieval.dense import ENV_PATH

ANSWERS_DIR = EVAL_DIR / "data" / "answers"
# long enough for any honest citation list; a longer one is cut so one answer that cites
# half the meeting cannot run up the bill
MAX_CITED_WORDS = 1500
SCORE = {"correct": 1.0, "partial": 0.5, "incorrect": 0.0, "abstained": 0.0}
RESAMPLES = 10_000

INSTRUCTIONS = """You are grading an assistant that answers questions about a meeting.

You get the question, a reference answer written by a person who read the whole meeting, the assistant's answer, and the transcript turns the assistant cited.

Give two verdicts.

correctness, judged against the reference answer only:
- correct: the answer makes the same main point or points as the reference and contradicts none of it. It may be shorter, and it may add detail.
- partial: it gets some of the main points, or is right as far as it goes but leaves out something the question needs.
- incorrect: it contradicts the reference, or answers something else.

support, judged against the cited turns only (ignore the reference here):
- full: every factual statement in the answer is backed by the cited turns.
- partial: some statements are backed and some are not.
- none: the cited turns do not back the answer.

reason: one sentence saying what decided the two verdicts."""


class Verdict(BaseModel):
    correctness: Literal["correct", "partial", "incorrect"]
    support: Literal["full", "partial", "none"]
    reason: str


def load_rows(path: Path) -> list[dict]:
    """Rows of a .jsonl file; when a question appears twice (a retried failure) the last wins."""
    if not path.exists():
        return []
    rows = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if not row.get("error"):
            rows[(row["meeting_id"], row["query_index"])] = row
    return list(rows.values())


def judge_prompt(row: dict) -> str:
    cited, words = [], 0
    for line in row["cited_text"]:
        words += len(line.split())
        if words > MAX_CITED_WORDS:
            cited.append("(more cited turns were left out here)")
            break
        cited.append(line)
    return (f"Question: {row['question']}\n\n"
            f"Reference answer: {row['reference']}\n\n"
            f"Assistant's answer: {row['answer']}\n\n"
            "Cited turns:\n" + "\n".join(cited))


def judge_run(name: str, model: str, effort: str, workers: int, budget: float) -> None:
    """Judge every answer of one run that has no verdict yet."""
    from dotenv import load_dotenv
    from openai import OpenAI

    answers = load_rows(ANSWERS_DIR / f"{name}.jsonl")
    out_path = ANSWERS_DIR / f"{name}.judged.jsonl"
    done = {(r["meeting_id"], r["query_index"]) for r in load_rows(out_path)}
    todo = [r for r in answers if (r["meeting_id"], r["query_index"]) not in done]
    print(f"{name}: {len(answers)} answers, {len(done)} already judged, {len(todo)} to judge with {model}")

    load_dotenv(ENV_PATH)
    client = OpenAI(max_retries=5, timeout=180)
    usage = {"input_tokens": 0, "output_tokens": 0}
    lock = threading.Lock()

    def judge_one(row: dict) -> dict:
        base = {key: row[key] for key in ("meeting_id", "query_index", "question", "answer", "reference")}
        if row["abstained"]:
            return {**base, "correctness": "abstained", "support": "none", "reason": "said not found"}
        response = client.responses.parse(
            model=model, instructions=INSTRUCTIONS, input=judge_prompt(row),
            reasoning={"effort": effort}, text_format=Verdict,
        )
        with lock:
            usage["input_tokens"] += response.usage.input_tokens
            usage["output_tokens"] += response.usage.output_tokens
        verdict = response.output_parsed
        support = verdict.support if row["citations"] else "none"
        return {**base, "correctness": verdict.correctness, "support": support,
                "reason": verdict.reason, "judge": model}

    with ThreadPoolExecutor(max_workers=workers) as pool, \
            out_path.open("a", encoding="utf-8", newline="\n") as handle:
        futures = [pool.submit(judge_one, row) for row in todo]
        for count, future in enumerate(as_completed(futures), start=1):
            handle.write(json.dumps(future.result(), ensure_ascii=False) + "\n")
            handle.flush()
            spent = dollars(model, usage["input_tokens"], usage["output_tokens"])
            if count % 25 == 0:
                print(f"  {count}/{len(futures)} judged, ${spent:.2f} so far", flush=True)
            if spent > budget:
                print(f"  stopping: passed the ${budget:.2f} budget", flush=True)
                pool.shutdown(cancel_futures=True)
                break
    if todo:
        print(f"  {usage['input_tokens']:,} tokens in, {usage['output_tokens']:,} out: "
              f"${dollars(model, usage['input_tokens'], usage['output_tokens']):.2f} at {model} prices")


def summarise(name: str) -> dict:
    """Print and return the rates for one judged run."""
    rows = load_rows(ANSWERS_DIR / f"{name}.judged.jsonl")
    n = len(rows)
    answered = [r for r in rows if r["correctness"] != "abstained"]
    count = lambda key, value, group: sum(r[key] == value for r in group)
    summary = {
        "run": name, "questions": n, "answered": len(answered), "abstained": n - len(answered),
        "correct": count("correctness", "correct", rows),
        "partial": count("correctness", "partial", rows),
        "incorrect": count("correctness", "incorrect", rows),
        "support_full": count("support", "full", answered),
        "support_partial": count("support", "partial", answered),
        "support_none": count("support", "none", answered),
        "correct_and_fully_supported": sum(
            r["correctness"] == "correct" and r["support"] == "full" for r in rows),
    }
    if n:
        pct = lambda value, total: f"{value:>4} ({100 * value / total:.0f}%)" if total else "   0"
        print(f"\n{name}: {n} questions")
        print(f"  answered {pct(len(answered), n)}   said not found {pct(n - len(answered), n)}")
        print(f"  correctness, of all questions:  correct {pct(summary['correct'], n)}   "
              f"partial {pct(summary['partial'], n)}   incorrect {pct(summary['incorrect'], n)}")
        print(f"  support, of answered:           full {pct(summary['support_full'], len(answered))}   "
              f"partial {pct(summary['support_partial'], len(answered))}   "
              f"none {pct(summary['support_none'], len(answered))}")
        print(f"  correct and fully supported:    {pct(summary['correct_and_fully_supported'], n)}")
    return summary


def compare(name_a: str, name_b: str) -> None:
    """Difference in the correctness score (correct 1, partial 0.5, otherwise 0) between two
    runs over the questions both answered, with a 95% interval from re-drawing meetings."""
    a = {(r["meeting_id"], r["query_index"]): r for r in load_rows(ANSWERS_DIR / f"{name_a}.judged.jsonl")}
    b = {(r["meeting_id"], r["query_index"]): r for r in load_rows(ANSWERS_DIR / f"{name_b}.judged.jsonl")}
    by_meeting = {}
    for key in a.keys() & b.keys():
        by_meeting.setdefault(key[0], []).append(
            SCORE[b[key]["correctness"]] - SCORE[a[key]["correctness"]])
    if not by_meeting:
        return
    meetings = sorted(by_meeting)

    def mean(sample: list[str]) -> float:
        values = [d for m in sample for d in by_meeting[m]]
        return sum(values) / len(values)

    rng = random.Random(0)
    draws = sorted(mean(rng.choices(meetings, k=len(meetings))) for _ in range(RESAMPLES))
    low, high = draws[int(0.025 * RESAMPLES)], draws[int(0.975 * RESAMPLES) - 1]
    differences = [d for m in meetings for d in by_meeting[m]]
    verdict = "the data cannot tell them apart" if low <= 0 <= high else "interval excludes 0"
    print(f"\n{name_b} minus {name_a}, correctness score on {len(differences)} shared questions: "
          f"{mean(meetings):+.3f}  95% interval [{low:+.3f}, {high:+.3f}]  ({verdict}); "
          f"better on {sum(d > 0 for d in differences)}, worse on {sum(d < 0 for d in differences)}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Judge saved answers and summarise the verdicts.")
    parser.add_argument("runs", nargs="+", help="run names, as given to answers.py --name")
    parser.add_argument("--judge", default="gpt-5.4")
    parser.add_argument("--effort", default="low", choices=["low", "medium", "high"])
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--budget", type=float, default=5.0, help="stop a run past this many dollars")
    parser.add_argument("--summary", action="store_true", help="do not judge, only summarise")
    args = parser.parse_args()

    if not args.summary:
        for name in args.runs:
            judge_run(name, args.judge, args.effort, args.workers, args.budget)
    for name in args.runs:
        summarise(name)
    for name in args.runs[1:]:
        compare(args.runs[0], name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
