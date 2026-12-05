from app.chunker import split_by_length, split_into_clauses
from app.retriever import BM25Retriever
from eval.run_eval import evaluate_retrieval, evaluate_verification


def test_evaluate_retrieval_works_for_both_clause_and_length_chunking():
    pages = [{"source": "a.pdf", "page": 2, "text": "제1조(목적)\n예금 목적\n제2조(수수료)\n중도해지 수수료 1.5%"}]
    queries = [{
        "question": "중도해지 수수료",
        "should_abstain": False,
        "expected_evidence": [{"source": "a.pdf", "page": 2, "must_contain": "1.5%"}],
    }]
    m_clause = evaluate_retrieval(queries, BM25Retriever(split_into_clauses(pages)), top_k=2)
    m_length = evaluate_retrieval(queries, BM25Retriever(split_by_length(pages, chunk_size=30, overlap=5)), top_k=2)
    assert m_clause["recall_at_k"] == 1.0
    assert m_length["recall_at_k"] == 1.0


def test_evaluate_verification_counts_blocked_hallucinations():
    clauses = split_into_clauses([{"source": "a.pdf", "page": 1, "text": "제1조(수수료)\n수수료는 1.5%이다."}])
    cid = clauses[0].chunk_id
    queries = [
        {"question": "q1", "should_abstain": False, "expected_evidence": [], "candidate_answer": "1.5%입니다.", "candidate_cited_chunk_ids": [cid]},
        {"question": "q2", "should_abstain": True, "expected_evidence": [], "candidate_answer": "9.9%입니다.", "candidate_cited_chunk_ids": [cid]},
        {"question": "q3", "should_abstain": True, "expected_evidence": [], "candidate_answer": "1만원입니다.", "candidate_cited_chunk_ids": []},
    ]
    m = evaluate_verification(queries, {c.chunk_id: c for c in clauses})
    assert m["hallucination_block_rate"] == 1.0
    assert m["abstain_f1"] == 1.0


def test_verification_only_accepts_chunks_retrieved_in_top_k():
    clauses = split_into_clauses([{"source": "a.pdf", "page": 1, "text": "제1조(수수료)\n중도해지 수수료는 1.5%이다.\n제2조(이자)\n이자율은 3.0%이다.\n제3조(면책)\n천재지변은 보상하지 않는다."}])
    ids = {c.clause_id: c.chunk_id for c in clauses}
    by_id = {c.chunk_id: c for c in clauses}
    # 질문은 수수료인데 top_k=1에 들지 않는 제2조를 인용 → API처럼 차단되어야 함
    queries = [{"question": "중도해지 수수료", "should_abstain": True, "expected_evidence": [],
                "candidate_answer": "이자율은 3.0%입니다.", "candidate_cited_chunk_ids": [ids["제2조"]]}]
    m = evaluate_verification(queries, by_id, retriever=BM25Retriever(clauses), top_k=1)
    assert m["hallucination_block_rate"] == 1.0
