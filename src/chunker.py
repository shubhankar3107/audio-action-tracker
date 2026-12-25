"""Deterministic overlapping word-based transcript chunker."""

from __future__ import annotations


def chunk_transcript(text: str, max_words: int = 3000, overlap_words: int = 150) -> list[str]:
    words = text.split()
    if not words:
        return []
    if len(words) <= max_words:
        return [" ".join(words)]
    if overlap_words >= max_words:
        raise ValueError("overlap_words must be smaller than max_words")

    chunks: list[str] = []
    step = max_words - overlap_words
    start = 0
    while start < len(words):
        end = min(len(words), start + max_words)
        chunks.append(" ".join(words[start:end]))
        if end == len(words):
            break
        start += step
    return chunks
