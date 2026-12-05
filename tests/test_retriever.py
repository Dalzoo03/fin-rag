from app.chunker import Clause
from app.retriever import BM25Retriever, HybridRetriever, VectorRetriever


def _sample_clauses() -> list[Clause]:
    return [
        Clause(chunk_id="v1:a.pdf:제1조:p1-1:0", source="a.pdf", version="v1", clause_id="제1조", title="목적", text="이 약관은 예금 거래를 규정한다.", page_start=1, page_end=1),
        Clause(chunk_id="v1:a.pdf:제12조:p3-3:1", source="a.pdf", version="v1", clause_id="제12조", title="중도해지 수수료", text="중도해지 시 수수료 1.5%를 부과한다.", page_start=3, page_end=3),
        Clause(chunk_id="v1:a.pdf:제15조:p4-4:2", source="a.pdf", version="v1", clause_id="제15조", title="면책", text="천재지변으로 인한 손해는 보상하지 않는다.", page_start=4, page_end=4),
    ]


def test_bm25_finds_exact_clause_and_returns_zero_for_unrelated():
    retriever = BM25Retriever(_sample_clauses())
    hit = retriever.search("제12조 중도해지 수수료", top_k=2)
    assert hit[0].clause.clause_id == "제12조"
    assert hit[0].relevance_score > 0

    miss = retriever.search("우주선 발사 비용", top_k=2)
    assert miss[0].relevance_score == 0.0


def test_hybrid_keeps_raw_relevance_separate_from_rrf_rank_score():
    def fake_embed(texts: list[str]) -> list[list[float]]:
        return [[1.0 if "수수료" in t else 0.0, 1.0 if "면책" in t else 0.0] for t in texts]

    retriever = HybridRetriever(_sample_clauses(), embed_fn=fake_embed)
    results = retriever.search("중도해지 수수료", top_k=2)
    assert results[0].clause.clause_id == "제12조"
    assert results[0].method == "hybrid"
    assert results[0].rank_score != results[0].relevance_score
    assert results[0].relevance_score >= 0.9


def test_tokenize_keeps_clause_ids_and_normalizes_numbers():
    from app.retriever import tokenize
    toks = tokenize("제12조 수수료 1,000원 및 1.5 %")
    assert "제12조" in toks and "1000원" in toks and "1.5%" in toks
    assert "12" not in toks and "제" not in toks and "조" not in toks
    assert tokenize("제 12 조")[0] == "제12조"


def test_make_openai_embed_fn_uses_base_url_and_ollama_default_key(monkeypatch):
    import openai
    from app.retriever import make_openai_embed_fn

    captured = {}

    class FakeOpenAI:
        def __init__(self, api_key=None, base_url=None):
            captured.update(api_key=api_key, base_url=base_url)

    monkeypatch.setattr(openai, "OpenAI", FakeOpenAI)
    make_openai_embed_fn("", model="bge-m3", base_url="http://localhost:11434/v1")
    assert captured == {"api_key": "ollama", "base_url": "http://localhost:11434/v1"}

    make_openai_embed_fn("sk-real")
    assert captured == {"api_key": "sk-real", "base_url": None}


def test_make_openai_embed_fn_treats_whitespace_base_url_as_unset(monkeypatch):
    import openai
    from app.retriever import make_openai_embed_fn

    captured = {}

    class FakeOpenAI:
        def __init__(self, api_key=None, base_url=None):
            captured.update(api_key=api_key, base_url=base_url)

    monkeypatch.setattr(openai, "OpenAI", FakeOpenAI)
    make_openai_embed_fn(" sk-real ", base_url="   ")
    assert captured == {"api_key": "sk-real", "base_url": None}
