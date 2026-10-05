"""
Conducts dense search using DenseRetriever class

Embeds and caches vectors used during evaluation to prevent repeated and unnecessary 
embeddings, improves speed of evaluation processes  too.

"""

import hashlib
import math
import sqlite3
import time
from array import array
from collections import deque
from pathlib import Path

# evaluation cache stays in eval/data (gitignored); the running service will store vectors in pgvector
CACHE_PATH = Path(__file__).resolve().parents[2] / "eval" / "data" / "embeddings.sqlite"
ENV_PATH = Path(__file__).resolve().parents[3] / ".env"

BGE_MODEL = "BAAI/bge-m3"
BGE_DIMENSIONS = 1024

GEMINI_MODEL = "gemini-embedding-001"
GEMINI_DIMENSIONS = 1536
GEMINI_BATCH_SIZE = 100
GEMINI_TEXTS_PER_MINUTE = 100
GEMINI_TOKENS_PER_MINUTE = 25_000
TOKENS_PER_WORD = 1.25
WINDOW_SECONDS = 60
SERVER_ERRORS = {500, 502, 503, 504}

# OpenAI's two embedding models and the vector length each returns
OPENAI_MODELS = {"openai-large": ("text-embedding-3-large", 3072),
                 "openai-small": ("text-embedding-3-small", 1536)}
OPENAI_BATCH_SIZE = 64


def normalize(vector: list[float]) -> list[float]:
    """euclidean length used for normalisation of values in input vector. Outputs 
    normalised vector with length 1
    """
    length = math.sqrt(sum([i**2 for i in vector]))
    if length == 0: 
        return vector
    return [i/length for i in vector]


class _CachedEmbedder:
    """Parent class for GeminiEmbedder and BGEEmbedder. Handles caching, batching and 
    read/write onto database.
    """

    def __init__(self, model: str, dimensions: int, cache_path: Path | None, verbose: bool) -> None:
        # Opens sqlite db file "eval/data/embeddings.sqlite", where the vectors are saved.
        # cache_path=None turns caching off: the service stores its vectors in pgvector instead.
        self.model = model
        self.dimensions = dimensions
        self.verbose = verbose
        self.calls = 0

        self._db = None
        if cache_path is not None:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            self._db = sqlite3.connect(cache_path)
            self._db.execute(
                "CREATE TABLE IF NOT EXISTS vectors (key TEXT PRIMARY KEY, vector BLOB NOT NULL)"
            )

    def embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        """looks up which text already have vectors saved,
        only send the ones that arent already saved for embedding.
        Save these newly embedded vectors thereafter.
        RETURN embeddings in the same order given in the input, empty texts are embedded
        as all zeros.
        """
        keys = [self._key(text, task_type) for text in texts]
        found = self._load(keys)

        missing = [
            (key, text)
            for key, text in dict(zip(keys, texts)).items()
            if key not in found and text.strip()
        ]
        if missing:
            self._log(f"{self.model} {task_type}: {len(found)} cached, embedding {len(missing)} new")

        done = 0
        for batch in self._batches(missing):
            self.calls += 1
            vectors = self._encode([text for _, text in batch], task_type)
            if any(len(v) != self.dimensions for v in vectors):
                raise ValueError(f"{self.model} returned vectors not of length {self.dimensions}")
            self._store([key for key, _ in batch], vectors)
            found.update({key: vec for (key, _), vec in zip(batch, vectors)})
            done += len(batch)
            self._log(f"  embedded {done}/{len(missing)}")

        zero = [0.0] * self.dimensions
        return [found.get(key, zero) for key in keys]

    def _batches(self, items: list[tuple[str, str]]):
        """Input: texts that are not embedded in cache yet.
        Groups and returns them in batches of 256.
        """
        for start in range(0, len(items), 256):
            yield items[start : start + 256]

    def _encode(self, texts: list[str], task_type: str) -> list[list[float]]:
        # virtual function that child classes will override. 
        raise NotImplementedError

    def _log(self, message: str) -> None:
        """just a printer, prints progress if verbose=True
        """
        if self.verbose:
            print(message, flush=True)

    def _key(self, text: str, task_type: str) -> str:
        """creates unique cache KEY (SHA-256 hash) from model, dimensions, task_type, 
        and text. 

        changing any one will give a different output, so vectors created by 
        Gemini and BGE will never have the same key even if text is the same,
        this prevents overwriting of any cached vectors.
        """
        raw = f"{self.model}|{self.dimensions}|{task_type}|{text}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _load(self, keys: list[str]) -> dict[str, list[float]]:
        """read vectors from the database.
        """
        found = {}
        if self._db is None:
            return found
        unique = list(dict.fromkeys(keys))
        for start in range(0, len(unique), 900):
            part = unique[start : start + 900]
            placeholders = ",".join("?" * len(part))
            rows = self._db.execute(
                f"SELECT key, vector FROM vectors WHERE key IN ({placeholders})", part
            )
            for key, blob in rows:
                found[key] = array("f", blob).tolist()
        return found

    def _store(self, keys: list[str], vectors: list[list[float]]) -> None:
        """store vectors to the database.
        """
        if self._db is None:
            return
        self._db.executemany(
            "INSERT OR REPLACE INTO vectors (key, vector) VALUES (?, ?)",
            [(key, array("f", vec).tobytes()) for key, vec in zip(keys, vectors)],
        )
        self._db.commit()


class BGEEmbedder(_CachedEmbedder):
    """Local embedder because Gemini embedder has rate limits (1000-texts-per-day...)
    benchmarks put Gemini SLIGHTLY ahead.
    """

    def __init__(self, model: str = BGE_MODEL, batch_size: int = 16,
                 cache_path: Path | None = CACHE_PATH, verbose: bool = False) -> None:
        """loads BGE-M3 embedder using cuda if available else cpu.
        """
        import torch
        from sentence_transformers import SentenceTransformer

        super().__init__(model, BGE_DIMENSIONS, cache_path, verbose)
        device = "cuda" if torch.cuda.is_available() else "cpu"
        self._log(f"loading {model} on {device}")
        self._model = SentenceTransformer(model, device=device)
        self.batch_size = batch_size

    def _encode(self, texts: list[str], task_type: str) -> list[list[float]]:
        """converts list of texts into list of vectors and outputs them. 
        No rate limit, no internet required, ran locally.
        """
        vectors = self._model.encode(
            texts, batch_size=self.batch_size, convert_to_numpy=True, show_progress_bar=False
        )
        return [v.tolist() for v in vectors]


class GeminiEmbedder(_CachedEmbedder):
    """Embedder with rate limits, used for performance comparison.
    """

    def __init__(self, model: str = GEMINI_MODEL, dimensions: int = GEMINI_DIMENSIONS,
                 cache_path: Path = CACHE_PATH, texts_per_minute: int = GEMINI_TEXTS_PER_MINUTE,
                 tokens_per_minute: int = GEMINI_TOKENS_PER_MINUTE, verbose: bool = False) -> None:
        """Reads API key from .env and connect to google servers
        """
        from dotenv import load_dotenv
        from google import genai

        super().__init__(model, dimensions, cache_path, verbose)
        load_dotenv(ENV_PATH)
        self.texts_per_minute = texts_per_minute
        self.tokens_per_minute = tokens_per_minute
        self._client = genai.Client()
        self._sent: deque[tuple[float, int, int]] = deque()

    def _batches(self, items: list[tuple[str, str]]): 
        """Overrides parent class's _batches() function, groups 100 texts instead of 256.
        and 25k estimated tokens, folowing free tier's limts
        """
        max_texts = min(GEMINI_BATCH_SIZE, self.texts_per_minute)
        batch, batch_tokens = [], 0
        for key, text in items:
            tokens = self._estimate_tokens(text)
            if batch and (len(batch) >= max_texts or batch_tokens + tokens > self.tokens_per_minute):
                yield batch
                batch, batch_tokens = [], 0
            batch.append((key, text))
            batch_tokens += tokens
        if batch:
            yield batch

    @staticmethod
    def _estimate_tokens(text: str) -> int: 
        """Estimates how many tokens a text converts to, scaled by 1.25 so we are 
        more likely to  overestimate than underestimate.
        """
        return max(1, math.ceil(len(text.split()) * TOKENS_PER_WORD))

    def _wait_for_capacity(self, n_texts: int, n_tokens: int) -> None:
        """know how many TEXTS and TOKENS were sent and consumed in the last 60 seconds
        and pauses if the next batch would exceed.
        """
        while True:
            now = time.monotonic()
            while self._sent and now - self._sent[0][0] >= WINDOW_SECONDS:
                self._sent.popleft()
            used_texts = sum(n for _, n, _ in self._sent)
            used_tokens = sum(t for _, _, t in self._sent)
            if (used_texts + n_texts <= self.texts_per_minute
                    and used_tokens + n_tokens <= self.tokens_per_minute):
                return
            wait = WINDOW_SECONDS - (now - self._sent[0][0]) + 0.5
            self._log(f"  rate limit: waiting {wait:.0f}s")
            time.sleep(wait)

    def _encode(self, texts: list[str], task_type: str) -> list[list[float]]:
        """Calls gemini embedder API, wait and retry on errors relating to rate limits,
        if daily quota used, stops and outputs a message to user.
        """
        from google.genai import errors, types

        config = types.EmbedContentConfig(task_type=task_type, output_dimensionality=self.dimensions)
        n_tokens = sum(self._estimate_tokens(t) for t in texts)

        for attempt in range(4):
            self._wait_for_capacity(len(texts), n_tokens)
            self._sent.append((time.monotonic(), len(texts), n_tokens))
            try:
                result = self._client.models.embed_content(
                    model=self.model, contents=texts, config=config
                )
                return [e.values for e in result.embeddings]
            except errors.APIError as exc:
                code = getattr(exc, "code", None)
                if "PerDay" in str(exc):
                    raise RuntimeError(
                        "Gemini free-tier daily embedding quota (1,000 texts) is used up. "
                        "Use --embedder bge-m3 or try again tomorrow."
                    ) from exc
                if code == 429 and attempt < 3:
                    self._log(f"  429 despite pacing, waiting {WINDOW_SECONDS}s")
                    time.sleep(WINDOW_SECONDS + 1)
                elif code in SERVER_ERRORS and attempt < 3:
                    time.sleep(2**attempt)
                else:
                    raise
        raise RuntimeError("unreachable")


class OpenAIEmbedder(_CachedEmbedder):
    """Paid embeddings from OpenAI, as a comparison arm against the free local BGE-M3.

    Not used by the service. tokens_used counts what was actually sent (cached texts cost
    nothing), so a run can report what it cost.
    """

    def __init__(self, name: str = "openai-large", cache_path: Path = CACHE_PATH,
                 verbose: bool = False) -> None:
        """Reads OPENAI_API_KEY from the environment or the repo-root .env."""
        from dotenv import load_dotenv
        from openai import OpenAI

        model, dimensions = OPENAI_MODELS[name]
        super().__init__(model, dimensions, cache_path, verbose)
        load_dotenv(ENV_PATH)
        self._client = OpenAI()
        self.tokens_used = 0

    def _batches(self, items: list[tuple[str, str]]):
        """Overrides the parent's batches of 256: a request has a token limit too."""
        for start in range(0, len(items), OPENAI_BATCH_SIZE):
            yield items[start : start + OPENAI_BATCH_SIZE]

    def _encode(self, texts: list[str], task_type: str) -> list[list[float]]:
        """One request per batch. task_type is ignored: OpenAI embeds questions and
        passages the same way."""
        result = self._client.embeddings.create(model=self.model, input=texts)
        self.tokens_used += result.usage.total_tokens
        return [item.embedding for item in result.data]


def make_embedder(name: str, verbose: bool = False) -> _CachedEmbedder:
    """CLI argument decides which is called and initialised.
    """
    if name == "bge-m3":
        return BGEEmbedder(verbose=verbose)
    if name == "gemini":
        return GeminiEmbedder(verbose=verbose)
    if name in OPENAI_MODELS:
        return OpenAIEmbedder(name, verbose=verbose)
    raise ValueError(f"unknown embedder {name!r}")


class DenseRetriever:
    """Ranks a single meeting's chunks against the question asked, uses cosine similarity.
    vectors are normalized (length == 1).
    """

    def __init__(self, chunks: list[dict], embedder) -> None:
        """embeds and normalises every chunk of a SINGLE MEETING.
        """
        self.chunks = chunks
        self._embedder = embedder
        raw = embedder.embed([c["content"] for c in chunks], task_type="RETRIEVAL_DOCUMENT")
        self.vectors = [normalize(v) for v in raw]

    def _embed_question(self, question: str) -> list[float]:
        """embed and normalises a QUESTION.
        """
        return normalize(self._embedder.embed([question], task_type="RETRIEVAL_QUERY")[0])

    def search(self, question: str, k: int = 5) -> list[dict]:
        """scores every chunk against the question, returns top k scoring chunks.

        returns [] for empty meeting.
        """
        if not self.chunks or k <= 0:
            return []

        scores = self.score_chunks(question)
        best = sorted(range(len(scores)), key=scores.__getitem__, reverse=True)[:k]
        return [self.chunks[i] for i in best]

    def score_chunks(self, question: str) -> list[float]:
        """returns one score per chunk, in chunk order.
        """
        if not self.chunks:
            return []
        question_vec = self._embed_question(question)
        return [sum(q * c for q, c in zip(question_vec, vec)) for vec in self.vectors]


class _FakeEmbedder:
    """SOLELY for TESTING purposes, pay no attention to this!
    """
    WORDS = ["budget", "vendor", "lunch"]

    def __init__(self) -> None:
        self.dimensions = len(self.WORDS) + 1

    def embed(self, texts: list[str], task_type: str) -> list[list[float]]:
        return [
            [float(t.lower().count(w)) for w in self.WORDS] + [0.01] if t.strip()
            else [0.0] * self.dimensions
            for t in texts
        ]


def self_check() -> None:
    """test against fake chunk data.
    """
    got = normalize([3.0, 4.0])
    assert abs(got[0] - 0.6) < 1e-9 and abs(got[1] - 0.8) < 1e-9, f"normalize([3,4]) gave {got}"

    got = normalize([0.3, -1.2, 5.0, 0.7])
    length = math.sqrt(sum(x * x for x in got))
    assert abs(length - 1.0) < 1e-9, f"normalised length is {length}, want 1.0"

    assert normalize([0.0, 0.0]) == [0.0, 0.0], "zero vector should come back unchanged"

    chunks = [
        {"turn_start": 0, "turn_end": 3, "content": "Let's break for lunch."},
        {"turn_start": 4, "turn_end": 9, "content": "The budget is over, budget needs a cut."},
        {"turn_start": 10, "turn_end": 12, "content": "Vendor B quoted a lower price."},
        {"turn_start": 13, "turn_end": 13, "content": ""},
    ]
    retriever = DenseRetriever(chunks, _FakeEmbedder())

    top = retriever.search("what happened with the budget", k=2)
    assert len(top) == 2, f"asked for 2 chunks, got {len(top)}"
    assert top[0]["turn_start"] == 4, "budget chunk should rank first"

    top = retriever.search("which vendor", k=1)
    assert top[0]["turn_start"] == 10, "vendor chunk should rank first"

    assert len(retriever.search("budget", k=10)) == len(chunks), "k larger than chunks"

    print("normalize and DenseRetriever.search passed all checks")


if __name__ == "__main__":
    self_check()
