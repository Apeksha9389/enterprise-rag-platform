/**
 * Enterprise RAG Platform — TypeScript API Client
 *
 * Usage:
 *   const rag = new RAGClient({ baseUrl: 'http://localhost:8000' });
 *   await rag.ingest(file, { collection: 'contracts' });
 *   const answer = await rag.query({ question: 'What is the payment term?', collection: 'contracts' });
 */

import {
  ChunkingStrategy,
  CollectionInfo,
  DocumentRecord,
  HealthResponse,
  IngestResult,
  PaginatedResponse,
  QueryHistoryEntry,
  QueryRequest,
  QueryResponse,
  RAGStats,
} from "./types.js";

export interface RAGClientConfig {
  baseUrl: string;
  defaultCollection?: string;
  timeoutMs?: number;
}

export class RAGApiError extends Error {
  constructor(public readonly status: number, public readonly detail: string) {
    super(`RAG API ${status}: ${detail}`);
    this.name = "RAGApiError";
  }
}

export class RAGClient {
  private readonly baseUrl: string;
  private readonly defaultCollection: string;
  private readonly timeoutMs: number;

  constructor(config: RAGClientConfig) {
    this.baseUrl = config.baseUrl.replace(/\/$/, "");
    this.defaultCollection = config.defaultCollection ?? "default";
    this.timeoutMs = config.timeoutMs ?? 120_000;
  }

  private async fetch<T>(method: string, path: string, body?: unknown): Promise<T> {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), this.timeoutMs);
    try {
      const isFormData = body instanceof FormData;
      const resp = await fetch(`${this.baseUrl}${path}`, {
        method,
        headers: isFormData ? {} : { "Content-Type": "application/json" },
        body: isFormData ? body : body != null ? JSON.stringify(body) : undefined,
        signal: ctrl.signal,
      });
      if (!resp.ok) {
        const err = await resp.json().catch(() => ({ detail: resp.statusText }));
        throw new RAGApiError(resp.status, err.detail ?? resp.statusText);
      }
      return resp.json() as Promise<T>;
    } finally {
      clearTimeout(timer);
    }
  }

  /** GET /health */
  health(): Promise<HealthResponse> {
    return this.fetch<HealthResponse>("GET", "/health");
  }

  /** GET /stats */
  stats(): Promise<RAGStats> {
    return this.fetch<RAGStats>("GET", "/stats");
  }

  /** POST /ingest — Upload and ingest a PDF */
  async ingest(
    file: File | Blob,
    options?: { collection?: string; chunkingStrategy?: ChunkingStrategy }
  ): Promise<IngestResult> {
    const col = options?.collection ?? this.defaultCollection;
    const strategy = options?.chunkingStrategy ?? "fixed";
    const fd = new FormData();
    fd.append("file", file);
    const params = new URLSearchParams({ collection: col, chunking_strategy: strategy });
    return this.fetch<IngestResult>("POST", `/ingest?${params}`, fd);
  }

  /** POST /query — Ask a question against the knowledge base */
  query(req: QueryRequest): Promise<QueryResponse> {
    return this.fetch<QueryResponse>("POST", "/query", {
      collection: this.defaultCollection,
      top_k: 5,
      ...req,
    });
  }

  /** Convenience: ingest then immediately query */
  async ingestAndQuery(
    file: File | Blob,
    question: string,
    collection?: string
  ): Promise<{ ingest: IngestResult; answer: QueryResponse }> {
    const col = collection ?? this.defaultCollection;
    const ingest = await this.ingest(file, { collection: col });
    const answer = await this.query({ question, collection: col });
    return { ingest, answer };
  }

  /** GET /documents */
  listDocuments(params?: {
    collection?: string;
    skip?: number;
    limit?: number;
  }): Promise<PaginatedResponse<DocumentRecord>> {
    const qs = new URLSearchParams();
    if (params?.collection) qs.set("collection", params.collection);
    if (params?.skip !== undefined) qs.set("skip", String(params.skip));
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    return this.fetch<PaginatedResponse<DocumentRecord>>("GET", `/documents?${qs}`);
  }

  /** DELETE /documents/:id */
  deleteDocument(documentId: string): Promise<{ message: string }> {
    return this.fetch<{ message: string }>("DELETE", `/documents/${documentId}`);
  }

  /** GET /collections */
  listCollections(): Promise<CollectionInfo[]> {
    return this.fetch<CollectionInfo[]>("GET", "/collections");
  }

  /** DELETE /collections/:name */
  deleteCollection(name: string): Promise<{ message: string }> {
    return this.fetch<{ message: string }>("DELETE", `/collections/${name}`);
  }

  /** GET /history */
  queryHistory(params?: {
    collection?: string;
    skip?: number;
    limit?: number;
  }): Promise<PaginatedResponse<QueryHistoryEntry>> {
    const qs = new URLSearchParams();
    if (params?.collection) qs.set("collection", params.collection);
    if (params?.skip !== undefined) qs.set("skip", String(params.skip));
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    return this.fetch<PaginatedResponse<QueryHistoryEntry>>("GET", `/history?${qs}`);
  }
}

export function createRAGClient(baseUrl: string, defaultCollection?: string): RAGClient {
  return new RAGClient({ baseUrl, defaultCollection });
}
