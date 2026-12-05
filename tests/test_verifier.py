from app.chunker import Clause
from app.retriever import SearchResult
from app.verifier import should_abstain, verify_grounded_answer


def _chunks() -> dict[str, Clause]:
    c1 = Clause(chunk_id="v1:a.pdf:제12조:p3-3:0", source="a.pdf", version="v1", clause_id="제12조", title="중도해지", text="수수료는 1.5%이다.", page_start=3, page_end=3)
    c2 = Clause(chunk_id="v1:b.pdf:제12조:p3-3:1", source="b.pdf", version="v1", clause_id="제12조", title="중도해지", text="수수료는 2.5%이다.", page_start=3, page_end=3)
    return {c1.chunk_id: c1, c2.chunk_id: c2}


def test_should_abstain_uses_relevance_score():
    c1 = next(iter(_chunks().values()))
    abstain, _ = should_abstain([SearchResult(clause=c1, rank_score=0.03, relevance_score=0.05, method="hybrid")], min_relevance=0.2)
    assert abstain is True


def test_rejects_unknown_chunk_id():
    res = verify_grounded_answer("수수료는 1.5%입니다.", ["v1:other.pdf:제12조:p3-3:9"], _chunks())
    assert res.passed is False
    assert res.invalid_chunk_ids == ["v1:other.pdf:제12조:p3-3:9"]


def test_checks_numbers_only_against_cited_chunks():
    chunks = _chunks()
    # c1만 인용했는데 c2에만 있는 2.5%를 답변에 쓴 경우 → 실패해야 함
    res = verify_grounded_answer("수수료는 2.5%입니다.", ["v1:a.pdf:제12조:p3-3:0"], chunks)
    assert res.passed is False
    assert "2.5%" in res.unverified_numbers


def test_passes_and_resolves_citations_when_grounded():
    chunks = _chunks()
    res = verify_grounded_answer("수수료는 1.5%입니다.", ["v1:a.pdf:제12조:p3-3:0"], chunks)
    assert res.passed is True
    assert res.resolved_citations == ["a.pdf (v1) p.3 제12조"]


def _unit_chunk() -> dict[str, Clause]:
    c = Clause(chunk_id="v1:a.pdf:제30조:p5-5:0", source="a.pdf", version="v1", clause_id="제30조", title="대기기간",
               text="대기기간 30일, 수수료 1.5%를 적용한다.", page_start=5, page_end=5)
    return {c.chunk_id: c}


def test_numbers_are_compared_with_units():
    chunks = _unit_chunk()
    cid = next(iter(chunks))
    for bad, token in [("대기기간은 30년입니다.", "30년"), ("수수료는 1.5원입니다.", "1.5원"), ("한도는 30억원입니다.", "30억원")]:
        res = verify_grounded_answer(bad, [cid], chunks)
        assert res.passed is False, bad
        assert token in res.unverified_numbers
    assert verify_grounded_answer("대기기간 30일, 수수료 1.5%입니다.", [cid], chunks).passed is True


def test_percent_is_not_dropped():
    chunks = _unit_chunk()
    res = verify_grounded_answer("수수료는 1.5입니다.", [next(iter(chunks))], chunks)
    assert res.passed is False


def test_clause_numbers_are_not_financial_numbers():
    from app.verifier import extract_numbers
    assert extract_numbers("제30조에 따라 1,000 원과 1.5 %를 적용") == {"1000원", "1.5%"}
    # 근거에 30일이 있어도 답변의 '제30조'는 수치로 취급되지 않고, 근거의 '제30조'가 '30'을 허용하지도 않음
    chunks = _unit_chunk()
    cid = next(iter(chunks))
    assert verify_grounded_answer("제30조에 따라 수수료는 1.5%입니다.", [cid], chunks).passed is True
    assert verify_grounded_answer("기간은 30입니다.", [cid], chunks).passed is False


def test_sign_is_preserved_in_numbers():
    from app.verifier import extract_numbers
    assert extract_numbers("금리 -1.5% 조정, 가산 +0.3%p, 기간 2026-01") >= {"-1.5%", "+0.3%p"}
    c = Clause(chunk_id="v1:a.pdf:제2조:p1-1:0", source="a.pdf", version="v1", clause_id="제2조", title="금리",
               text="기준금리 대비 -1.5%를 적용한다.", page_start=1, page_end=1)
    chunks = {c.chunk_id: c}
    res = verify_grounded_answer("금리는 1.5%입니다.", [c.chunk_id], chunks)
    assert res.passed is False and "1.5%" in res.unverified_numbers
    assert verify_grounded_answer("금리는 -1.5%입니다.", [c.chunk_id], chunks).passed is True
