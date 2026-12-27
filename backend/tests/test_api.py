from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.rate_limit import get_rate_limiter
from app.db.session import get_session_factory, init_db, reset_engine
from app.main import create_app
from app.services.ingestion import seed_default_corpus
from app.services.llm import REFUSAL_MESSAGE


@pytest.fixture()
def client(tmp_path: Path):
    db_path = tmp_path / "test_neptune.db"
    reset_engine(f"sqlite:///{db_path.as_posix()}")
    init_db()
    factory = get_session_factory()
    db = factory()
    try:
        seed_default_corpus(db)
    finally:
        db.close()

    get_rate_limiter().reset()
    app = create_app()
    with TestClient(app) as test_client:
        yield test_client


def _parse_sse(raw_text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    current_event = "message"
    for line in raw_text.splitlines():
        if line.startswith("event: "):
            current_event = line.removeprefix("event: ").strip()
        elif line.startswith("data: "):
            payload = json.loads(line.removeprefix("data: ").strip())
            events.append((current_event, payload))
    return events


def test_health_and_seeded_corpus(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"
    assert "X-Request-ID" in res.headers
    assert "X-Process-Time-Ms" in res.headers

    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready", "database": "ok"}

    docs = client.get("/api/documents")
    assert docs.status_code == 200
    data = docs.json()
    assert len(data) >= 4
    assert all(d["source_group"] == "corpus" for d in data)


def test_sse_grounded_query_and_thread_persistence(client: TestClient) -> None:
    resp = client.post(
        "/api/chat/stream",
        json={
            "query": "How does Reciprocal Rank Fusion combine dense and sparse search?",
            "web_fallback_enabled": False,
            "scope": "all",
        },
    )
    assert resp.status_code == 200
    events = _parse_sse(resp.text)
    event_names = [e[0] for e in events]

    assert "thread" in event_names
    assert "node_start" in event_names
    assert "node_end" in event_names
    assert "citations" in event_names
    assert "token" in event_names
    assert "done" in event_names

    done_payload = [p for name, p in events if name == "done"][0]
    assert done_payload["grounded"] is True
    thread_id = done_payload["thread_id"]

    thread_resp = client.get(f"/api/threads/{thread_id}")
    assert thread_resp.status_code == 200
    thread_data = thread_resp.json()
    assert len(thread_data["messages"]) == 2
    assert thread_data["messages"][1]["grounded"] is True
    assert len(thread_data["messages"][1]["citations"]) >= 1


def test_unanswerable_query_triggers_honest_refusal(client: TestClient) -> None:
    resp = client.post(
        "/api/chat/stream",
        json={
            "query": "What was the exact Q3 revenue of Acme Quantum Rockets in 1998?",
            "web_fallback_enabled": False,
            "scope": "all",
        },
    )
    assert resp.status_code == 200
    events = _parse_sse(resp.text)
    tokens = "".join(p["text"] for name, p in events if name == "token")
    done_payload = [p for name, p in events if name == "done"][0]

    assert done_payload["grounded"] is False
    assert REFUSAL_MESSAGE in tokens


def test_document_upload_scope_and_delete(client: TestClient) -> None:
    content = b"# Custom Runbook\n\n## Failover Protocol\nRotate primary shard keys every 24 hours."
    upload = client.post(
        "/api/documents",
        files={"file": ("runbook.md", content, "text/markdown")},
    )
    assert upload.status_code == 201
    doc = upload.json()
    assert doc["source_group"] == "upload"
    assert doc["chunk_count"] >= 1

    stream = client.post(
        "/api/chat/stream",
        json={
            "query": "How often should primary shard keys rotate in the failover protocol?",
            "web_fallback_enabled": False,
            "scope": "uploads",
        },
    )
    assert stream.status_code == 200
    tokens = "".join(p["text"] for name, p in _parse_sse(stream.text) if name == "token")
    assert "24 hours" in tokens

    delete_res = client.delete(f"/api/documents/{doc['id']}")
    assert delete_res.status_code == 204


def test_document_scoped_explain_thread_flow(client: TestClient) -> None:
    content = (
        b"# Edge Cache Architecture\n\n"
        b"## Invalidation Rules\n"
        b"Stale cache entries expire via TTL=45s and active purge webhooks.\n\n"
        b"## Circuit Breaker\n"
        b"If origin error rate exceeds 5%, serve stale-while-revalidate for 120s.\n"
    )
    upload = client.post(
        "/api/documents",
        files={"file": ("edge-cache.md", content, "text/markdown")},
    )
    assert upload.status_code == 201
    doc = upload.json()

    stream = client.post(
        "/api/chat/stream",
        json={
            "query": f"Explain {doc['title']} — summarize its key sections and takeaways.",
            "document_id": doc["id"],
            "web_fallback_enabled": False,
            "scope": "uploads",
        },
    )
    assert stream.status_code == 200
    events = _parse_sse(stream.text)
    done_payload = [p for name, p in events if name == "done"][0]
    tokens = "".join(p["text"] for name, p in events if name == "token")

    assert done_payload["grounded"] is True
    assert "Edge Cache Architecture" in tokens
    assert "Invalidation Rules" in tokens

    thread_detail = client.get(f"/api/threads/{done_payload['thread_id']}").json()
    assert thread_detail["document_id"] == doc["id"]


def test_multiturn_followup_uses_conversation_history(client: TestClient) -> None:
    turn1 = client.post(
        "/api/chat/stream",
        json={
            "query": "How does Reciprocal Rank Fusion combine dense and sparse search?",
            "web_fallback_enabled": False,
            "scope": "all",
        },
    )
    assert turn1.status_code == 200
    done1 = [p for name, p in _parse_sse(turn1.text) if name == "done"][0]
    thread_id = done1["thread_id"]

    # Follow-up relies on pronoun "it" referring to RRF from turn 1
    turn2 = client.post(
        "/api/chat/stream",
        json={
            "query": "What smoothing constant k does it use?",
            "thread_id": thread_id,
            "web_fallback_enabled": False,
            "scope": "all",
        },
    )
    assert turn2.status_code == 200
    events2 = _parse_sse(turn2.text)
    done2 = [p for name, p in events2 if name == "done"][0]
    tokens2 = "".join(p["text"] for name, p in events2 if name == "token")

    assert done2["grounded"] is True
    assert "60" in tokens2


def test_cross_doc_conflict_detection_on_runbooks(client: TestClient) -> None:
    resp = client.post(
        "/api/chat/stream",
        json={
            "query": "What is the edge cache TTL and database failover timeout in the runbook?",
            "web_fallback_enabled": False,
            "scope": "all",
        },
    )
    assert resp.status_code == 200
    events = _parse_sse(resp.text)
    conflict_events = [p for name, p in events if name == "conflicts"]
    done_payload = [p for name, p in events if name == "done"][0]

    assert done_payload["grounded"] is True
    assert len(conflict_events) == 1
    assert len(conflict_events[0]["items"]) >= 1


def test_capture_eval_case_endpoint(client: TestClient, tmp_path: Path, monkeypatch) -> None:
    from app.core.config import get_settings

    temp_golden = tmp_path / "golden.json"
    temp_golden.write_text("[]", encoding="utf-8")
    monkeypatch.setattr(get_settings(), "neptune_golden_dataset_path", temp_golden)

    res = client.post(
        "/api/evals/capture",
        json={
            "query": "What is the Raft election timeout?",
            "category": "direct_lookup",
            "expected_doc": "distributed-consensus-raft.md",
            "expected_keywords": ["150ms", "300ms"],
            "should_refuse": False,
        },
    )
    assert res.status_code == 201
    assert res.json()["added"] is True
    assert res.json()["dataset_size"] == 1

    # Duplicate query does not add a second entry
    dup = client.post(
        "/api/evals/capture",
        json={"query": "What is the Raft election timeout?"},
    )
    assert dup.status_code == 201
    assert dup.json()["added"] is False
    assert dup.json()["dataset_size"] == 1


def test_compare_endpoint_returns_four_rag_architectures(client: TestClient) -> None:
    res = client.post(
        "/api/chat/compare",
        json={
            "query": "What was the Q3 revenue of Acme Quantum Rockets in 1998?",
            "scope": "all",
        },
    )
    assert res.status_code == 200
    body = res.json()
    results = body["results"]
    assert len(results) == 4
    by_id = {r["strategy_id"]: r for r in results}
    assert set(by_id) == {"naive_dense", "hybrid_rerank", "long_context", "agentic_rag"}
    assert by_id["agentic_rag"]["grounded"] is False
    assert by_id["agentic_rag"]["verdict"] == "Safely Refused"
