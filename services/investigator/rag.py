from __future__ import annotations

import hashlib
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from packages.core.models import RunbookChunk, RunbookDocument
from services.investigator.llm import (
    compute_local_embedding,
    cosine_similarity,
    detect_prompt_injection,
)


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
    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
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
        chunk = RunbookChunk(
            org_id=org_id,
            project_id=project_id,
            document_id=doc.id,
            chunk_index=idx,
            content=piece,
            embedding=compute_local_embedding(piece),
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
    """Retrieve relevant runbook chunks strictly scoped to (org_id, project_id)."""
    q_vec = compute_local_embedding(query)
    q_tokens = {t for t in query.lower().split() if len(t) > 2}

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
    scored: list[dict[str, Any]] = []
    for chunk, title, source in rows:
        vec_score = cosine_similarity(q_vec, chunk.embedding or [])
        c_tokens = {t for t in chunk.content.lower().split() if len(t) > 2}
        overlap = len(q_tokens & c_tokens) / max(1, len(q_tokens)) if q_tokens else 0.0
        score = round(0.65 * vec_score + 0.35 * overlap, 4)
        scored.append(
            {
                "document_id": chunk.document_id,
                "chunk_id": chunk.id,
                "title": title,
                "source": source,
                "score": score,
                "content": chunk.content,
                "prompt_injection_flagged": detect_prompt_injection(chunk.content),
            }
        )
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]
