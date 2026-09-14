"""Uses chunks from chunking.py to find those that matches a specific topic.

Baseline: this is just naive word matching, if query mentions "supplier" and meeting uses
    the word "vendor" instead, nothing will be found. Embeddings will match meaning, 
    while this is just the baseline score to beat.
"""

import math
import re
from collections import Counter

TOKEN_PATTERN = re.compile(r"[a-z0-9']+")

# these are standard default values that are commonly used in search engines, can tweak 
# if required
K1 = 1.5
B = 0.75


def tokenize(text: str) -> list[str]:
    """converts sentence from string format into lowercase individual words
    returns a list of strings  

    this is to enable comparison of words used in a query, to words used in chunks.
    """
    return TOKEN_PATTERN.findall(text.lower())


class BM25Retriever:
    """will be set up once per meeting and computes the following:
        - how often each word appears in each chunk
        - the length of each chunk 
        - how rare each word is across the ENTIRE meeting

    Rarity matters  because rare words like "agenda" tells us alot more than common words 
    like "the" or "is" 
    """

    def __init__(self, chunks: list[dict]) -> None:
        """.chunks are the chunks formed from a meeting transcript
            .term_counts contains a list of Counter objects for each chunk that counts 
                number of times a term appears in that chunk.
            .lengths contains list of the number of words (including repeats) in each chunk
            .avg_length is as the name suggests .. average total word count across chunks
        """
        self.chunks = chunks
        self.term_counts = [Counter(tokenize(c["content"])) for c in chunks]
        self.lengths = [sum(tc.values()) for tc in self.term_counts]
        self.avg_length = (sum(self.lengths) / len(self.lengths)) if self.lengths else 0.0

        doc_freq: Counter[str] = Counter()
        for tc in self.term_counts:
            doc_freq.update(tc.keys())

        n_docs = len(chunks)
        self.idf = { # Rarity score
            term: math.log(1 + (n_docs - count + 0.5) / (count + 0.5))
            for term, count in doc_freq.items()
        }

    def search(self, question: str, k: int = 5) -> list[dict]:
        """takes in a question sentence as one singular string, and optional integer k

        a chunk's score is calculated as such:
            - for each word in the question, we calculate a score with reference to the chunk
            - sum these scores.

        formula used: rarity × tf·(K1+1) / (tf + K1·(1 − B + B·len/avg_len))

        intuition:  words that are rare (found in few chunks) count more
                    term frequency's impact plateaus 

        Returns a list of the top k chunks, by score. But chunks with score of 0 are dropped
        so  might return fewer than k chunks.
        """
        scores = self.score_chunks(question)
        ranked = sorted(
            (i for i, score in enumerate(scores) if score > 0),
            key=scores.__getitem__,
            reverse=True,
        )
        return [self.chunks[i] for i in ranked[:k]]

    def score_chunks(self, question: str) -> list[float]:
        """Returns one score per chunk, in chunk order.
        """
        terms = tokenize(question)

        scores = []
        for i, term_count in enumerate(self.term_counts):
            length_norm = K1 * (
                1 - B + B * (self.lengths[i] / self.avg_length if self.avg_length else 0)
            )
            scores.append(sum(
                self.idf.get(term, 0.0)
                * (term_count[term] * (K1 + 1))
                / (term_count[term] + length_norm)
                for term in terms
                if term in term_count
            ))
        return scores


def retrieved_turns(chunks: list[dict]) -> set[int]:
    """convert chunks back into turn numbers for metrics.py to evaluate against answer key
    """
    return {
        turn
        for chunk in chunks
        for turn in range(chunk["turn_start"], chunk["turn_end"] + 1)
    }
