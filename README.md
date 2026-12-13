# Enterprise RAG Platform

A production-ready Retrieval-Augmented Generation (RAG) system for querying your documents with AI.

## Features

- **PDF Ingestion** — upload and chunk PDF documents automatically
- **Local Embeddings** — sentence-transformers (`all-MiniLM-L6-v2`), no API key needed
- **ChromaDB Vector Store** — persistent local vector database
- **RAG Q&A with Citations** — answers sourced directly from your documents
- **Anthropic Claude** — optional AI-powered answers (falls back to retrieval-only without key)
- **Multi-collection** — organize documents into named collections
- **Professional Web UI** — drag-and-drop ingestion, real-time query, source highlighting

## Quick Start

```bash
cd backend
pip install -r requirements.txt
cp ../.env.example ../.env   # optional: add ANTHROPIC_API_KEY for AI answers
uvicorn main:app --reload
```

Open http://localhost:8000/app — upload PDFs, then ask questions.

## How It Works

```
PDF → Text Extraction → Chunking → Embeddings → ChromaDB
                                                      ↓
Question → Embed → Vector Search → Top-K Chunks → Claude → Answer + Sources
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | System status |
| POST | `/ingest?collection=name` | Ingest a PDF |
| POST | `/query` | RAG question answering |
| GET | `/collections` | List all collections |
| DELETE | `/collections/{name}` | Delete a collection |

## Project Structure

```
enterprise-rag-platform/
├── backend/
│   ├── main.py
│   ├── requirements.txt
│   ├── ingestion/
│   │   ├── document_loader.py  # PDF → pages
│   │   └── chunker.py          # pages → chunks
│   ├── embeddings/
│   │   └── embedder.py         # sentence-transformers
│   ├── vectorstore/
│   │   └── chroma_store.py     # ChromaDB CRUD
│   └── rag/
│       └── retriever.py        # answer generation
├── frontend/
│   └── index.html
├── tests/
│   └── test_api.py
├── .env.example
└── .gitignore
```

## Running Tests

```bash
cd backend && pytest ../tests/
```
