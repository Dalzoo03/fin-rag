"""검색 보류 판단과 chunk_id 기반 인용·수치 검증 게이트.

수치는 단위까지 함께 비교하고, 조항 번호(제N조)는 수치에서 제외한다.
제한(v1): 수치 검증은 '실제로 인용된 조항 원문(조항ID·제목 포함)에 같은 수치가 존재하는지'만 본다.
그 수치가 답변과 같은 조건·주어에 대해 쓰였는지는 보장하지 않는다.
"""
import re

from pydantic import BaseModel

from app.chunker import Clause
from app.normalize import CLAUSE_REF, NUMBER, norm
from app.retriever import SearchResult

ABSTAIN_MESSAGE = "문서에서 충분한 근거를 확인할 수 없습니다."

_NUMBER = re.compile(NUMBER)
_CLAUSE_REF = re.compile(CLAUSE_REF)


class VerificationResult(BaseModel):
    passed: bool
    abstained: bool
    resolved_citations: list[str]
    invalid_chunk_ids: list[str]
    unverified_numbers: list[str]
    reason: str


def extract_numbers(text: str) -> set[str]:
    """수치를 단위와 함께 정규화해 추출한다. 예: '1,000 원', '1.5 %' → {'1000원', '1.5%'}.

    '제30조' 같은 조항 번호는 먼저 제거하므로 수치로 취급되지 않는다.
    """
    return {norm(m) for m in _NUMBER.findall(_CLAUSE_REF.sub(" ", text))}


def should_abstain(results: list[SearchResult], min_relevance: float = 0.2) -> tuple[bool, str]:
    """원시 relevance_score 기준 보류 판단. 순위 전용인 rank_score(RRF 등)는 쓰지 않는다."""
    if not results:
        return True, "검색 결과가 없습니다."
    best = max(r.relevance_score for r in results)
    if best < min_relevance:
        return True, f"최고 관련성 점수 {best:.3f}가 기준 {min_relevance} 미만입니다."
    return False, ""


def _citation_label(c: Clause) -> str:
    pages = f"p.{c.page_start}" if c.page_start == c.page_end else f"p.{c.page_start}-{c.page_end}"
    return f"{c.source} ({c.version}) {pages} {c.clause_id}"


def verify_grounded_answer(answer: str, cited_chunk_ids: list[str],
                           available_chunks: dict[str, Clause]) -> VerificationResult:
    def fail(reason: str, invalid=(), unverified=()) -> VerificationResult:
        return VerificationResult(passed=False, abstained=True, resolved_citations=[],
                                  invalid_chunk_ids=list(invalid), unverified_numbers=list(unverified),
                                  reason=reason)

    if not cited_chunk_ids:
        return fail("인용된 chunk_id가 없습니다.")

    invalid = [cid for cid in cited_chunk_ids if cid not in available_chunks]
    if invalid:
        return fail("검색·제공되지 않은 chunk_id를 인용했습니다.", invalid=invalid)

    cited = [available_chunks[cid] for cid in dict.fromkeys(cited_chunk_ids)]
    # 인용된 청크만 근거로 삼는다(검색됐지만 인용하지 않은 청크의 수치는 허용하지 않음).
    grounded: set[str] = set()
    for c in cited:
        nums = extract_numbers(f"{c.clause_id} {c.title}\n{c.text}")
        grounded |= nums  # 단위까지 정확히 일치해야 한다(30일 ≠ 30년, 1.5% ≠ 1.5)
    unverified = sorted(n for n in extract_numbers(answer) if n not in grounded)
    if unverified:
        return fail("인용된 조항 원문에 없는 수치가 답변에 포함되어 있습니다.", unverified=unverified)

    return VerificationResult(passed=True, abstained=False,
                              resolved_citations=[_citation_label(c) for c in cited],
                              invalid_chunk_ids=[], unverified_numbers=[], reason="")
