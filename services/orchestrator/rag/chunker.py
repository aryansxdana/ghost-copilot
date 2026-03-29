"""
Text chunker for GhostCopilot RAG store.

Splits raw text into overlapping word-based segments suitable for embedding.
"""


def chunk_text(
    text: str,
    max_words: int = 200,
    overlap: int = 20,
    min_chars: int = 30,
) -> list[str]:
    """
    Split `text` into overlapping chunks of ~max_words words.

    Args:
        text:      Raw text (resume or JD).
        max_words: Maximum words per chunk.
        overlap:   Words shared between consecutive chunks (sliding window).
        min_chars: Discard chunks shorter than this (filters empty/tiny chunks).

    Returns:
        List of non-empty text strings.
    """
    if not text or not text.strip():
        return []

    words = text.split()
    if not words:
        return []

    chunks: list[str] = []
    start = 0

    while start < len(words):
        end = min(start + max_words, len(words))
        chunk = " ".join(words[start:end])
        if len(chunk.strip()) >= min_chars:
            chunks.append(chunk)
        if end == len(words):
            break
        start += max_words - overlap

    return chunks
