"""Black-box tests cho chế độ BYOK (Bring Your Own Key) stateless của Homigo AI Agent."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from api.routes import app
from api.sse import stream_graph_events
from core import config as cfg
from core.llm import (
    bind_request_api_key,
    classify_llm_retry_delay,
    get_llm,
    get_request_api_key,
    is_invalid_api_key_error,
    reset_llm_cache,
    reset_request_api_key,
)
from core.session_store import PersistentSessionStore
from domain.schemas import AgentResponse, UserPreferenceState
from graph.builder import run_turn
from graph.tracing import TraceStore, redact_sensitive_data


FAKE_KEY_A = "AIzaSyFakeUserKeyAlpha1234567890123456789"
FAKE_KEY_B = "AIzaSyFakeUserKeyBravo9876543210987654321"


# =============================================================================
# Nhóm 1: Happy Path
# =============================================================================
def test_byok_get_llm_uses_gemini_defaults_and_bypasses_cache(monkeypatch):
    monkeypatch.setenv("REQUIRE_USER_API_KEY", "true")
    monkeypatch.delenv("GEMINI_MODEL_NAME", raising=False)
    monkeypatch.delenv("GEMINI_BASE_URL", raising=False)
    reset_llm_cache()

    tok = bind_request_api_key(f"  {FAKE_KEY_A}  ")
    try:
        m1 = get_llm()
        m2 = get_llm()
        assert m1 is not None and m2 is not None
        # Không cache object LLM khi chạy bằng user API key
        assert m1 is not m2
        assert m1.model_name == cfg.DEFAULT_GEMINI_MODEL == "gemini-3.5-flash-lite"
        assert str(m1.openai_api_base).rstrip("/") == cfg.DEFAULT_GEMINI_BASE_URL.rstrip("/")
        assert m1.openai_api_key.get_secret_value() == FAKE_KEY_A
    finally:
        reset_request_api_key(tok)


def test_byok_health_reports_requirement_and_default_model(monkeypatch):
    monkeypatch.setenv("REQUIRE_USER_API_KEY", "true")
    monkeypatch.delenv("GEMINI_MODEL_NAME", raising=False)
    client = TestClient(app)

    res = client.get("/api/v1/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["require_user_api_key"] is True
    assert data["default_model"] == "gemini-3.5-flash-lite"


def test_byok_chat_and_stream_forward_header_key_when_required(monkeypatch):
    monkeypatch.setenv("REQUIRE_USER_API_KEY", "true")
    captured_keys: list[str | None] = []

    def mock_run(user_message, conversation_history=None, session_id=None, api_key=None, **kwargs):
        captured_keys.append(api_key)
        return AgentResponse(
            session_id=session_id or "sid-byok",
            text_reply="Đã xử lý với key cá nhân.",
            rooms=[],
            current_preferences=UserPreferenceState(),
        )

    def mock_stream(user_message, conversation_history=None, session_id=None, api_key=None, **kwargs):
        captured_keys.append(api_key)
        yield 'event: message\ndata: {"type": "text_delta", "delta": "OK"}\n\n'
        yield 'event: complete\ndata: {"type": "complete", "text_reply": "OK"}\n\n'

    monkeypatch.setattr("api.routes.service.run", mock_run)
    monkeypatch.setattr("api.routes.service.run_stream", mock_stream)

    client = TestClient(app)
    r_chat = client.post(
        "/api/v1/chat",
        json={"message": "Tìm phòng gần UIT"},
        headers={"X-Gemini-Api-Key": f"  {FAKE_KEY_A}  "},
    )
    assert r_chat.status_code == 200

    r_stream = client.post(
        "/api/v1/chat/stream",
        json={"message": "Xin chào"},
        headers={"X-Gemini-Api-Key": FAKE_KEY_B},
    )
    assert r_stream.status_code == 200
    assert "text_delta" in r_stream.text
    assert captured_keys == [FAKE_KEY_A, FAKE_KEY_B]


# =============================================================================
# Nhóm 2: Boundary & Edge Cases
# =============================================================================
def test_byok_missing_or_blank_header_returns_401_when_required(monkeypatch):
    monkeypatch.setenv("REQUIRE_USER_API_KEY", "true")
    client = TestClient(app)

    for headers in ({}, {"X-Gemini-Api-Key": "   "}):
        r_chat = client.post("/api/v1/chat", json={"message": "Tìm phòng"}, headers=headers)
        assert r_chat.status_code == 401
        assert r_chat.json()["detail"]["code"] == "MISSING_API_KEY"

        r_stream = client.post("/api/v1/chat/stream", json={"message": "Tìm phòng"}, headers=headers)
        assert r_stream.status_code == 401
        assert r_stream.json()["detail"]["code"] == "MISSING_API_KEY"


def test_byok_get_llm_returns_none_when_required_and_no_request_key(monkeypatch):
    monkeypatch.setenv("REQUIRE_USER_API_KEY", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-server-should-not-be-used")
    reset_llm_cache()
    assert get_request_api_key() is None
    assert get_llm() is None


def test_byok_invalid_key_is_not_retried_and_sse_error_is_redacted():
    err = RuntimeError(f"Error code: 401 - API_KEY_INVALID for key={FAKE_KEY_A}")
    assert is_invalid_api_key_error(str(err)) is True
    assert classify_llm_retry_delay(err, attempt=0) is None

    class _FailGraph:
        def stream(self, state, stream_mode="updates"):
            raise RuntimeError(f"Error code: 401 - API key not valid: {FAKE_KEY_A}")
            yield {}

    events = list(stream_graph_events("test", "sid-err", graph=_FailGraph(), api_key=FAKE_KEY_A))
    raw = "".join(events)
    assert FAKE_KEY_A not in raw
    assert "INVALID_API_KEY" in raw
    assert ".env" not in raw
    assert get_request_api_key() is None

    class _QuotaGraph:
        def stream(self, state, stream_mode="updates"):
            raise RuntimeError(f"429 RESOURCE_EXHAUSTED GenerateRequestsPerDay {FAKE_KEY_B}")
            yield {}

    quota_events = list(stream_graph_events("test", "sid-q", graph=_QuotaGraph(), api_key=FAKE_KEY_B))
    quota_raw = "".join(quota_events)
    assert FAKE_KEY_B not in quota_raw
    assert "QUOTA_EXCEEDED" in quota_raw
    assert ".env" not in quota_raw
    assert get_request_api_key() is None


def test_byok_chat_endpoint_maps_401_and_429_without_leaking_key(monkeypatch):
    monkeypatch.setenv("REQUIRE_USER_API_KEY", "true")
    client = TestClient(app)

    def raise_invalid(*args, **kwargs):
        raise RuntimeError(f"Error code: 403 - PERMISSION_DENIED with {FAKE_KEY_A}")

    monkeypatch.setattr("api.routes.service.run", raise_invalid)
    r1 = client.post(
        "/api/v1/chat",
        json={"message": "Xin chào"},
        headers={"X-Gemini-Api-Key": FAKE_KEY_A},
    )
    assert r1.status_code == 401
    assert r1.json()["detail"]["code"] == "INVALID_API_KEY"
    assert FAKE_KEY_A not in r1.text

    def raise_quota(*args, **kwargs):
        raise RuntimeError(f"429 quota exceeded for key {FAKE_KEY_B}")

    monkeypatch.setattr("api.routes.service.run", raise_quota)
    r2 = client.post(
        "/api/v1/chat",
        json={"message": "Xin chào"},
        headers={"X-Gemini-Api-Key": FAKE_KEY_B},
    )
    assert r2.status_code == 429
    assert r2.json()["detail"]["code"] == "QUOTA_EXCEEDED"
    assert FAKE_KEY_B not in r2.text


# =============================================================================
# Nhóm 3: State Mutation & Isolation
# =============================================================================
def test_byok_contextvar_isolated_and_cleaned_up_on_success_and_error(monkeypatch):
    monkeypatch.setenv("REQUIRE_USER_API_KEY", "true")
    seen_inside: list[tuple[str | None, str | None]] = []

    class _RecordingGraph:
        def invoke(self, state, config=None):
            m = get_llm()
            seen_inside.append((get_request_api_key(), m.openai_api_key.get_secret_value() if m else None))
            return {"final_response": AgentResponse(session_id="s1", text_reply="ok")}

    class _BoomGraph:
        def invoke(self, state, config=None):
            seen_inside.append((get_request_api_key(), None))
            raise RuntimeError("boom")

    run_turn(_RecordingGraph(), "hi A", session_id="s1", api_key=FAKE_KEY_A)
    assert get_request_api_key() is None
    run_turn(_RecordingGraph(), "hi B", session_id="s2", api_key=FAKE_KEY_B)
    assert get_request_api_key() is None

    try:
        run_turn(_BoomGraph(), "boom", session_id="s3", api_key=FAKE_KEY_A)
    except RuntimeError:
        pass
    assert get_request_api_key() is None
    assert seen_inside == [
        (FAKE_KEY_A, FAKE_KEY_A),
        (FAKE_KEY_B, FAKE_KEY_B),
        (FAKE_KEY_A, None),
    ]


def test_byok_default_deps_agent_not_cached_for_user_keys(monkeypatch):
    from graph.deps import default_deps
    import langchain.agents as lc_agents

    created_keys: list[str] = []

    def fake_create_agent(*, model, tools, system_prompt, middleware):
        key_val = model.openai_api_key.get_secret_value()
        created_keys.append(key_val)
        return {"model_key": key_val, "token": object()}

    monkeypatch.setattr(lc_agents, "create_agent", fake_create_agent)
    deps = default_deps()
    assert deps.decision_agent is not None

    t1 = bind_request_api_key(FAKE_KEY_A)
    try:
        a1 = deps.decision_agent()
    finally:
        reset_request_api_key(t1)

    t2 = bind_request_api_key(FAKE_KEY_B)
    try:
        a2 = deps.decision_agent()
    finally:
        reset_request_api_key(t2)

    assert a1 is not a2
    assert a1["model_key"] == FAKE_KEY_A
    assert a2["model_key"] == FAKE_KEY_B
    assert created_keys == [FAKE_KEY_A, FAKE_KEY_B]


# =============================================================================
# Nhóm 4: Zero Persistence & Redaction
# =============================================================================
def test_byok_never_persists_api_key_in_trace_or_session_db(tmp_path: Path):
    redacted = redact_sensitive_data(
        {"X-Gemini-Api-Key": FAKE_KEY_A, "msg": f"oops {FAKE_KEY_B}"}
    )
    assert redacted["X-Gemini-Api-Key"] == "[REDACTED_API_KEY]"
    assert FAKE_KEY_A not in json.dumps(redacted)
    assert FAKE_KEY_B not in json.dumps(redacted)

    db_path = tmp_path / "sessions_test.db"
    store = PersistentSessionStore(db_path)
    sess = store.get_or_create_session("byok-session")
    store.commit_turn(sess, "Tìm phòng gần UIT", "Đã tìm thấy 3 phòng.", [], searched=True)

    trace_store = TraceStore(session_id="byok-session", persist=False)
    trace_store.append({"type": "debug", "headers": {"x-gemini-api-key": FAKE_KEY_A}, "note": FAKE_KEY_B})
    snap_text = json.dumps(trace_store.snapshot(), ensure_ascii=False)
    assert FAKE_KEY_A not in snap_text
    assert FAKE_KEY_B not in snap_text

    conn = sqlite3.connect(str(db_path))
    try:
        dump = "\n".join(conn.iterdump())
    finally:
        conn.close()
    assert FAKE_KEY_A not in dump
    assert FAKE_KEY_B not in dump
