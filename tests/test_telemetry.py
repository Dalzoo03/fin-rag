import json

from fastapi.testclient import TestClient

from app.main import GeneratedAnswer, app, get_embed_fn, get_generate_fn
from app.telemetry import RequestTrace, TraceStore, trace_store

SECRET_Q = "비밀질문-만기 전 해지 수수료"
SECRET_DOC = "제16조(수수료)\n중도해지 수수료는 1.5%이다.\n제18조(해지)\n만기 전 해지는 제16조에 의한 수수료를 부과한다."


def _trace(endpoint="/ask", latency=10.0, abstained=False, passed=True):
    return RequestTrace(endpoint=endpoint, latency_ms=latency, abstained=abstained, verification_passed=passed)


def test_trace_store_summary_aggregates():
    s = TraceStore()
    s.record(_trace(latency=10))
    s.record(_trace(latency=30, abstained=True, passed=False))
    s.record(_trace(endpoint="/ask/agent", latency=20))
    m = s.summary()
    assert m["total_requests"] == 3 and m["avg_latency_ms"] == 20.0
    assert abs(m["pass_rate"] - 2 / 3) < 1e-9 and abs(m["abstain_rate"] - 1 / 3) < 1e-9
    assert m["by_endpoint"]["/ask"]["total_requests"] == 2 and m["by_endpoint"]["/ask"]["abstain_rate"] == 0.5
    s.clear()
    assert s.summary()["total_requests"] == 0


def test_trace_store_ring_buffer_limit():
    s = TraceStore(maxlen=3)
    for i in range(5):
        s.record(_trace(latency=i))
    assert [t.latency_ms for t in s.traces()] == [2, 3, 4]


def test_trace_store_writes_jsonl_from_env(tmp_path, monkeypatch):
    log = tmp_path / "traces.jsonl"
    monkeypatch.setenv("FIN_RAG_TRACE_LOG", str(log))
    s = TraceStore()
    s.record(_trace())
    s.record(_trace(endpoint="/compare"))
    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    assert [r["endpoint"] for r in rows] == ["/ask", "/compare"]
    assert set(rows[0]) == set(RequestTrace.model_fields)


def _setup(monkeypatch, tmp_path):
    log = tmp_path / "traces.jsonl"
    monkeypatch.setenv("FIN_RAG_TRACE_LOG", str(log))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-test-key")
    monkeypatch.setattr("app.main.load_data_dir", lambda _: [{"source": "terms.pdf", "page": 1, "text": SECRET_DOC}])
    app.dependency_overrides[get_embed_fn] = lambda: (lambda texts: [[1.0] for _ in texts])
    app.dependency_overrides[get_generate_fn] = lambda: (lambda ctx, q: GeneratedAnswer(
        answer="수수료는 1.5%입니다.", cited_chunk_ids=["default:terms.pdf:제16조:p1-1:0"], found_in_doc=True))
    trace_store.clear()
    return log


def test_metrics_endpoint_after_ask_and_agent(monkeypatch, tmp_path):
    log = _setup(monkeypatch, tmp_path)
    try:
        client = TestClient(app)
        assert client.post("/ask", json={"question": SECRET_Q}).status_code == 200
        assert client.post("/ask/agent", json={"question": SECRET_Q}).status_code == 200
        # 근거 없는 답변 → 보류
        app.dependency_overrides[get_generate_fn] = lambda: (lambda ctx, q: GeneratedAnswer(
            answer="모름", cited_chunk_ids=[], found_in_doc=False))
        assert client.post("/ask", json={"question": SECRET_Q}).json()["abstained"] is True
        m = client.get("/metrics").json()
    finally:
        app.dependency_overrides.clear()
        trace_store.clear()
    assert m["total_requests"] == 3 and m["avg_latency_ms"] > 0
    assert m["by_endpoint"]["/ask"]["total_requests"] == 2
    assert m["by_endpoint"]["/ask"]["abstain_rate"] == 0.5
    assert m["by_endpoint"]["/ask/agent"]["total_requests"] == 1
    assert abs(m["abstain_rate"] - 1 / 3) < 1e-9
    # 프라이버시: 질문·문서 원문·API 키가 트레이스에 남지 않는다.
    content = log.read_text(encoding="utf-8")
    assert len(content.splitlines()) == 3
    for secret in (SECRET_Q, "중도해지 수수료는", "sk-secret-test-key", "1.5%"):
        assert secret not in content
