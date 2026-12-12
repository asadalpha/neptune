from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Document, DocumentChunk
from app.services.embeddings import embed_texts

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$")


@dataclass(slots=True)
class ParsedChunk:
    section: str
    content: str
    token_estimate: int


def extract_text_from_bytes(filename: str, raw: bytes) -> tuple[str, str]:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        reader = PdfReader(io.BytesIO(raw))
        pages: list[str] = []
        for idx, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if text:
                pages.append(f"## Page {idx}\n{text}")
        return "\n\n".join(pages), "application/pdf"

    text = raw.decode("utf-8", errors="replace")
    mime = "text/markdown" if lower.endswith((".md", ".markdown")) else "text/plain"
    return text, mime


def infer_title(filename: str, text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()[:240]
    stem = Path(filename).stem.replace("-", " ").replace("_", " ").strip()
    return stem.title() or filename


def _split_blocks_preserving_structure(text: str) -> list[tuple[str, str]]:
    """Splits text into (section_heading, block) pairs preserving code fences and tables."""
    lines = text.replace("\r\n", "\n").splitlines()
    current_section = "Overview"
    blocks: list[tuple[str, str]] = []
    buffer: list[str] = []
    in_code_fence = False

    def flush() -> None:
        nonlocal buffer
        joined = "\n".join(buffer).strip()
        if joined:
            blocks.append((current_section, joined))
        buffer = []

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code_fence = not in_code_fence
            buffer.append(line)
            continue

        if not in_code_fence:
            heading_match = HEADING_RE.match(stripped)
            if heading_match:
                flush()
                current_section = heading_match.group(2).strip()[:240]
                continue

            # Keep markdown tables together inside one block
            is_table_line = stripped.startswith("|") and "|" in stripped[1:]
            if stripped == "" and buffer:
                last_is_table = buffer[-1].strip().startswith("|")
                if not last_is_table or not is_table_line:
                    flush()
                    continue

        buffer.append(line)

    flush()
    return blocks


def chunk_document(text: str, max_chars: int = 750, min_chars: int = 40) -> list[ParsedChunk]:
    blocks = _split_blocks_preserving_structure(text)
    if not blocks:
        return []

    chunks: list[ParsedChunk] = []
    current_section = blocks[0][0]
    acc: list[str] = []
    acc_len = 0

    for section, block in blocks:
        must_flush = (
            acc
            and (section != current_section and acc_len >= min_chars)
        ) or (acc and acc_len + len(block) + 2 > max_chars)

        if must_flush:
            merged = "\n\n".join(acc).strip()
            chunks.append(
                ParsedChunk(
                    section=current_section,
                    content=merged,
                    token_estimate=max(1, len(merged) // 4),
                )
            )
            acc = []
            acc_len = 0
            current_section = section
        elif not acc:
            current_section = section
        if len(block) > max_chars and not block.lstrip().startswith("```"):
            # Split oversized plain paragraphs on sentence boundaries
            sentences = re.split(r"(?<=[.!?])\s+", block)
            part = ""
            for sent in sentences:
                if part and len(part) + len(sent) + 1 > max_chars:
                    chunks.append(
                        ParsedChunk(
                            section=current_section,
                            content=part.strip(),
                            token_estimate=max(1, len(part) // 4),
                        )
                    )
                    part = sent
                else:
                    part = f"{part} {sent}".strip() if part else sent
            if part:
                acc.append(part)
                acc_len += len(part)
        else:
            acc.append(block)
            acc_len += len(block) + 2

    if acc:
        merged = "\n\n".join(acc).strip()
        chunks.append(
            ParsedChunk(
                section=current_section,
                content=merged,
                token_estimate=max(1, len(merged) // 4),
            )
        )

    return chunks


def ingest_bytes(
    db: Session,
    filename: str,
    raw: bytes,
    source_group: str = "upload",
) -> Document:
    text, mime_type = extract_text_from_bytes(filename, raw)
    if not text.strip():
        raise ValueError(f"Document '{filename}' contains no extractable text.")

    content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    existing = db.scalar(
        select(Document).where(
            Document.content_hash == content_hash,
            Document.source_group == source_group,
        )
    )
    if existing is not None:
        return existing

    parsed_chunks = chunk_document(text)
    if not parsed_chunks:
        raise ValueError(f"Document '{filename}' produced zero chunks.")

    embeddings = embed_texts([f"{c.section}\n{c.content}" for c in parsed_chunks])

    doc = Document(
        filename=filename,
        title=infer_title(filename, text),
        source_group=source_group,
        mime_type=mime_type,
        content_hash=content_hash,
        chunk_count=len(parsed_chunks),
        char_count=len(text),
    )
    db.add(doc)
    db.flush()

    for idx, (chunk, embedding) in enumerate(zip(parsed_chunks, embeddings, strict=True)):
        db.add(
            DocumentChunk(
                document_id=doc.id,
                chunk_index=idx,
                section=chunk.section,
                content=chunk.content,
                token_estimate=chunk.token_estimate,
                embedding=embedding,
                search_text=f"{doc.title} {chunk.section} {chunk.content}",
            )
        )

    db.commit()
    db.refresh(doc)
    return doc


def seed_default_corpus(db: Session, corpus_dir: Path | None = None) -> int:
    settings = get_settings()
    target_dir = corpus_dir or settings.neptune_corpus_dir
    if not target_dir.exists():
        return 0

    existing_count = db.query(Document).filter(Document.source_group == "corpus").count()
    if existing_count > 0:
        return 0

    seeded = 0
    for path in sorted(target_dir.glob("*")):
        if path.is_file() and path.suffix.lower() in {".md", ".txt", ".pdf"}:
            ingest_bytes(db, path.name, path.read_bytes(), source_group="corpus")
            seeded += 1
    return seeded
