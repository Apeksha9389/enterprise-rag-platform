//! BM25 ranking algorithm for keyword-based chunk scoring.
//! Okapi BM25: score(q, d) = Σ IDF(qi) * (tf(qi,d) * (k1+1)) / (tf(qi,d) + k1*(1 - b + b*|d|/avgdl))

use std::collections::HashMap;

pub const K1: f64 = 1.5;
pub const B: f64 = 0.75;

#[derive(Debug, serde::Serialize, serde::Deserialize)]
pub struct BM25Score {
    pub chunk_index: usize,
    pub score: f64,
    pub matched_terms: Vec<String>,
}

pub struct BM25Index {
    pub doc_count: usize,
    pub avg_doc_len: f64,
    // term → {doc_index → tf}
    pub inverted_index: HashMap<String, HashMap<usize, f64>>,
    // term → document frequency
    pub doc_freq: HashMap<String, usize>,
    // doc_index → length
    pub doc_lengths: Vec<usize>,
}

impl BM25Index {
    pub fn build(documents: &[&str]) -> Self {
        let doc_count = documents.len();
        let mut inverted_index: HashMap<String, HashMap<usize, f64>> = HashMap::new();
        let mut doc_freq: HashMap<String, usize> = HashMap::new();
        let mut doc_lengths = Vec::with_capacity(doc_count);

        for (doc_idx, doc) in documents.iter().enumerate() {
            let tokens = tokenize(doc);
            doc_lengths.push(tokens.len());

            let mut term_counts: HashMap<String, usize> = HashMap::new();
            for tok in &tokens {
                *term_counts.entry(tok.clone()).or_insert(0) += 1;
            }

            let doc_len = tokens.len().max(1) as f64;
            for (term, count) in &term_counts {
                let tf = *count as f64 / doc_len;
                inverted_index
                    .entry(term.clone())
                    .or_default()
                    .insert(doc_idx, tf);
                *doc_freq.entry(term.clone()).or_insert(0) += 1;
            }
        }

        let total_len: usize = doc_lengths.iter().sum();
        let avg_doc_len = if doc_count > 0 { total_len as f64 / doc_count as f64 } else { 1.0 };

        BM25Index { doc_count, avg_doc_len, inverted_index, doc_freq, doc_lengths }
    }

    pub fn score_query(&self, query: &str) -> Vec<BM25Score> {
        let query_terms = tokenize(query);
        let mut scores = vec![0.0f64; self.doc_count];
        let mut term_hits: Vec<Vec<String>> = vec![Vec::new(); self.doc_count];

        for term in &query_terms {
            let df = *self.doc_freq.get(term).unwrap_or(&0);
            if df == 0 { continue; }

            // IDF = ln((N - df + 0.5) / (df + 0.5) + 1)
            let idf = ((self.doc_count as f64 - df as f64 + 0.5) / (df as f64 + 0.5) + 1.0).ln();

            if let Some(postings) = self.inverted_index.get(term) {
                for (&doc_idx, &tf) in postings {
                    let doc_len = self.doc_lengths[doc_idx] as f64;
                    let norm = 1.0 - B + B * (doc_len / self.avg_doc_len);
                    let bm25_tf = (tf * (K1 + 1.0)) / (tf + K1 * norm);
                    scores[doc_idx] += idf * bm25_tf;
                    term_hits[doc_idx].push(term.clone());
                }
            }
        }

        let mut results: Vec<BM25Score> = scores.into_iter().enumerate().map(|(i, s)| BM25Score {
            chunk_index: i,
            score: (s * 10000.0).round() / 10000.0,
            matched_terms: {
                let mut t = term_hits[i].clone();
                t.dedup();
                t
            },
        }).collect();

        results.sort_by(|a, b| b.score.partial_cmp(&a.score).unwrap_or(std::cmp::Ordering::Equal));
        results
    }
}

pub fn tokenize(text: &str) -> Vec<String> {
    const STOPWORDS: &[&str] = &[
        "the","a","an","is","are","was","were","in","on","at","to","for","of","with",
        "by","and","or","but","not","this","that","it","as","be","been","have","has",
        "had","do","does","did","will","would","could","should","from","into","about",
    ];
    text.split_whitespace()
        .flat_map(|w| {
            let clean: String = w.chars().filter(|c| c.is_alphabetic()).collect::<String>().to_lowercase();
            if clean.len() >= 3 && !STOPWORDS.contains(&clean.as_str()) {
                Some(clean)
            } else {
                None
            }
        })
        .collect()
}
