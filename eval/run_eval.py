"""청킹 독립적 3종 비교 실험 하네스.

① 길이 분할 vs 조항 분할 (BM25 기준 Recall@k, MRR)
② BM25 vs 벡터 vs 하이브리드 검색 (조항 분할 기준)
③ 근거 검증 게이트 적용 전·후 (환각 차단율, 거절 F1)

정답 근거는 chunk_id가 아니라 (source, page, must_contain)로 정의하므로,
'제N조' ID가 없는 길이 분할 청크도 같은 기준으로 공정하게 채점된다.

기본 임베딩은 API 키 없이 돌아가는 로컬 해시 임베딩(문자 bigram 해싱)이다.
실제 의미 임베딩 결과는 --openai로 확인한다. OPENAI_API_KEY(OpenAI) 또는
OPENAI_BASE_URL(로컬 Ollama 등 OpenAI 호환 서버, 키 불필요) 중 하나가 필요하며 .env도 읽는다.
"""
import argparse
import hashlib
import json
import math
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

from app.chunker import Clause, split_by_length, split_into_clauses
from app.retriever import BM25Retriever, EmbedFn, HybridRetriever, VectorRetriever, make_openai_embed_fn
from app.verifier import should_abstain, verify_grounded_answer


def _is_hit(clause: Clause, ev: dict) -> bool:
    return (clause.source == ev["source"] and clause.page_start <= ev["page"] <= clause.page_end
            and ev["must_contain"] in clause.text)


def evaluate_retrieval(queries: list[dict], retriever, top_k: int = 3) -> dict:
    """근거가 있는 질의(should_abstain=False)만 대상으로 Recall@k와 MRR을 계산한다."""
    targets = [q for q in queries if not q["should_abstain"] and q.get("expected_evidence")]
    recall_sum = mrr_sum = elapsed = 0.0
    for q in targets:
        t0 = time.perf_counter()
        results = retriever.search(q["question"], top_k=top_k)
        elapsed += time.perf_counter() - t0
        evs = q["expected_evidence"]
        found = sum(1 for ev in evs if any(_is_hit(r.clause, ev) for r in results))
        recall_sum += found / len(evs)
        first = next((rank for rank, r in enumerate(results, 1) if any(_is_hit(r.clause, ev) for ev in evs)), None)
        mrr_sum += 1.0 / first if first else 0.0
    n = len(targets) or 1
    return {"recall_at_k": recall_sum / n, "mrr": mrr_sum / n, "n": len(targets), "avg_ms": elapsed * 1000 / n}


def _f1(labels: list[bool], preds: list[bool]) -> float:
    tp = sum(1 for y, p in zip(labels, preds) if y and p)
    fp = sum(1 for y, p in zip(labels, preds) if not y and p)
    fn = sum(1 for y, p in zip(labels, preds) if y and not p)
    return 2 * tp / (2 * tp + fp + fn) if tp else 0.0


def _abstain_metrics(queries: list[dict], preds: list[bool]) -> dict:
    labels = [q["should_abstain"] for q in queries]
    positives = [p for y, p in zip(labels, preds) if y]
    negatives = [p for y, p in zip(labels, preds) if not y]
    return {
        "abstain_f1": _f1(labels, preds),
        "hallucination_block_rate": sum(positives) / len(positives) if positives else 0.0,
        "false_block_rate": sum(negatives) / len(negatives) if negatives else 0.0,
    }


def evaluate_verification(queries: list[dict], chunks_by_id: dict[str, Clause],
                          retriever=None, top_k: int = 3) -> dict:
    """후보 답변에 게이트를 적용했을 때의 차단 성능.

    retriever를 주면 API(/ask)와 동일하게 검색 보류를 적용하고, 실제 top_k 검색 결과에 포함된
    청크만 검증 대상(available_chunks)으로 넘긴다. retriever가 없으면 chunks_by_id 전체로 검증한다.

    양성(positive) = 전달되면 안 되는 답변(should_abstain=True).
    """
    preds = []
    elapsed = 0.0
    for q in queries:
        t0 = time.perf_counter()
        blocked, available = False, chunks_by_id
        if retriever is not None:
            results = retriever.search(q["question"], top_k=top_k)
            blocked, _ = should_abstain(results)
            available = {r.clause.chunk_id: r.clause for r in results}
        if not blocked:
            res = verify_grounded_answer(q["candidate_answer"], q["candidate_cited_chunk_ids"], available)
            blocked = not res.passed
        elapsed += time.perf_counter() - t0
        preds.append(blocked)
    return {**_abstain_metrics(queries, preds), "avg_ms": elapsed * 1000 / (len(queries) or 1)}


def evaluate_e2e_generation(queries: list[dict], retriever, generate_fn, top_k: int = 3,
                            min_relevance: float = 0.2) -> dict:
    """실제 생성 모델 답변을 /ask와 동일한 경로(검색 → should_abstain → generate_fn → 게이트)로 평가한다.

    generate_fn 예외(파싱 실패 포함)는 크래시 대신 parse 실패 + 보류로 처리한다.
    """
    from app.main import _format_context, _gate

    preds: list[bool] = []
    calls = parsed = 0
    elapsed = 0.0
    for q in queries:
        t0 = time.perf_counter()
        results = retriever.search(q["question"], top_k=top_k)
        blocked, _ = should_abstain(results, min_relevance=min_relevance)
        if not blocked:
            retrieved = [r.clause for r in results]
            calls += 1
            try:
                gen = generate_fn(_format_context(retrieved), q["question"])
                if gen is None:
                    raise ValueError("generate_fn returned None")
                parsed += 1
                blocked = _gate(gen, {c.chunk_id: c for c in retrieved})["abstained"]
            except Exception:
                blocked = True
        elapsed += time.perf_counter() - t0
        preds.append(blocked)
    normal = [p for q, p in zip(queries, preds) if not q["should_abstain"]]
    return {
        **_abstain_metrics(queries, preds),
        "parse_success_rate": parsed / calls if calls else 0.0,
        "grounded_pass_rate": sum(not p for p in normal) / len(normal) if normal else 0.0,
        "n_generated": calls,
        "avg_ms": elapsed * 1000 / (len(queries) or 1),
    }


def make_local_embed_fn(dim: int = 256) -> EmbedFn:
    """오프라인 재현용 해시 임베딩(문자 bigram). 의미 임베딩이 아니라 어휘 유사도 근사다."""
    def embed(texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            v = [0.0] * dim
            s = "".join(t.split())
            for i in range(len(s) - 1):
                v[int(hashlib.md5(s[i:i + 2].encode()).hexdigest(), 16) % dim] += 1.0
            norm = math.sqrt(sum(x * x for x in v)) or 1.0
            out.append([x / norm for x in v])
        return out
    return embed


def build_chunks(documents: list[dict], mode: str, chunk_size: int, overlap: int) -> list[Clause]:
    chunks: list[Clause] = []
    for doc in documents:
        pages = [{"source": doc["source"], "page": p["page"], "text": p["text"]} for p in doc["pages"]]
        if mode == "clause":
            chunks += split_into_clauses(pages, version=doc["version"])
        else:
            chunks += split_by_length(pages, chunk_size=chunk_size, overlap=overlap, version=doc["version"])
    return chunks


def _table(header: list[str], rows: list[list]) -> str:
    fmt = lambda v: f"{v:.3f}" if isinstance(v, float) else str(v)
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(fmt(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)


def run(dataset: dict, embed_fn: EmbedFn, embed_name: str, top_k: int, chunk_size: int, overlap: int) -> str:
    return run_with_metrics(dataset, embed_fn, embed_name, top_k, chunk_size, overlap)[0]


def check_gates(gate: dict, min_recall: float | None, min_abstain_f1: float | None) -> list[str]:
    """회귀 게이트: 임계값 미달 사유 목록(빈 목록이면 통과)."""
    failures = []
    if min_recall is not None and gate["clause_bm25_recall"] < min_recall:
        failures.append(f"조항 분할 BM25 Recall {gate['clause_bm25_recall']:.4f} < --min-recall {min_recall}")
    if min_abstain_f1 is not None and gate["abstain_f1"] < min_abstain_f1:
        failures.append(f"검증 후 abstain_f1 {gate['abstain_f1']:.4f} < --min-abstain-f1 {min_abstain_f1}")
    return failures


def run_with_metrics(dataset: dict, embed_fn: EmbedFn, embed_name: str, top_k: int, chunk_size: int,
                     overlap: int) -> tuple[str, dict]:
    docs, queries = dataset["documents"], dataset["queries"]
    clause_chunks = build_chunks(docs, "clause", chunk_size, overlap)
    length_chunks = build_chunks(docs, "length", chunk_size, overlap)

    r1 = [
        [f"길이 분할 ({chunk_size}자/중첩 {overlap})", len(length_chunks), *_rm(evaluate_retrieval(queries, BM25Retriever(length_chunks), top_k))],
        ["조항 분할", len(clause_chunks), *_rm(evaluate_retrieval(queries, BM25Retriever(clause_chunks), top_k))],
    ]
    hybrid = HybridRetriever(clause_chunks, embed_fn)
    r2 = [
        ["BM25", *_rm(evaluate_retrieval(queries, BM25Retriever(clause_chunks), top_k))],
        [f"벡터 ({embed_name})", *_rm(evaluate_retrieval(queries, VectorRetriever(clause_chunks, embed_fn), top_k))],
        [f"하이브리드 RRF ({embed_name})", *_rm(evaluate_retrieval(queries, hybrid, top_k))],
    ]
    by_id = {c.chunk_id: c for c in clause_chunks}
    before = _abstain_metrics(queries, [False] * len(queries))  # 게이트 없음: 후보 답변을 그대로 전달
    after = evaluate_verification(queries, by_id, retriever=hybrid, top_k=top_k)
    before["avg_ms"] = 0.0
    r3 = [[name, m["hallucination_block_rate"], m["false_block_rate"], m["abstain_f1"], m["avg_ms"]]
          for name, m in (("검증 전 (게이트 없음)", before), ("검증 후 (검색 보류 + chunk_id·수치 검증)", after))]

    n_ret = r1[0][-2]
    gate = {"clause_bm25_recall": r1[1][2], "abstain_f1": after["abstain_f1"]}
    return "\n\n".join([
        f"# Fin-RAG 3종 비교 실험\n\n질의 {len(queries)}개 (검색 평가 대상 {n_ret}개, 차단 대상 {sum(q['should_abstain'] for q in queries)}개), top_k={top_k}",
        "## ① 청킹: 길이 분할 vs 조항 분할 (BM25)\n\n" + _table(["방식", "청크 수", f"Recall@{top_k}", "MRR", "n", "avg_ms"], r1),
        "## ② 검색: BM25 vs 벡터 vs 하이브리드 (조항 분할)\n\n" + _table(["검색기", f"Recall@{top_k}", "MRR", "n", "avg_ms"], r2),
        "## ③ 근거 검증 게이트 전·후\n\n" + _table(["설정", "환각 차단율", "정상 답변 오차단율", "거절 F1", "avg_ms"], r3),
    ]), gate


def _rm(m: dict) -> list:
    return [m["recall_at_k"], m["mrr"], m["n"], m["avg_ms"]]


def _env(name: str) -> str | None:
    return (os.getenv(name) or "").strip() or None


def openai_embed_from_env(dotenv_path: str | Path | None = None) -> tuple[EmbedFn, str]:
    """.env와 환경변수에서 OpenAI 호환 임베딩 설정을 읽는다(이미 설정된 환경변수 우선)."""
    load_dotenv(dotenv_path)
    key, base_url = _env("OPENAI_API_KEY"), _env("OPENAI_BASE_URL")
    if not key and not base_url:
        raise SystemExit("--openai 사용 시 OPENAI_API_KEY 또는 OPENAI_BASE_URL이 필요합니다.")
    model = _env("OPENAI_EMBED_MODEL") or "text-embedding-3-small"
    return make_openai_embed_fn(key or "", model=model, base_url=base_url), f"OpenAI 호환({model})"


def main() -> None:
    ap = argparse.ArgumentParser(description="Fin-RAG 3종 비교 실험")
    ap.add_argument("--dataset", default="eval/sample_dataset.json")
    ap.add_argument("--top-k", type=int, default=3)
    ap.add_argument("--chunk-size", type=int, default=80)
    ap.add_argument("--overlap", type=int, default=20)
    ap.add_argument("--openai", action="store_true", help="OpenAI 호환 임베딩 사용(OPENAI_API_KEY 또는 OPENAI_BASE_URL 필요)")
    ap.add_argument("--generate", action="store_true",
                    help="실제 LLM 생성 E2E 평가 추가(OPENAI_BASE_URL/OPENAI_MODEL/OPENAI_API_KEY, app/main.py와 동일 생성 함수)")
    ap.add_argument("--min-recall", type=float, default=None, help="조항 분할 BM25 Recall@k 하한(미달 시 exit 1)")
    ap.add_argument("--min-abstain-f1", type=float, default=None, help="검증 후 거절 F1 하한(미달 시 exit 1)")
    args = ap.parse_args()

    dataset = json.loads(Path(args.dataset).read_text(encoding="utf-8"))
    if args.openai:
        embed_fn, name = openai_embed_from_env()
    else:
        embed_fn, name = make_local_embed_fn(), "로컬 해시 임베딩"
    report, gate = run_with_metrics(dataset, embed_fn, name, args.top_k, args.chunk_size, args.overlap)
    print(report)
    failures = check_gates(gate, args.min_recall, args.min_abstain_f1)
    if failures:
        for f in failures:
            print(f"[회귀 게이트 실패] {f}", file=sys.stderr)
        sys.exit(1)
    if args.generate:
        load_dotenv()
        if not _env("OPENAI_API_KEY") and not _env("OPENAI_BASE_URL"):
            raise SystemExit("--generate 사용 시 OPENAI_API_KEY 또는 OPENAI_BASE_URL이 필요합니다.")
        from app.main import get_generate_fn
        clauses = build_chunks(dataset["documents"], "clause", args.chunk_size, args.overlap)
        m = evaluate_e2e_generation(dataset["queries"], HybridRetriever(clauses, embed_fn), get_generate_fn(), args.top_k)
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        print("\n## ④ End-to-End 생성 평가 (" + model + ")\n\n" + _table(
            ["parse 성공률", "근거 통과율", "거절 F1", "환각 차단율", "정상 답변 오차단율", "avg_ms"],
            [[m["parse_success_rate"], m["grounded_pass_rate"], m["abstain_f1"],
              m["hallucination_block_rate"], m["false_block_rate"], m["avg_ms"]]]))


if __name__ == "__main__":
    main()
