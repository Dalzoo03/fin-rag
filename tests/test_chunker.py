from app.chunker import Clause, split_by_length, split_into_clauses


def test_split_into_clauses_merges_across_pages_same_document():
    pages = [
        {"source": "terms.pdf", "page": 1, "text": "제1조(목적)\n이 약관은...\n제2조(중도해지)\n해지 시 수수료는"},
        {"source": "terms.pdf", "page": 2, "text": "1.5%로 한다.\n제3조(면책)\n천재지변은 제외한다."},
    ]
    clauses = split_into_clauses(pages, version="v1")
    assert [c.clause_id for c in clauses] == ["제1조", "제2조", "제3조"]
    assert clauses[1].page_start == 1 and clauses[1].page_end == 2
    assert "1.5%" in clauses[1].text
    assert len({c.chunk_id for c in clauses}) == 3


def test_split_into_clauses_breaks_on_document_boundary():
    pages = [
        {"source": "doc_a.pdf", "page": 1, "text": "제1조(목적)\nA 문서 내용"},
        {"source": "doc_b.pdf", "page": 1, "text": "제1조(목적)\nB 문서 내용"},
    ]
    clauses = split_into_clauses(pages, version="v1")
    assert len(clauses) == 2
    assert clauses[0].source == "doc_a.pdf"
    assert clauses[1].source == "doc_b.pdf"
    assert clauses[0].chunk_id != clauses[1].chunk_id


def test_split_into_clauses_fallback_when_no_pattern():
    pages = [{"source": "plain.pdf", "page": 1, "text": "조항 번호가 없는 일반 안내문입니다."}]
    clauses = split_into_clauses(pages)
    assert len(clauses) == 1
    assert clauses[0].clause_id == "p.1"


def test_split_by_length_keeps_document_and_page_metadata():
    pages = [{"source": "terms.pdf", "page": 2, "text": "가" * 1200}]
    chunks = split_by_length(pages, chunk_size=500, overlap=100, version="v1")
    assert len(chunks) == 3
    assert all(isinstance(c, Clause) and c.page_start == 2 for c in chunks)
    assert len({c.chunk_id for c in chunks}) == 3


def test_inline_clause_reference_is_not_a_header():
    pages = [{"source": "t.pdf", "page": 1, "text": "제1조(목적)\n본문\n제2조에 따른 예외는 제외합니다.\n제2조의 규정을 준용한다.\n제3조의2(특례)\n특례 내용\n제4조\n제목 없는 조항"}]
    clauses = split_into_clauses(pages)
    assert [c.clause_id for c in clauses] == ["제1조", "제3조의2", "제4조"]
    assert "제2조에 따른 예외" in clauses[0].text


def test_preamble_before_first_clause_is_kept_as_separate_chunk():
    pages = [{"source": "t.pdf", "page": 1, "text": "예금거래기본약관\n시행일 2026.1.1\n제1조(목적)\n본문"}]
    clauses = split_into_clauses(pages)
    assert [c.clause_id for c in clauses] == ["p.1", "제1조"]
    assert "예금거래기본약관" in clauses[0].text and "예금거래기본약관" not in clauses[1].text


def test_clause_reference_with_space_before_particle_is_not_a_header():
    pages = [{"source": "t.pdf", "page": 1, "text": "제1조(목적)\n본문\n제2조 에 따른 예외는 제외합니다.\n제2조 에서 정한 바에 따른다.\n제3조 및 제4조를 준용한다.\n제5조 이자\n이자 내용"}]
    clauses = split_into_clauses(pages)
    assert [c.clause_id for c in clauses] == ["제1조", "제5조"]
    assert "제2조 에 따른" in clauses[0].text and "제3조 및" in clauses[0].text
