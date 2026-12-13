from typing import Any


def chunk_text(
    pages: list[dict[str, Any]],
    chunk_size: int = 500,
    overlap: int = 50,
) -> list[dict[str, Any]]:
    """Split page texts into overlapping chunks."""
    chunks = []
    for page_data in pages:
        text = page_data["text"]
        words = text.split()
        start = 0
        while start < len(words):
            end = min(start + chunk_size, len(words))
            chunk = " ".join(words[start:end])
            chunks.append({
                "text": chunk,
                "page": page_data["page"],
                "source": page_data["source"],
            })
            if end == len(words):
                break
            start += chunk_size - overlap
    return chunks
