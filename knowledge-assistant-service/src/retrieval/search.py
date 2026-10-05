"""Find the chunks of one meeting that best match a question, using the vectors in Postgres.

This is the hybrid retriever from the QMSum evaluation (hybrid.py: BM25 and dense rankings
pooled with reciprocal rank fusion). The one difference is where the dense scores come
from: the evaluation embeds every chunk in memory, the service reads the vectors that
/index stored and lets pgvector compare them.

    dense    embedding <=> question_vector is pgvector's cosine distance, so
             1 - distance is the cosine similarity (1 = same meaning, 0 = unrelated)
    lexical  BM25 over the same chunks, for exact words such as names and numbers
    fusion   each list becomes a ranking and the two rankings are pooled
"""

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from .bm25 import BM25Retriever
from .dense import BGE_DIMENSIONS
from .hybrid import reciprocal_rank_fusion

# settings tuned on the QMSum val split (findings.md): 5 chunks per question, and the
# fusion with the highest hit rate there. DENSE_WEIGHT is dense's share of the fusion;
# 1.3 / 2.3 makes a dense rank count 1.3 times as much as a BM25 rank.
TOP_K = 5
RRF_K = 60
DENSE_WEIGHT = 1.3 / 2.3

# One row per chunk of the meeting, in transcript order, with its similarity to the question.
# WHERE meeting_id keeps the search inside one meeting, so text from another meeting can
# never be retrieved whatever the question says.
SIMILARITY_SQL = text("""
    SELECT id, turn_start, turn_end, content,
           1 - (embedding <=> :question_vector) AS similarity
    FROM chunks
    WHERE meeting_id = :meeting_id
    ORDER BY turn_start
""").bindparams(bindparam("question_vector", type_=VECTOR(BGE_DIMENSIONS)))


def search_chunks(session: Session, meeting_id: str, question: str,
                  question_vector: list[float], k: int = TOP_K) -> list[dict]:
    """Return the k best chunks of one meeting for a question, best first.

    question is the text (BM25 needs the words) and question_vector its embedding
    (pgvector needs the numbers). Each chunk is {id, turn_start, turn_end, content,
    similarity}. A meeting with no chunks gives [].
    """
    rows = session.execute(
        SIMILARITY_SQL, {"question_vector": question_vector, "meeting_id": meeting_id}
    )
    chunks = [dict(row) for row in rows.mappings()]
    if not chunks or k <= 0:
        return []

    semantic = [chunk["similarity"] for chunk in chunks]
    lexical = BM25Retriever(chunks).score_chunks(question)
    fused = reciprocal_rank_fusion(
        [lexical, semantic], rrf_k=RRF_K, weights=[2 * (1 - DENSE_WEIGHT), 2 * DENSE_WEIGHT]
    )

    best = sorted(range(len(fused)), key=fused.__getitem__, reverse=True)[:k]
    return [chunks[i] for i in best]
