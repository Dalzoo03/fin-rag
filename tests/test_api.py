from fastapi.testclient import TestClient
from app.main import GeneratedAnswer, app, get_embed_fn, get_generate_fn
from app.verifier import ABSTAIN_MESSAGE

client = TestClient(app)


def test_health():
    res = client.get("/health")
    assert res.status_code == 200


def test_compare_rejects_missing_pdf():
    res = client.post("/compare", json={"old_pdf": "missing1.pdf", "new_pdf": "missing2.pdf", "question": "수수료 변경?"})
    assert res.status_code == 400


def test_ask_blocks_unverified_answer_with_abstain_message(monkeypatch):
    monkeypatch.setattr("app.main.load_data_dir", lambda _: [
        {"source": "terms.pdf", "page": 1, "text": "제1조(수수료)\n중도해지 수수료는 1.5%이다."}
    ])
    app.dependency_overrides[get_embed_fn] = lambda: (lambda texts: [[1.0] for _ in texts])
    app.dependency_overrides[get_generate_fn] = lambda: (
        lambda ctx, q: GeneratedAnswer(answer="수수료는 9.9%입니다.", cited_chunk_ids=["default:terms.pdf:제1조:p1-1:0"], found_in_doc=True)
    )
    try:
        res = client.post("/ask", json={"question": "중도해지 수수료?"})
        body = res.json()
        assert res.status_code == 200
        assert body["abstained"] is True
        assert body["found_in_doc"] is False
        assert body["answer"] == ABSTAIN_MESSAGE
    finally:
        app.dependency_overrides.clear()


# --- 추가 회귀 테스트 (Review Focus) ---

PAGES = [{"source": "terms.pdf", "page": 1, "text": "제1조(수수료)\n중도해지 수수료는 1.5%이다.\n제2조(이자)\n우대 이자율은 3.0%이다.\n제3조(면책)\n천재지변은 보상하지 않는다."}]


def _ask(monkeypatch, answer, cited):
    monkeypatch.setattr("app.main.load_data_dir", lambda _: PAGES)
    app.dependency_overrides[get_embed_fn] = lambda: (lambda texts: [[1.0] for _ in texts])
    app.dependency_overrides[get_generate_fn] = lambda: (
        lambda ctx, q: GeneratedAnswer(answer=answer, cited_chunk_ids=cited, found_in_doc=True))
    try:
        return client.post("/ask", json={"question": "수수료와 이자"}).json()
    finally:
        app.dependency_overrides.clear()


def test_ask_blocks_number_from_retrieved_but_uncited_chunk(monkeypatch):
    # 제2조도 검색 결과에 있지만 제1조만 인용 → 제2조의 3.0%는 차단
    body = _ask(monkeypatch, "수수료 1.5%, 이자 3.0%입니다.", ["default:terms.pdf:제1조:p1-1:0"])
    assert body["abstained"] is True
    assert body["answer"] == ABSTAIN_MESSAGE
    assert "3.0%" in body["verification"]["unverified_numbers"]


def test_ask_passes_grounded_answer_with_server_resolved_citation(monkeypatch):
    body = _ask(monkeypatch, "수수료는 1.5%입니다.", ["default:terms.pdf:제1조:p1-1:0"])
    assert body["abstained"] is False
    assert body["found_in_doc"] is True
    assert body["citations"] == ["terms.pdf (default) p.1 제1조"]


def test_compare_rejects_path_outside_data_dir():
    res = client.post("/compare", json={"old_pdf": "../README.md", "new_pdf": "../../etc/passwd", "question": "q"})
    assert res.status_code == 400


def test_compare_verifies_against_diff_chunks(monkeypatch, tmp_path):
    (tmp_path / "old.pdf").write_bytes(b"x")
    (tmp_path / "new.pdf").write_bytes(b"x")
    monkeypatch.setattr("app.main.DATA_DIR", tmp_path)
    texts = {"old.pdf": "제10조(중도해지 수수료)\n중도해지 수수료는 1.5%로 한다.",
             "new.pdf": "제10조(정의)\n용어 정의\n제11조(중도해지 수수료)\n중도해지 수수료는 2.0%로 한다."}
    monkeypatch.setattr("app.main.extract_pages", lambda p: [{"source": p.name, "page": 1, "text": texts[p.name]}])
    seen = {}

    def gen(ctx, q):
        seen["ctx"] = ctx
        return GeneratedAnswer(answer="수수료가 1.5%에서 2.0%로 인상되었습니다.",
                               cited_chunk_ids=["old:old.pdf:제10조:p1-1:0", "new:new.pdf:제11조:p1-1:1"], found_in_doc=True)

    app.dependency_overrides[get_generate_fn] = lambda: gen
    try:
        body = client.post("/compare", json={"old_pdf": "old.pdf", "new_pdf": "new.pdf", "question": "수수료 변경?"}).json()
    finally:
        app.dependency_overrides.clear()
    assert body["abstained"] is False, body
    assert any(d["status"] == "modified" for d in body["diffs"])
    assert "new:new.pdf:제11조:p1-1:1" in seen["ctx"]


def test_require_api_key_falls_back_to_ollama_when_base_url_set(monkeypatch):
    from app.main import _require_api_key

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_BASE_URL", "http://localhost:11434/v1")
    assert _require_api_key() == "ollama"


def test_require_api_key_raises_500_without_key_or_base_url(monkeypatch):
    import pytest
    from fastapi import HTTPException
    from app.main import _require_api_key

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    with pytest.raises(HTTPException) as e:
        _require_api_key()
    assert e.value.status_code == 500


def test_embed_fn_passes_base_url_and_embed_model(monkeypatch):
    captured = {}

    def fake_make(api_key, model="text-embedding-3-small", base_url=None):
        captured.update(api_key=api_key, model=model, base_url=base_url)
        return lambda texts: [[1.0] for _ in texts]

    monkeypatch.setattr("app.main.make_openai_embed_fn", fake_make)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_BASE_URL", "http://localhost:11434/v1")
    monkeypatch.setenv("OPENAI_EMBED_MODEL", "bge-m3")
    assert get_embed_fn()(["a"]) == [[1.0]]
    assert captured == {"api_key": "ollama", "model": "bge-m3", "base_url": "http://localhost:11434/v1"}


def test_whitespace_base_url_is_treated_as_unset(monkeypatch):
    import pytest
    from fastapi import HTTPException
    from app.main import _require_api_key

    monkeypatch.setenv("OPENAI_API_KEY", "  ")
    monkeypatch.setenv("OPENAI_BASE_URL", "   ")
    with pytest.raises(HTTPException):
        _require_api_key()


def test_parse_generated_answer_variants():
    import pytest
    from app.main import parse_generated_answer

    body = '{"answer": "연 3.0%입니다.", "cited_chunk_ids": ["c1"], "found_in_doc": true}'
    for raw in (body, f"```json\n{body}\n```", f"답변은 다음과 같습니다:\n{body}\n이상입니다."):
        gen = parse_generated_answer(raw)
        assert gen.answer == "연 3.0%입니다." and gen.cited_chunk_ids == ["c1"] and gen.found_in_doc
    for bad in ("JSON 없음", '{"answer": "x", "found_in_doc": }'):
        with pytest.raises(ValueError):
            parse_generated_answer(bad)


def test_generate_fallback_calls_create_with_json_instruction(monkeypatch):
    import sys
    import types
    from unittest.mock import MagicMock

    from app.main import JSON_ONLY_INSTRUCTION, get_generate_fn

    client = MagicMock()
    client.beta.chat.completions.parse.side_effect = RuntimeError("json_schema unsupported")
    client.chat.completions.create.return_value.choices = [MagicMock(message=MagicMock(
        content='```json\n{"answer": "a", "cited_chunk_ids": ["c1"], "found_in_doc": true}\n```'))]
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=lambda **kw: client))
    monkeypatch.setenv("OPENAI_API_KEY", "test")

    gen = get_generate_fn()("ctx", "q")

    assert gen.cited_chunk_ids == ["c1"] and gen.found_in_doc
    system = client.chat.completions.create.call_args.kwargs["messages"][0]
    assert system["role"] == "system" and JSON_ONLY_INSTRUCTION in system["content"]
