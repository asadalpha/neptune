from __future__ import annotations

import json
import queue
import threading
import time
from collections.abc import Generator
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import enforce_rate_limit
from app.db.models import Document, Message, Thread, utcnow
from app.db.session import get_db, get_session_factory
from app.graph.engine import run_neptune_pipeline
from app.models.schemas import (
    BenchmarkSummary,
    ChatRequest,
    CitationItem,
    CompareRequest,
    CompareResponse,
    CompareStrategyResult,
    ConflictItem,
    DocumentOut,
    EvalCaptureOut,
    EvalCaptureRequest,
    MessageOut,
    ThreadDetailOut,
    ThreadSummaryOut,
    TraceStep,
)
from app.services.compare import run_strategy_comparison
from app.services.ingestion import ingest_bytes

router = APIRouter(prefix="/api", tags=["neptune"])

ALLOWED_EXTENSIONS = {".pdf", ".md", ".markdown", ".txt"}


def _sse_frame(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def _doc_to_out(doc: Document) -> DocumentOut:
    return DocumentOut(
        id=doc.id,
        filename=doc.filename,
        title=doc.title,
        source_group="corpus" if doc.source_group == "corpus" else "upload",
        mime_type=doc.mime_type,
        chunk_count=doc.chunk_count,
        char_count=doc.char_count,
        created_at=doc.created_at,
    )


def _msg_to_out(msg: Message) -> MessageOut:
    raw_conflicts = (msg.graph_state_json or {}).get("conflicts", [])
    return MessageOut(
        id=msg.id,
        role="user" if msg.role == "user" else "assistant",
        content=msg.content,
        citations=[CitationItem(**c) for c in (msg.citations_json or [])],
        conflicts=[ConflictItem(**c) for c in raw_conflicts],
        trace=[TraceStep(**t) for t in (msg.trace_json or [])],
        grounded=msg.grounded,
        total_latency_ms=msg.total_latency_ms,
        created_at=msg.created_at,
    )


@router.post("/chat/stream", dependencies=[Depends(enforce_rate_limit)])
def stream_chat(
    payload: ChatRequest,
    db: Annotated[Session, Depends(get_db)],
) -> StreamingResponse:
    prior_history: list[dict[str, str]] = []
    if payload.thread_id:
        thread = db.get(Thread, payload.thread_id)
        if thread is None:
            raise HTTPException(status_code=404, detail="Thread not found.")
        effective_doc_id = payload.document_id or thread.document_id
        prior_history = [
            {"role": m.role, "content": m.content}
            for m in thread.messages[-6:]
            if m.role in {"user", "assistant"}
        ]
    else:
        effective_doc_id = payload.document_id
        doc_prefix = ""
        if effective_doc_id:
            doc = db.get(Document, effective_doc_id)
            if doc is not None:
                doc_prefix = f"{doc.title}: "
        title = f"{doc_prefix}{payload.query.strip()}"[:72]
        thread = Thread(title=title, document_id=effective_doc_id)
        db.add(thread)
        db.commit()
        db.refresh(thread)

    user_msg = Message(thread_id=thread.id, role="user", content=payload.query.strip())
    db.add(user_msg)
    db.commit()

    thread_id = thread.id
    event_queue: queue.Queue[tuple[str, dict[str, Any]] | None] = queue.Queue()

    def sink(event_type: str, data: dict[str, Any]) -> None:
        event_queue.put((event_type, data))

    def worker() -> None:
        t0 = time.perf_counter()
        session_factory = get_session_factory()
        worker_db = session_factory()
        try:
            final_state = run_neptune_pipeline(
                db=worker_db,
                query=payload.query.strip(),
                scope=payload.scope,
                document_id=effective_doc_id,
                chat_history=prior_history,
                web_fallback_enabled=payload.web_fallback_enabled,
                event_sink=sink,
            )

            answer = final_state.get("final_answer", "")
            citations = final_state.get("citations", [])
            conflicts = final_state.get("conflicts", []) if final_state.get("grounded") else []
            trace = final_state.get("trace", [])
            grounded = bool(final_state.get("grounded", False))

            event_queue.put(("citations", {"items": citations}))
            if conflicts:
                event_queue.put(("conflicts", {"items": conflicts}))

            # Stream answer smoothly in word-preserving chunks
            words = answer.split(" ")
            for idx, word in enumerate(words):
                chunk = word if idx == 0 else f" {word}"
                event_queue.put(("token", {"text": chunk}))
                if len(words) > 6:
                    time.sleep(0.01)

            total_ms = max(1, int((time.perf_counter() - t0) * 1000))
            assistant_msg = Message(
                thread_id=thread_id,
                role="assistant",
                content=answer,
                citations_json=citations,
                trace_json=trace,
                graph_state_json={
                    "route": final_state.get("route"),
                    "retry_count": final_state.get("retry_count", 0),
                    "rewritten_queries": final_state.get("rewritten_queries", []),
                    "conflicts": conflicts,
                    "scope": payload.scope,
                },
                grounded=grounded,
                total_latency_ms=total_ms,
            )
            worker_db.add(assistant_msg)
            parent_thread = worker_db.get(Thread, thread_id)
            if parent_thread is not None:
                parent_thread.updated_at = utcnow()
            worker_db.commit()

            event_queue.put(
                (
                    "done",
                    {
                        "thread_id": thread_id,
                        "message_id": assistant_msg.id,
                        "grounded": grounded,
                        "total_latency_ms": total_ms,
                        "steps": len(trace),
                    },
                )
            )
        except Exception as exc:
            event_queue.put(("error", {"message": str(exc)}))
        finally:
            worker_db.close()
            event_queue.put(None)

    def generate() -> Generator[str, None, None]:
        # Emit immediate connection metadata so UI responds in <50ms
        yield _sse_frame("thread", {"thread_id": thread_id})
        thread_worker = threading.Thread(target=worker, daemon=True)
        thread_worker.start()

        while True:
            item = event_queue.get()
            if item is None:
                break
            evt, data = item
            yield _sse_frame(evt, data)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/threads", response_model=list[ThreadSummaryOut])
def list_threads(db: Annotated[Session, Depends(get_db)]) -> list[ThreadSummaryOut]:
    threads = db.scalars(select(Thread).order_by(desc(Thread.updated_at)).limit(40)).all()
    return [
        ThreadSummaryOut(
            id=t.id,
            title=t.title,
            document_id=t.document_id,
            updated_at=t.updated_at,
            message_count=len(t.messages),
        )
        for t in threads
    ]


@router.get("/threads/{thread_id}", response_model=ThreadDetailOut)
def get_thread(
    thread_id: str,
    db: Annotated[Session, Depends(get_db)],
) -> ThreadDetailOut:
    thread = db.get(Thread, thread_id)
    if thread is None:
        raise HTTPException(status_code=404, detail="Thread not found.")
    return ThreadDetailOut(
        id=thread.id,
        title=thread.title,
        document_id=thread.document_id,
        created_at=thread.created_at,
        updated_at=thread.updated_at,
        messages=[_msg_to_out(m) for m in thread.messages],
    )


@router.delete("/threads/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_thread(thread_id: str, db: Annotated[Session, Depends(get_db)]) -> None:
    thread = db.get(Thread, thread_id)
    if thread is None:
        raise HTTPException(status_code=404, detail="Thread not found.")
    db.delete(thread)
    db.commit()


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(
    db: Annotated[Session, Depends(get_db)],
    group: str | None = Query(default=None),
) -> list[DocumentOut]:
    stmt = select(Document).order_by(desc(Document.created_at))
    if group in {"corpus", "upload"}:
        stmt = stmt.where(Document.source_group == group)
    docs = db.scalars(stmt).all()
    return [_doc_to_out(d) for d in docs]


@router.post(
    "/documents",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_rate_limit)],
)
async def upload_document(
    file: Annotated[UploadFile, File(...)],
    db: Annotated[Session, Depends(get_db)],
) -> DocumentOut:
    raw_name = file.filename or "untitled.txt"
    filename = Path(raw_name).name or "untitled.txt"
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Supported file types are PDF, Markdown (.md), and TXT.",
        )
    raw = await file.read()
    if len(raw) > 10 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File exceeds 10MB upload limit.",
        )
    try:
        doc = ingest_bytes(db, filename=filename, raw=raw, source_group="upload")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _doc_to_out(doc)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: str, db: Annotated[Session, Depends(get_db)]) -> None:
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    db.delete(doc)
    db.commit()


@router.get("/benchmarks", response_model=BenchmarkSummary)
def get_benchmarks() -> BenchmarkSummary:
    settings = get_settings()
    artifact_path = settings.neptune_eval_artifact_path
    if not artifact_path.exists():
        raise HTTPException(status_code=404, detail="Evaluation artifact not found.")
    data = json.loads(artifact_path.read_text(encoding="utf-8"))
    return BenchmarkSummary(**data)


@router.post("/evals/capture", response_model=EvalCaptureOut, status_code=status.HTTP_201_CREATED)
def capture_eval_case(payload: EvalCaptureRequest) -> EvalCaptureOut:
    golden_path = get_settings().neptune_golden_dataset_path
    cases: list[dict[str, Any]] = []
    if golden_path.exists():
        cases = json.loads(golden_path.read_text(encoding="utf-8"))

    normalized = payload.query.strip().lower()
    for existing in cases:
        if str(existing.get("query", "")).strip().lower() == normalized:
            return EvalCaptureOut(id=str(existing["id"]), dataset_size=len(cases), added=False)

    new_id = f"captured-{len(cases) + 1:02d}"
    cases.append(
        {
            "id": new_id,
            "category": payload.category,
            "query": payload.query.strip(),
            "expected_doc": payload.expected_doc,
            "expected_keywords": payload.expected_keywords[:5],
            "should_refuse": payload.should_refuse,
        }
    )
    golden_path.write_text(json.dumps(cases, indent=2) + "\n", encoding="utf-8")
    return EvalCaptureOut(id=new_id, dataset_size=len(cases), added=True)


@router.post(
    "/chat/compare",
    response_model=CompareResponse,
    dependencies=[Depends(enforce_rate_limit)],
)
def compare_rag_strategies(
    payload: CompareRequest,
    db: Annotated[Session, Depends(get_db)],
) -> CompareResponse:
    runs = run_strategy_comparison(db=db, query=payload.query.strip(), scope=payload.scope)
    return CompareResponse(
        query=payload.query.strip(),
        results=[
            CompareStrategyResult(
                strategy_id=r.strategy_id,
                name=r.name,
                answer=r.answer,
                grounded=r.grounded,
                citations=[CitationItem(**c) for c in r.citations],
                conflicts=[ConflictItem(**c) for c in r.conflicts],
                latency_ms=r.latency_ms,
                estimated_tokens=r.estimated_tokens,
                steps=r.steps,
                verdict=r.verdict,
            )
            for r in runs
        ],
    )
