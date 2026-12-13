from datetime import datetime, timezone
from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import func
from database.models import IngestedDocument, QueryHistory, CollectionMetadata, IngestStatus


# --- Documents ---

def upsert_document(
    db: Session,
    document_id: str,
    filename: str,
    collection_name: str,
    file_size_bytes: int = 0,
) -> IngestedDocument:
    doc = db.query(IngestedDocument).filter(IngestedDocument.document_id == document_id).first()
    if not doc:
        doc = IngestedDocument(
            document_id=document_id,
            filename=filename,
            collection_name=collection_name,
            file_size_bytes=file_size_bytes,
        )
        db.add(doc)
    doc.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(doc)
    return doc


def complete_document_ingest(
    db: Session,
    document_id: str,
    chunk_count: int,
    page_count: int = 0,
    error_message: Optional[str] = None,
) -> Optional[IngestedDocument]:
    doc = db.query(IngestedDocument).filter(IngestedDocument.document_id == document_id).first()
    if not doc:
        return None
    doc.chunk_count = chunk_count
    doc.page_count = page_count
    doc.status = IngestStatus.failed if error_message else IngestStatus.completed
    doc.error_message = error_message
    doc.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(doc)
    # Update collection stats
    _refresh_collection_stats(db, doc.collection_name)
    return doc


def list_documents(
    db: Session,
    collection_name: Optional[str] = None,
    skip: int = 0,
    limit: int = 50,
) -> tuple[list[IngestedDocument], int]:
    query = db.query(IngestedDocument)
    if collection_name:
        query = query.filter(IngestedDocument.collection_name == collection_name)
    total = query.count()
    items = query.order_by(IngestedDocument.created_at.desc()).offset(skip).limit(limit).all()
    return items, total


def get_document_by_id(db: Session, document_id: str) -> Optional[IngestedDocument]:
    return db.query(IngestedDocument).filter(IngestedDocument.document_id == document_id).first()


def delete_document(db: Session, document_id: str) -> bool:
    doc = db.query(IngestedDocument).filter(IngestedDocument.document_id == document_id).first()
    if not doc:
        return False
    col = doc.collection_name
    db.delete(doc)
    db.commit()
    _refresh_collection_stats(db, col)
    return True


# --- Query History ---

def save_query(
    db: Session,
    question: str,
    answer: str,
    collection_name: str,
    model_used: str,
    top_k: int,
    source_count: int,
    relevance_scores: list,
    processing_time_ms: float,
) -> QueryHistory:
    q = QueryHistory(
        question=question,
        answer=answer,
        collection_name=collection_name,
        model_used=model_used,
        top_k=top_k,
        source_count=source_count,
        relevance_scores=relevance_scores,
        processing_time_ms=processing_time_ms,
        has_answer=1 if answer else 0,
    )
    db.add(q)
    db.commit()
    db.refresh(q)
    return q


def list_query_history(
    db: Session,
    collection_name: Optional[str] = None,
    skip: int = 0,
    limit: int = 50,
) -> tuple[list[QueryHistory], int]:
    query = db.query(QueryHistory)
    if collection_name:
        query = query.filter(QueryHistory.collection_name == collection_name)
    total = query.count()
    items = query.order_by(QueryHistory.created_at.desc()).offset(skip).limit(limit).all()
    return items, total


# --- Collections ---

def _refresh_collection_stats(db: Session, collection_name: str) -> None:
    doc_count = db.query(func.count(IngestedDocument.id)).filter(
        IngestedDocument.collection_name == collection_name,
        IngestedDocument.status == IngestStatus.completed,
    ).scalar() or 0
    chunk_total = db.query(func.sum(IngestedDocument.chunk_count)).filter(
        IngestedDocument.collection_name == collection_name,
    ).scalar() or 0

    col = db.query(CollectionMetadata).filter(CollectionMetadata.name == collection_name).first()
    if not col:
        col = CollectionMetadata(name=collection_name)
        db.add(col)
    col.document_count = doc_count
    col.total_chunks = chunk_total
    col.updated_at = datetime.now(timezone.utc)
    db.commit()


def list_collections_meta(db: Session) -> list[CollectionMetadata]:
    return db.query(CollectionMetadata).order_by(CollectionMetadata.name).all()


def get_or_create_collection_meta(db: Session, name: str, description: str = "") -> CollectionMetadata:
    col = db.query(CollectionMetadata).filter(CollectionMetadata.name == name).first()
    if not col:
        col = CollectionMetadata(name=name, description=description)
        db.add(col)
        db.commit()
        db.refresh(col)
    return col


def get_rag_stats(db: Session) -> dict:
    total_docs = db.query(func.count(IngestedDocument.id)).scalar() or 0
    total_chunks = db.query(func.sum(IngestedDocument.chunk_count)).scalar() or 0
    total_queries = db.query(func.count(QueryHistory.id)).scalar() or 0
    avg_time = db.query(func.avg(QueryHistory.processing_time_ms)).scalar()
    collections = db.query(func.count(CollectionMetadata.id)).scalar() or 0
    return {
        "total_documents": total_docs,
        "total_chunks": int(total_chunks or 0),
        "total_queries": total_queries,
        "total_collections": collections,
        "avg_query_time_ms": round(avg_time or 0, 2),
    }
