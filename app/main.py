import os
import re
import time
from pathlib import Path
from typing import Callable

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from app.agent import AgentResult, run_agentic_rag
from app.chunker import Clause, split_into_clauses
from app.diff import ClauseDiff, match_clauses
from app.parser import extract_pages, load_data_dir
from app.telemetry import RequestTrace, trace_store
from app.retriever import EmbedFn, HybridRetriever, make_openai_embed_fn
from app.verifier import ABSTAIN_MESSAGE, VerificationResult, should_abstain, verify_grounded_answer

load_dotenv()

app = FastAPI(title="Fin-RAG Revision Verifier")

DATA_DIR = Path("data")
TOP_K = 5


class GeneratedAnswer(BaseModel):
    answer: str
    cited_chunk_ids: list[str] = Field(default_factory=list, description="근거로 사용한 컨텍스트의 chunk_id 목록")
    found_in_doc: bool


GenerateFn = Callable[[str, str], GeneratedAnswer]  # (context, question) -> GeneratedAnswer


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, description="약관/공시 관련 질문")


class AskResponse(BaseModel):
    answer: str
    citations: list[str] = Field(default_factory=list, description="서버가 chunk_id에서 변환한 근거 출처")
    found_in_doc: bool
    abstained: bool
    verification: VerificationResult


class CompareRequest(BaseModel):
    old_pdf: str = Field(..., description="data/ 안의 구버전 PDF 파일명")
    new_pdf: str = Field(..., description="data/ 안의 신버전 PDF 파일명")
    question: str = Field(..., min_length=1)


class CompareResponse(AskResponse):
    diffs: list[ClauseDiff]


SYSTEM_PROMPT = (
    "너는 금융 약관·공시 문서를 분석하는 AI 어시스턴트다. "
    "반드시 제공된 조항 내용만 근거로 답하고, 근거로 쓴 조항의 chunk_id를 cited_chunk_ids에 그대로 적어라. "
    "답변의 모든 수치는 인용한 조항 원문에 있는 그대로(단위 포함) 써라. "
    "문서에 없는 내용은 추측하지 말고 found_in_doc을 false로 하라."
)


def _env(name: str) -> str | None:
    # 공백뿐인 값('   ')은 미설정으로 본다.
    return (os.getenv(name) or "").strip() or None


def _require_api_key() -> str:
    api_key = _env("OPENAI_API_KEY")
    if not api_key and _env("OPENAI_BASE_URL"):
        return "ollama"  # 로컬 OpenAI 호환 서버(Ollama)는 키가 필요 없다.
    if not api_key:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY가 설정되지 않았습니다.")
    return api_key


def get_embed_fn() -> EmbedFn:
    # 키 검사는 실제 호출 시점까지 미룬다(경로 검증 400 등이 키 없이도 동작하도록).
    def embed(texts: list[str]) -> list[list[float]]:
        return make_openai_embed_fn(
            _require_api_key(),
            model=_env("OPENAI_EMBED_MODEL") or "text-embedding-3-small",
            base_url=_env("OPENAI_BASE_URL"),
        )(texts)
    return embed


JSON_ONLY_INSTRUCTION = '반드시 {"answer": "...", "cited_chunk_ids": ["..."], "found_in_doc": true} 형식의 JSON 객체만 출력하라.'
_CODE_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


def parse_generated_answer(raw_text: str) -> GeneratedAnswer:
    """코드펜스·앞뒤 설명을 걷어내고 첫 '{'~마지막 '}' JSON 객체를 GeneratedAnswer로 파싱한다."""
    fence = _CODE_FENCE.search(raw_text)
    text = fence.group(1) if fence else raw_text
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end < start:
        raise ValueError("응답에서 JSON 객체를 찾을 수 없습니다.")
    return GeneratedAnswer.model_validate_json(text[start:end + 1])


def get_generate_fn() -> GenerateFn:
    def generate(context: str, question: str) -> GeneratedAnswer:
        from openai import OpenAI

        client = OpenAI(api_key=_require_api_key(), base_url=_env("OPENAI_BASE_URL"))
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"문서:\n{context}\n\n질문: {question}"},
        ]
        try:
            completion = client.beta.chat.completions.parse(
                model=model,
                messages=messages,
                response_format=GeneratedAnswer,
                temperature=0,
            )
            parsed = completion.choices[0].message.parsed
        except Exception:
            parsed = None
        if parsed is not None:
            return parsed
        # json_schema 강제 디코딩 미지원 서버(mlx_lm.server 등) fallback: 원문에서 JSON 추출.
        json_messages = [{"role": "system", "content": SYSTEM_PROMPT + "\n" + JSON_ONLY_INSTRUCTION}, *messages[1:]]
        raw = client.chat.completions.create(model=model, messages=json_messages, temperature=0)
        return parse_generated_answer(raw.choices[0].message.content or "")
    return generate


def _format_context(clauses: list[Clause]) -> str:
    return "\n\n".join(f"[chunk_id: {c.chunk_id}] {c.clause_id} {c.title}\n{c.text}" for c in clauses)


def _abstain_verification(reason: str) -> VerificationResult:
    return VerificationResult(passed=False, abstained=True, resolved_citations=[],
                              invalid_chunk_ids=[], unverified_numbers=[], reason=reason)


def _gate(gen: GeneratedAnswer, available: dict[str, Clause]) -> dict:
    """차단 게이트: 검증 실패 시 답변을 ABSTAIN_MESSAGE로 교체한다."""
    if not gen.found_in_doc:
        ver = _abstain_verification("생성 모델이 문서에서 근거를 찾지 못했습니다.")
    else:
        ver = verify_grounded_answer(gen.answer, gen.cited_chunk_ids, available)
    if not ver.passed:
        return {"answer": ABSTAIN_MESSAGE, "citations": [], "found_in_doc": False, "abstained": True, "verification": ver}
    return {"answer": gen.answer, "citations": ver.resolved_citations, "found_in_doc": True,
            "abstained": False, "verification": ver}


def _record_trace(endpoint: str, start: float, resp: AskResponse | AgentResult, steps_used: int = 1) -> None:
    ver = resp.verification
    trace_store.record(RequestTrace(
        endpoint=endpoint, latency_ms=(time.perf_counter() - start) * 1000, abstained=resp.abstained,
        verification_passed=ver.passed, steps_used=steps_used, citations_count=len(resp.citations),
        invalid_chunk_count=len(ver.invalid_chunk_ids), unverified_number_count=len(ver.unverified_numbers)))


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/metrics")
def metrics():
    return trace_store.summary()


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest, embed_fn: EmbedFn = Depends(get_embed_fn),
        generate_fn: GenerateFn = Depends(get_generate_fn)):
    start = time.perf_counter()
    resp = _ask(req, embed_fn, generate_fn)
    _record_trace("/ask", start, resp)
    return resp


def _ask(req: AskRequest, embed_fn: EmbedFn, generate_fn: GenerateFn) -> AskResponse:
    pages = load_data_dir(DATA_DIR)
    if not pages:
        raise HTTPException(status_code=400, detail="data/ 폴더에 PDF 파일을 먼저 넣어주세요.")

    results = HybridRetriever(split_into_clauses(pages), embed_fn=embed_fn).search(req.question, top_k=TOP_K)
    abstain, reason = should_abstain(results)
    if abstain:
        return AskResponse(answer=ABSTAIN_MESSAGE, citations=[], found_in_doc=False, abstained=True,
                           verification=_abstain_verification(reason))

    retrieved = [r.clause for r in results]
    gen = generate_fn(_format_context(retrieved), req.question)
    # 검증 대상은 이번에 검색·제공된 청크로 한정한다.
    return AskResponse(**_gate(gen, {c.chunk_id: c for c in retrieved}))


@app.post("/ask/agent", response_model=AgentResult)
def ask_agent(req: AskRequest, embed_fn: EmbedFn = Depends(get_embed_fn),
              generate_fn: GenerateFn = Depends(get_generate_fn)):
    start = time.perf_counter()
    pages = load_data_dir(DATA_DIR)
    if not pages:
        raise HTTPException(status_code=400, detail="data/ 폴더에 PDF 파일을 먼저 넣어주세요.")
    clauses = split_into_clauses(pages)
    resp = run_agentic_rag(req.question, clauses, HybridRetriever(clauses, embed_fn=embed_fn), generate_fn,
                           top_k=TOP_K)
    _record_trace("/ask/agent", start, resp, steps_used=resp.steps_used)
    return resp


def _resolve_data_pdf(name: str) -> Path:
    """data/ 내부의 기존 PDF만 허용한다(경로 이탈·심볼릭 링크 우회 차단)."""
    base = DATA_DIR.resolve()
    path = (base / name).resolve()
    if path.parent != base or path.suffix.lower() != ".pdf" or not path.is_file():
        raise HTTPException(status_code=400, detail=f"data/ 폴더에서 PDF를 찾을 수 없습니다: {name}")
    return path


@app.post("/compare", response_model=CompareResponse)
def compare(req: CompareRequest, generate_fn: GenerateFn = Depends(get_generate_fn)):
    start = time.perf_counter()
    resp = _compare(req, generate_fn)
    _record_trace("/compare", start, resp)
    return resp


def _compare(req: CompareRequest, generate_fn: GenerateFn) -> CompareResponse:
    old_path, new_path = _resolve_data_pdf(req.old_pdf), _resolve_data_pdf(req.new_pdf)
    old_clauses = split_into_clauses(extract_pages(old_path), version="old")
    new_clauses = split_into_clauses(extract_pages(new_path), version="new")
    diffs = match_clauses(old_clauses, new_clauses)

    changed = [d for d in diffs if d.status != "unchanged"]
    if not changed:
        return CompareResponse(answer=ABSTAIN_MESSAGE, citations=[], found_in_doc=False, abstained=True,
                               verification=_abstain_verification("변경된 조항이 없습니다."), diffs=diffs)

    context_clauses = [c for d in changed for c in (d.old_clause, d.new_clause) if c is not None]
    gen = generate_fn(_format_context(context_clauses), req.question)
    # 검색 점수 없이 diff의 구/신 청크 사전으로만 검증한다.
    return CompareResponse(**_gate(gen, {c.chunk_id: c for c in context_clauses}), diffs=diffs)
