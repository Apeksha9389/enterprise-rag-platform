import os
import uuid
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from embeddings.embedder import embed_query, embed_texts
from ingestion.chunker import chunk_text
from ingestion.document_loader import load_pdf
from models.schemas import (
    CollectionInfo,
    HealthResponse,
    IngestResponse,
    QueryRequest,
    QueryResponse,
    SourceChunk,
)
from rag.retriever import answer_local, answer_with_anthropic
from vectorstore.chroma_store import (
    add_chunks,
    collection_stats,
    list_collections,
    query_collection,
)

load_dotenv()

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)
MAX_SIZE = int(os.environ.get("MAX_UPLOAD_SIZE_MB", 50)) * 1024 * 1024
CHUNK_SIZE = int(os.environ.get("CHUNK_SIZE", 500))
CHUNK_OVERLAP = int(os.environ.get("CHUNK_OVERLAP", 50))
TOP_K = int(os.environ.get("TOP_K_RESULTS", 5))

app = FastAPI(title="Enterprise RAG Platform", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

frontend_path = Path(__file__).parent.parent / "frontend"
if frontend_path.exists():
    app.mount("/app", StaticFiles(directory=str(frontend_path), html=True), name="frontend")


@app.get("/", include_in_schema=False)
async def root():
    return {"message": "Enterprise RAG Platform API", "docs": "/docs"}


@app.get("/health", response_model=HealthResponse)
async def health():
    cols = list_collections()
    return HealthResponse(
        status="ok",
        version="1.0.0",
        features={
            "pdf_ingestion": True,
            "local_embeddings": True,
            "anthropic_rag": bool(os.environ.get("ANTHROPIC_API_KEY")),
            "collections": cols,
        },
    )


@app.post("/ingest", response_model=IngestResponse)
async def ingest_document(
    file: UploadFile = File(...),
    collection: str = Query("default"),
):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported")

    tmp_path = UPLOAD_DIR / f"{uuid.uuid4()}.pdf"
    try:
        content = await file.read()
        if len(content) > MAX_SIZE:
            raise HTTPException(status_code=413, detail="File too large")
        tmp_path.write_bytes(content)

        pages = load_pdf(str(tmp_path))
        if not pages:
            raise HTTPException(status_code=422, detail="No extractable text found in PDF")

        chunks = chunk_text(pages, chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP)
        embeddings = embed_texts([c["text"] for c in chunks])
        count = add_chunks(chunks, embeddings, collection_name=collection)
    finally:
        tmp_path.unlink(missing_ok=True)

    return IngestResponse(
        document_id=str(uuid.uuid4()),
        filename=file.filename,
        chunk_count=count,
        message=f"Ingested {count} chunks into collection '{collection}'",
    )


@app.post("/query", response_model=QueryResponse)
async def query(req: QueryRequest):
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty")

    query_emb = embed_query(req.question)
    chunks = query_collection(query_emb, top_k=req.top_k, collection_name=req.collection)

    if not chunks:
        return QueryResponse(
            answer="No documents found in the knowledge base. Please ingest some documents first.",
            sources=[],
            model_used="none",
        )

    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            answer, model = answer_with_anthropic(req.question, chunks)
        except Exception as exc:
            answer, model = answer_local(req.question, chunks)
            model = f"local-fallback (AI error: {type(exc).__name__})"
    else:
        answer, model = answer_local(req.question, chunks)

    sources = [SourceChunk(**c) for c in chunks]
    return QueryResponse(answer=answer, sources=sources, model_used=model)


@app.get("/collections", response_model=list[CollectionInfo])
async def get_collections():
    cols = list_collections()
    result = []
    for name in cols:
        stats = collection_stats(name)
        result.append(CollectionInfo(
            name=name,
            document_count=0,
            chunk_count=stats["chunk_count"],
        ))
    return result


@app.delete("/collections/{name}")
async def delete_collection(name: str):
    from vectorstore.chroma_store import get_client
    try:
        get_client().delete_collection(name)
        return {"message": f"Collection '{name}' deleted"}
    except Exception as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
