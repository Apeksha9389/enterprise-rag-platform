import os
import uuid
from typing import Any

import chromadb
from chromadb.config import Settings


_client: chromadb.ClientAPI | None = None


def get_client() -> chromadb.ClientAPI:
    global _client
    if _client is None:
        chroma_dir = os.environ.get("CHROMA_DIR", "chroma_db")
        _client = chromadb.PersistentClient(
            path=chroma_dir,
            settings=Settings(anonymized_telemetry=False),
        )
    return _client


def get_or_create_collection(name: str = "default") -> chromadb.Collection:
    return get_client().get_or_create_collection(
        name=name,
        metadata={"hnsw:space": "cosine"},
    )


def add_chunks(
    chunks: list[dict[str, Any]],
    embeddings: list[list[float]],
    collection_name: str = "default",
) -> int:
    col = get_or_create_collection(collection_name)
    ids = [str(uuid.uuid4()) for _ in chunks]
    col.add(
        ids=ids,
        embeddings=embeddings,
        documents=[c["text"] for c in chunks],
        metadatas=[{"source": c["source"], "page": c.get("page", 0)} for c in chunks],
    )
    return len(ids)


def query_collection(
    query_embedding: list[float],
    top_k: int = 5,
    collection_name: str = "default",
) -> list[dict[str, Any]]:
    col = get_or_create_collection(collection_name)
    results = col.query(
        query_embeddings=[query_embedding],
        n_results=min(top_k, col.count() or 1),
        include=["documents", "metadatas", "distances"],
    )
    items = []
    docs = results["documents"][0] if results["documents"] else []
    metas = results["metadatas"][0] if results["metadatas"] else []
    dists = results["distances"][0] if results["distances"] else []
    for doc, meta, dist in zip(docs, metas, dists):
        items.append({
            "text": doc,
            "source": meta.get("source", "unknown"),
            "page": meta.get("page"),
            "score": round(1 - dist, 4),
        })
    return items


def collection_stats(collection_name: str = "default") -> dict[str, Any]:
    try:
        col = get_or_create_collection(collection_name)
        return {"chunk_count": col.count()}
    except Exception:
        return {"chunk_count": 0}


def list_collections() -> list[str]:
    return [c.name for c in get_client().list_collections()]
