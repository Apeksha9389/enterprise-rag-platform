/** Type definitions for Enterprise RAG Platform API */

export interface HealthResponse {
  status: "ok" | "degraded";
  version: string;
  features: {
    pdf_ingestion: boolean;
    local_embeddings: boolean;
    anthropic_rag: boolean;
    reranking: boolean;
    query_history: boolean;
    multi_collection: boolean;
    chunking_strategies: string[];
  };
  usage: RAGStats;
}

export interface RAGStats {
  total_documents: number;
  total_chunks: number;
  total_queries: number;
  total_collections: number;
  avg_query_time_ms: number;
}

export interface IngestResult {
  document_id: string;
  filename: string;
  collection: string;
  page_count: number;
  chunk_count: number;
  processing_time_ms: number;
  message: string;
}

export interface QueryRequest {
  question: string;
  top_k?: number;
  collection?: string;
  template?: RAGTemplate;
  language?: string;
}

export interface QueryResponse {
  answer: string;
  sources: SourceChunk[];
  model_used: string;
  processing_time_ms: number;
}

export interface SourceChunk {
  text: string;
  source: string;
  page?: number;
  score: number;
  keyword_matches?: number;
  chunk_strategy?: string;
}

export interface CollectionInfo {
  name: string;
  description?: string;
  document_count: number;
  chunk_count: number;
  created_at: string;
}

export interface DocumentRecord {
  document_id: string;
  filename: string;
  collection: string;
  page_count: number;
  chunk_count: number;
  status: "pending" | "processing" | "completed" | "failed";
  created_at: string;
}

export interface QueryHistoryEntry {
  id: number;
  question: string;
  answer: string;
  collection: string;
  model_used: string;
  source_count: number;
  processing_time_ms: number;
  created_at: string;
}

export interface PaginatedResponse<T> {
  total: number;
  skip: number;
  limit: number;
  items: T[];
}

export type ChunkingStrategy = "fixed" | "sentence" | "paragraph";
export type RAGTemplate = "default" | "analyst" | "legal" | "technical";
