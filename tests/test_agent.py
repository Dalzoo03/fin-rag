from fastapi.testclient import TestClient

from app.agent import extract_clause_refs, run_agentic_rag
from app.chunker import Clause
from app.main import GeneratedAnswer, app, get_embed_fn, get_generate_fn
from app.retriever import SearchResult
from app.verifier import ABSTAIN_MESSAGE


def _clause(cid: str, text: str, source: str = "terms.pdf") -> Clause:
    return Clause(chunk_id=f"default:{source}:{cid}:p1-1:0", source=source, version="default",
                  clause_id=cid, title="", text=text, page_start=1, page_end=1)


class FakeRetriever:
    def __init__(self, hits: list[Clause], score: float = 0.9):
        self.hits, self.score, self.calls = hits, score, 0

    def search(self, query, top_k=5):
        self.calls += 1
        return [SearchResult(clause=c, rank_score=self.score, relevance_score=self.score, method="fake")
                for c in self.hits[:top_k]]


def test_extract_clause_refs_basic_and_dedup():
    assert extract_clause_refs("제7조에 의한 수수료는 제7조 및 제16조 제2항에 따른다") == ["제7조", "제16조"]


def test_extract_clause_refs_sub_article_and_whitespace():
    assert extract_clause_refs("제4조의2 및 제 7 조, 제 4 조 의 2") == ["제4조의2", "제7조"]


def test_extract_clause_refs_excludes_self():
    assert extract_clause_refs("제18조 본 조는 제16조를 따른다", exclude_clause_id="제18조") == ["제16조"]


def test_two_hop_crossref_fetches_referenced_clause_and_passes_gate():
    c16 = _clause("제16조", "중도해지 수수료는 해지금액의 1.5%로 한다.")
    c18 = _clause("제18조", "만기 전 해지 시 제16조 제2항에 의한 수수료를 부과한다.")
    other = _clause("제3조", "천재지변은 보상하지 않는다.")
    seen = {}

    def gen(ctx, q):
        seen["ctx"] = ctx
        return GeneratedAnswer(answer="수수료는 1.5%입니다.", cited_chunk_ids=[c16.chunk_id, c18.chunk_id],
                               found_in_doc=True)

    res = run_agentic_rag("만기 전 해지 수수료?", [c16, c18, other], FakeRetriever([c18]), gen)
    assert res.abstained is False and res.answer == "수수료는 1.5%입니다."
    assert "1.5%" in seen["ctx"]
    hops = [t for t in res.trace if t.tool == "get_clause"]
    assert hops[0].args["clause_id"] == "제16조" and hops[0].returned_chunk_ids == [c16.chunk_id]
    assert res.steps_used == 2


def test_without_crossref_hop_same_answer_would_fail_gate():
    # 제16조를 가져오지 못했다면 인용 불가 → 게이트 차단 (대조군)
    c18 = _clause("제18조", "만기 전 해지 시 제16조에 의한 수수료를 부과한다.")
    gen = lambda ctx, q: GeneratedAnswer(answer="수수료는 1.5%입니다.", cited_chunk_ids=[c18.chunk_id],
                                         found_in_doc=True)
    res = run_agentic_rag("수수료?", [c18], FakeRetriever([c18]), gen)
    assert res.abstained is True and res.answer == ABSTAIN_MESSAGE and res.citations == []


def test_circular_refs_terminate():
    c1 = _clause("제1조", "제2조에 따른다.")
    c2 = _clause("제2조", "제1조에 따른다.")
    gen = lambda ctx, q: GeneratedAnswer(answer="제1조와 제2조를 따릅니다.", cited_chunk_ids=[c1.chunk_id],
                                         found_in_doc=True)
    res = run_agentic_rag("q", [c1, c2], FakeRetriever([c1]), gen, max_steps=5)
    assert res.steps_used <= 5
    assert [t.args["clause_id"] for t in res.trace if t.tool == "get_clause"] == ["제2조"]


def test_chain_capped_by_max_steps():
    chain = [_clause(f"제{i}조", f"제{i + 1}조에 따른다.") for i in range(1, 10)]
    gen = lambda ctx, q: GeneratedAnswer(answer="x", cited_chunk_ids=[chain[0].chunk_id], found_in_doc=True)
    res = run_agentic_rag("q", chain, FakeRetriever([chain[0]]), gen, max_steps=3)
    assert res.steps_used == 3
    assert len([t for t in res.trace if t.tool == "get_clause"]) == 2


def test_abstains_after_one_step_when_retrieval_weak():
    c = _clause("제1조", "제2조에 따른다.")
    called = []
    res = run_agentic_rag("q", [c], FakeRetriever([c], score=0.05),
                          lambda ctx, q: called.append(1))
    assert res.abstained is True and res.steps_used == 1 and len(res.trace) == 1 and not called


def test_ask_agent_endpoint(monkeypatch):
    monkeypatch.setattr("app.main.load_data_dir", lambda _: [{"source": "terms.pdf", "page": 1, "text":
        "제16조(수수료)\n중도해지 수수료는 1.5%이다.\n제18조(해지)\n만기 전 해지는 제16조에 의한 수수료를 부과한다."}])
    app.dependency_overrides[get_embed_fn] = lambda: (lambda texts: [[1.0] for _ in texts])
    app.dependency_overrides[get_generate_fn] = lambda: (lambda ctx, q: GeneratedAnswer(
        answer="수수료는 1.5%입니다.", cited_chunk_ids=["default:terms.pdf:제16조:p1-1:0"], found_in_doc=True))
    try:
        res = TestClient(app).post("/ask/agent", json={"question": "만기 전 해지 수수료"})
    finally:
        app.dependency_overrides.clear()
    body = res.json()
    assert res.status_code == 200
    assert body["abstained"] is False and body["trace"][0]["tool"] == "search_clauses"
    assert body["steps_used"] >= 1
