"""Since BM25 Retriever scores exact matches higher, while dense retriever scores 
according to semantic similarity, hybrid combines the two and pool their rankings.

Chunks that are found by both retriever will naturally have higher contributions to
pooled score.
"""

from baseline import BM25Retriever
from dense import DenseRetriever


def _check_lists(score_lists: list[list[float]], weights: list[float]) -> int:
    if len(weights) != len(score_lists):
        raise ValueError(f"got {len(weights)} weights for {len(score_lists)} score lists")
    n_chunks = len(score_lists[0]) if score_lists else 0
    if any(len(scores) != n_chunks for scores in score_lists):
        raise ValueError("every score list must cover the same chunks")
    return n_chunks


def reciprocal_rank_fusion(score_lists: list[list[float]], rrf_k: int = 60,
                           weights: list[float] | None = None) -> list[float]:
    """fuse the ranks of every retriever's rankings in score_lists. 
    """
    if weights is None:
        weights = [1.0] * len(score_lists)
    fused = [0.0] * _check_lists(score_lists, weights)

    for scores, weight in zip(score_lists, weights):
        ranked = sorted(
            (i for i, score in enumerate(scores) if score != 0),
            key=scores.__getitem__,
            reverse=True,
        )
        for rank, i in enumerate(ranked, start=1):
            fused[i] += weight / (rrf_k + rank)

    return fused


def weighted_score_fusion(score_lists: list[list[float]], weights: list[float]) -> list[float]:
    """scale each retriever's scores to 0-1, then combine after scaling by weight.
    """
    fused = [0.0] * _check_lists(score_lists, weights)

    for scores, weight in zip(score_lists, weights):
        if not scores:
            continue
        low, high = min(scores), max(scores)
        if high == low:
            continue
        span = high - low
        for i, score in enumerate(scores):
            fused[i] += weight * (score - low) / span

    return fused


class HybridRetriever:
    """Runs both BM25 and dense retrievers and merges their rankings. 
    Chunks that are found by both retriever will have more contribution and hence score.

    Main idea: Fewer misses because they cover each other's blindspots.
    """

    def __init__(self, chunks: list[dict], embedder, fusion: str = "rrf",
                 dense_weight: float = 0.5, rrf_k: int = 60) -> None:
        """Initialises BM25 and dense retrievers. 
        """
        if fusion not in ("rrf", "weighted"):
            raise ValueError(f"unknown fusion {fusion!r}")
        if not 0.0 <= dense_weight <= 1.0:
            raise ValueError("dense_weight must be between 0 and 1")
        self.chunks = chunks
        self.fusion = fusion
        self.dense_weight = dense_weight
        self.rrf_k = rrf_k
        self._bm25 = BM25Retriever(chunks)
        self._dense = DenseRetriever(chunks, embedder)

    def search(self, question: str, k: int = 5) -> list[dict]:
        """gets fused ranks using either reciprocal_rank_fusion() or weighted_score_fusion()
        depending on whether fusion setting is 'rrf' or 'weighted'.

        Returns best k chunks in order of fused ranks.
        """
        if not self.chunks or k <= 0:
            return []

        lexical = self._bm25.score_chunks(question)
        semantic = self._dense.score_chunks(question)
        w = self.dense_weight

        if self.fusion == "rrf":
            fused = reciprocal_rank_fusion(
                [lexical, semantic], rrf_k=self.rrf_k, weights=[2 * (1 - w), 2 * w]
            )
        else:
            fused = weighted_score_fusion([lexical, semantic], [1 - w, w])

        best = sorted(range(len(fused)), key=fused.__getitem__, reverse=True)[:k]
        return [self.chunks[i] for i in best]


def _close(got: list[float], want: list[float], label: str) -> None:
    assert len(got) == len(want), f"{label}: got {len(got)} scores, want {len(want)}"
    for i, (g, w) in enumerate(zip(got, want)):
        assert abs(g - w) < 1e-12, f"{label} chunk {i}: got {g}, want {w}"


def self_check() -> None:
    """mock dataset for testing purposes.
    """
    from dense import _FakeEmbedder

    bm25 = [3.0, 0.0, 1.0]
    dense = [0.2, 0.9, 0.5]

    # --- reciprocal_rank_fusion ---
    # bm25 ranks:  chunk0=1, chunk2=2, chunk1 skipped (score 0)
    # dense ranks: chunk1=1, chunk2=2, chunk0=3
    got = reciprocal_rank_fusion([bm25, dense], rrf_k=60)
    _close(got, [1 / 61 + 1 / 63, 1 / 61, 1 / 62 + 1 / 62], "rrf")
    assert got[0] > got[2] > got[1], "rrf order should be chunk0, chunk2, chunk1"

    assert reciprocal_rank_fusion([[0.0, 0.0]], rrf_k=60) == [0.0, 0.0], "all-zero list adds nothing"

    # equal weights of 1.0 reproduce plain RRF; weight 0 silences a list
    _close(reciprocal_rank_fusion([bm25, dense], weights=[1.0, 1.0]),
           reciprocal_rank_fusion([bm25, dense]), "rrf weights [1, 1]")
    _close(reciprocal_rank_fusion([bm25, dense], weights=[0.0, 1.0]),
           [1 / 63, 1 / 61, 1 / 62], "rrf dense only")

    # ties keep meeting order (stable sort): chunk0 ranks ahead of chunk1
    _close(reciprocal_rank_fusion([[1.0, 1.0, 0.5]]), [1 / 61, 1 / 62, 1 / 63], "rrf ties")

    for bad in (lambda: reciprocal_rank_fusion([bm25, [0.1, 0.2]]),
                lambda: reciprocal_rank_fusion([bm25, dense], weights=[1.0])):
        try:
            bad()
        except ValueError:
            pass
        else:
            raise AssertionError("mismatched lengths or weights should raise ValueError")

    # --- weighted_score_fusion ---
    # normalised bm25:  [1, 0, 1/3]      normalised dense: [0, 1, 3/7]
    _close(weighted_score_fusion([bm25, dense], [0.25, 0.75]),
           [0.25, 0.75, 0.25 / 3 + 0.75 * 3 / 7], "weighted")
    _close(weighted_score_fusion([[2.0, 2.0, 2.0], dense], [0.5, 0.5]),
           [0.0, 0.5, 0.5 * 3 / 7], "weighted, constant list")
    try:
        weighted_score_fusion([bm25, dense], [1.0])
    except ValueError:
        pass
    else:
        raise AssertionError("mismatched weights should raise ValueError")

    # --- HybridRetriever end to end ---
    chunks = [
        {"turn_start": 0, "turn_end": 3, "content": "Let's break for lunch."},
        {"turn_start": 4, "turn_end": 9, "content": "The budget is over, budget needs a cut."},
        {"turn_start": 10, "turn_end": 12, "content": "Vendor B quoted a lower price."},
    ]
    for fusion in ("rrf", "weighted"):
        retriever = HybridRetriever(chunks, _FakeEmbedder(), fusion=fusion)
        top = retriever.search("what happened with the budget", k=2)
        assert len(top) == 2, f"{fusion}: asked for 2 chunks, got {len(top)}"
        assert top[0]["turn_start"] == 4, f"{fusion}: budget chunk should rank first"
    assert HybridRetriever([], _FakeEmbedder()).search("budget") == [], "empty meeting"

    print("reciprocal_rank_fusion, weighted_score_fusion and HybridRetriever passed all checks")


if __name__ == "__main__":
    self_check()
