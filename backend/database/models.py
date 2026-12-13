from datetime import datetime, timezone
from sqlalchemy import JSON, Column, DateTime, Float, Integer, String, Text, Enum
from sqlalchemy.orm import DeclarativeBase
import enum


class Base(DeclarativeBase):
    pass


class IngestStatus(str, enum.Enum):
    pending = "pending"
    processing = "processing"
    completed = "completed"
    failed = "failed"


class IngestedDocument(Base):
    __tablename__ = "ingested_documents"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(String(64), unique=True, index=True, nullable=False)
    filename = Column(String(512), nullable=False)
    collection_name = Column(String(256), nullable=False, index=True)
    file_size_bytes = Column(Integer)
    page_count = Column(Integer, default=0)
    chunk_count = Column(Integer, default=0)
    status = Column(Enum(IngestStatus), default=IngestStatus.pending)
    error_message = Column(Text, nullable=True)
    doc_metadata = Column(JSON, default=dict)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class QueryHistory(Base):
    __tablename__ = "query_history"

    id = Column(Integer, primary_key=True, index=True)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=True)
    collection_name = Column(String(256), nullable=False, index=True)
    model_used = Column(String(128), nullable=True)
    top_k = Column(Integer, default=5)
    source_count = Column(Integer, default=0)
    relevance_scores = Column(JSON, default=list)
    processing_time_ms = Column(Float, nullable=True)
    has_answer = Column(Integer, default=1)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class CollectionMetadata(Base):
    __tablename__ = "collection_metadata"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(256), unique=True, index=True, nullable=False)
    description = Column(Text, nullable=True)
    document_count = Column(Integer, default=0)
    total_chunks = Column(Integer, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
