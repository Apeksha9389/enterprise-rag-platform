//! RAG chunk engine — fast text chunking + BM25 keyword scoring.

pub mod chunker;
pub mod bm25;
pub mod scorer;

pub use chunker::{Chunk, ChunkStrategy, chunk_text};
pub use bm25::{BM25Index, BM25Score};
pub use scorer::rank_chunks;
