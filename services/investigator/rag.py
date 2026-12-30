from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core.models import RunbookChunk, RunbookDocument
from services.investigator.llm import (
    cosine_similarity,
    detect_prompt_injection,
    embed_text_sync,
)

_STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "into", "over", "under", "then", "than",
}


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9][a-z0-9_.\-]*", (text or "").lower())
    return [t for t in tokens if len(t) > 1 and t not in _STOPWORDS]


def _bigrams(tokens: list[str]) -> set[str]:
    return {f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)}


def _bm25_lite_score(
    q_tokens: list[str],
    q_bigrams: set[str],
    doc_tokens: list[str],
    idf: dict[str, float],
    avg_dl: float,
) -> float:
    if not q_tokens or not doc_tokens:
        return 0.0
    tf = Counter(doc_tokens)
    dl = len(doc_tokens)
    k1, b = 1.2, 0.75
    score = 0.0
    max_possible = 0.0
    for term in set(q_tokens):
        w = idf.get(term, 1.0)
        max_possible += w
        freq = tf.get(term, 0)
        if freq > 0:
            score += w * ((freq * (k1 + 1.0)) / (freq + k1 * (1.0 - b + b * (dl / max(1.0, avg_dl)))))
    norm_uni = (score / max_possible) if max_possible > 0 else 0.0
    if q_bigrams:
        doc_bg = _bigrams(doc_tokens)
        norm_bg = len(q_bigrams & doc_bg) / len(q_bigrams)
        return min(1.0, 0.80 * norm_uni + 0.20 * norm_bg)
    return min(1.0, norm_uni)


def chunk_text(text: str, chunk_size: int = 600, overlap: int = 100) -> list[str]:
    clean = (text or "").strip()
    if not clean:
        return []
    chunks = []
    start = 0
    while start < len(clean):
        end = min(len(clean), start + chunk_size)
        chunks.append(clean[start:end])
        if end >= len(clean):
            break
        start = max(start + 1, end - overlap)
    return chunks


def add_runbook_document(
    db: Session,
    *,
    org_id: str,
    project_id: str,
    title: str,
    content: str,
    source: str = "upload",
    tags: list[str] | None = None,
) -> RunbookDocument:
    content_hash = hashlib.sha256(content.strip().encode("utf-8")).hexdigest()
    # Deduplicate identical runbooks within the same tenant & project.
    existing = db.scalar(
        select(RunbookDocument).where(
            RunbookDocument.org_id == org_id,
            RunbookDocument.project_id == project_id,
            RunbookDocument.content_hash == content_hash,
        )
    )
    if existing:
        return existing

    doc = RunbookDocument(
        org_id=org_id,
        project_id=project_id,
        title=title,
        source=source,
        content=content,
        content_hash=content_hash,
        tags=tags or [],
    )
    db.add(doc)
    db.flush()

    for idx, piece in enumerate(chunk_text(content)):
        vec, _src = embed_text_sync(piece)
        chunk = RunbookChunk(
            org_id=org_id,
            project_id=project_id,
            document_id=doc.id,
            chunk_index=idx,
            content=piece,
            embedding=vec,
        )
        db.add(chunk)

    db.commit()
    db.refresh(doc)
    return doc


def retrieve_relevant_runbooks(
    db: Session,
    *,
    org_id: str,
    project_id: str,
    query: str,
    top_k: int = 4,
) -> list[dict[str, Any]]:
    """Hybrid runbook retrieval strictly scoped to (org_id, project_id).

    Combines dense semantic embeddings (when an external embedding provider is configured)
    with BM25-lite unigram/bigram lexical scoring. When running offline/Groq without an
    embedding API key, falls back gracefully to local hashing vectors + BM25-lite hybrid.
    """
    rows = list(
        db.execute(
            select(RunbookChunk, RunbookDocument.title, RunbookDocument.source)
            .join(RunbookDocument, RunbookChunk.document_id == RunbookDocument.id)
            .where(
                RunbookChunk.org_id == org_id,
                RunbookChunk.project_id == project_id,
            )
        ).all()
    )
    if not rows:
        return []

    q_vec, emb_source = embed_text_sync(query)
    q_tokens = _tokenize(query)
    q_bigrams = _bigrams(q_tokens)

    doc_tokens_list = [_tokenize(chunk.content) for chunk, _t, _s in rows]
    total_docs = len(doc_tokens_list)
    avg_dl = sum(len(dt) for dt in doc_tokens_list) / max(1, total_docs)
    df: Counter[str] = Counter()
    for dt in doc_tokens_list:
        for term in set(dt):
            df[term] += 1
    idf = {term: math.log(1.0 + (total_docs - freq + 0.5) / (freq + 0.5)) for term, freq in df.items()}

    scored: list[dict[str, Any]] = []
    for (chunk, title, source), d_tokens in zip(rows, doc_tokens_list, strict=False):
        lex_score = _bm25_lite_score(q_tokens, q_bigrams, d_tokens, idf, avg_dl)
        stored_vec = chunk.embedding or []
        dims_match = bool(stored_vec) and len(stored_vec) == len(q_vec)
        if dims_match and emb_source == "external_dense":
            vec_score = max(0.0, cosine_similarity(q_vec, stored_vec))
            score = round(0.70 * vec_score + 0.30 * lex_score, 4)
            mode = "semantic_hybrid"
        elif dims_match:
            vec_score = max(0.0, cosine_similarity(q_vec, stored_vec))
            score = round(0.40 * vec_score + 0.60 * lex_score, 4)
            mode = "lexical_hybrid"
        else:
            # Dimension mismatch (e.g., chunks embedded with external provider, queried offline).
            score = round(lex_score, 4)
            mode = "lexical_only"
        scored.append(
            {
                "document_id": chunk.document_id,
                "chunk_id": chunk.id,
                "title": title,
                "source": source,
                "score": score,
                "retrieval_mode": mode,
                "content": chunk.content,
                "prompt_injection_flagged": detect_prompt_injection(chunk.content),
            }
        )
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]
