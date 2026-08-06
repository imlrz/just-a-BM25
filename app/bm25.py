"""A small, dependency-free BM25 implementation."""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Sequence


_TOKEN_PATTERN = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+|[^\W_]+", re.UNICODE)
_CJK_PATTERN = re.compile(r"^[\u3400-\u4dbf\u4e00-\u9fff]+$")


def tokenize(text: str) -> list[str]:
    """Tokenize Latin text by words and CJK text by characters and bigrams."""
    tokens: list[str] = []
    for match in _TOKEN_PATTERN.finditer(text.lower()):
        value = match.group(0)
        if _CJK_PATTERN.fullmatch(value):
            chars = list(value)
            tokens.extend(chars)
            tokens.extend("".join(chars[index : index + 2]) for index in range(len(chars) - 1))
        else:
            tokens.append(value)
    return tokens


def score_documents(
    query: str,
    documents: Sequence[str],
    *,
    k1: float = 1.5,
    b: float = 0.75,
) -> list[float]:
    """Return BM25 scores in the same order as ``documents``."""
    if not documents:
        return []

    query_terms = Counter(tokenize(query))
    if not query_terms:
        return [0.0] * len(documents)

    tokenized_documents = [tokenize(document) for document in documents]
    lengths = [len(tokens) for tokens in tokenized_documents]
    average_length = sum(lengths) / len(lengths) or 1.0
    term_frequencies = [Counter(tokens) for tokens in tokenized_documents]

    document_frequencies: Counter[str] = Counter()
    for frequencies in term_frequencies:
        document_frequencies.update(frequencies.keys())

    document_count = len(documents)
    scores: list[float] = []
    for frequencies, length in zip(term_frequencies, lengths, strict=True):
        score = 0.0
        length_normalization = k1 * (1 - b + b * length / average_length)
        for term, query_frequency in query_terms.items():
            frequency = frequencies.get(term, 0)
            if frequency == 0:
                continue
            document_frequency = document_frequencies[term]
            inverse_document_frequency = math.log(
                1 + (document_count - document_frequency + 0.5) / (document_frequency + 0.5)
            )
            score += query_frequency * inverse_document_frequency * (
                frequency * (k1 + 1) / (frequency + length_normalization)
            )
        scores.append(score)
    return scores
