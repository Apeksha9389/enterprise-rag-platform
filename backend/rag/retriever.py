import os
from typing import Any


def build_context(chunks: list[dict[str, Any]]) -> str:
    parts = []
    for i, chunk in enumerate(chunks, 1):
        source = chunk["source"]
        page = f", page {chunk['page']}" if chunk.get("page") else ""
        parts.append(f"[Source {i}: {source}{page}]\n{chunk['text']}")
    return "\n\n---\n\n".join(parts)


def answer_with_anthropic(question: str, chunks: list[dict[str, Any]]) -> tuple[str, str]:
    import anthropic

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    context = build_context(chunks)

    system = (
        "You are a precise document assistant. Answer questions using ONLY the provided context. "
        "If the answer isn't in the context, say so. Be concise and cite your sources."
    )
    user = (
        f"Context:\n{context}\n\n"
        f"Question: {question}\n\n"
        "Answer based on the context above. Mention which source(s) support your answer."
    )

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1024,
        messages=[{"role": "user", "content": user}],
        system=system,
    )
    return response.content[0].text, "claude-sonnet-4-6"


def answer_local(question: str, chunks: list[dict[str, Any]]) -> tuple[str, str]:
    if not chunks:
        return "No relevant documents found in the knowledge base.", "local"
    top = chunks[0]
    answer = (
        f"Based on '{top['source']}' (relevance: {top['score']:.2f}):\n\n"
        f"{top['text'][:600]}..."
    )
    return answer, "local-retrieval"
