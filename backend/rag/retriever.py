"""RAG retrieval and answer generation."""
import os
import time
from typing import Any

from reranker.reranker import apply_reranking
from rag.prompt_templates import build_user_prompt, get_system_prompt


def build_context(chunks: list[dict[str, Any]]) -> str:
    parts = []
    for i, chunk in enumerate(chunks, 1):
        source = chunk["source"]
        page = f", page {chunk['page']}" if chunk.get("page") else ""
        score = f" [relevance: {chunk.get('score', 0):.2f}]"
        parts.append(f"[Source {i}: {source}{page}{score}]\n{chunk['text']}")
    return "\n\n---\n\n".join(parts)


def answer_with_anthropic(
    question: str,
    chunks: list[dict[str, Any]],
    template: str = "default",
    language: str = "en",
    rerank: bool = True,
) -> tuple[str, str, list[dict[str, Any]]]:
    import anthropic
    from config import get_settings

    settings = get_settings()
    if rerank:
        chunks = apply_reranking(question, chunks, strategies=["keyword", "position"])

    client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
    context = build_context(chunks)
    system = get_system_prompt(template)
    user = build_user_prompt(question, context, language)

    response = client.messages.create(
        model=settings.rag_model,
        max_tokens=1024,
        messages=[{"role": "user", "content": user}],
        system=system,
    )
    return response.content[0].text, settings.rag_model, chunks


def answer_local(
    question: str,
    chunks: list[dict[str, Any]],
    rerank: bool = True,
) -> tuple[str, str, list[dict[str, Any]]]:
    if not chunks:
        return "No relevant documents found.", "local", []
    if rerank:
        chunks = apply_reranking(question, chunks, strategies=["keyword", "position"])
    top = chunks[0]
    answer = (
        f"Most relevant passage from '{top['source']}' "
        f"(page {top.get('page', '?')}, relevance: {top.get('score', 0):.2f}):\n\n"
        f"{top['text'][:800]}"
    )
    return answer, "local-retrieval", chunks


def run_rag(
    question: str,
    chunks: list[dict[str, Any]],
    template: str = "default",
    language: str = "en",
    rerank: bool = True,
) -> dict[str, Any]:
    t0 = time.monotonic()
    has_anthropic = bool(os.environ.get("ANTHROPIC_API_KEY"))

    if has_anthropic:
        try:
            answer, model, ranked_chunks = answer_with_anthropic(
                question, chunks, template, language, rerank
            )
        except Exception as exc:
            answer, model, ranked_chunks = answer_local(question, chunks, rerank)
            model = f"local-fallback ({type(exc).__name__})"
    else:
        answer, model, ranked_chunks = answer_local(question, chunks, rerank)

    elapsed = round((time.monotonic() - t0) * 1000, 2)
    return {
        "answer": answer,
        "model_used": model,
        "chunks": ranked_chunks,
        "processing_time_ms": elapsed,
    }
