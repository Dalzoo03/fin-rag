"""v3 Agentic RAG: 교차 참조('제7조에 의한...')를 따라 get_clause 도구를 자율 호출해 컨텍스트를 확장한다."""
import re
from typing import Any, Callable

from pydantic import BaseModel

from app.chunker import Clause
from app.verifier import ABSTAIN_MESSAGE, VerificationResult, should_abstain

_REF = re.compile(r"제\s*(\d+)\s*조(?:\s*의\s*(\d+))?")


class ToolTrace(BaseModel):
    step: int
    tool: str
    args: dict[str, Any]
    returned_chunk_ids: list[str]


class AgentResult(BaseModel):
    answer: str
    citations: list[str]
    found_in_doc: bool
    abstained: bool
    verification: VerificationResult
    trace: list[ToolTrace]
    steps_used: int


def extract_clause_refs(text: str, exclude_clause_id: str | None = None) -> list[str]:
    """'제N조' / '제N조의M' 참조를 등장 순서대로 중복 없이 추출한다(공백 정규화)."""
    refs: list[str] = []
    for m in _REF.finditer(text):
        ref = f"제{m.group(1)}조" + (f"의{m.group(2)}" if m.group(2) else "")
        if ref != exclude_clause_id and ref not in refs:
            refs.append(ref)
    return refs


class AgentTools:
    def __init__(self, clauses: list[Clause], retriever):
        self.clauses = clauses
        self.retriever = retriever

    def search_clauses(self, query: str, top_k: int = 3):
        return self.retriever.search(query, top_k=top_k)

    def get_clause(self, clause_id: str, source: str | None = None) -> list[Clause]:
        """clause_id의 모든 청크를 반환한다. source가 주어지면 같은 문서를 우선하고, 없으면 전체에서 찾는다."""
        hits = [c for c in self.clauses if c.clause_id == clause_id]
        same = [c for c in hits if c.source == source]
        return same or hits


def run_agentic_rag(question: str, clauses: list[Clause], retriever, generate_fn: Callable,
                    max_steps: int = 3, top_k: int = 3, min_relevance: float = 0.2) -> AgentResult:
    from app.main import _abstain_verification, _format_context, _gate  # 순환 import 회피

    tools = AgentTools(clauses, retriever)
    results = tools.search_clauses(question, top_k=top_k)
    trace = [ToolTrace(step=1, tool="search_clauses", args={"query": question, "top_k": top_k},
                       returned_chunk_ids=[r.clause.chunk_id for r in results])]
    abstain, reason = should_abstain(results, min_relevance=min_relevance)
    if abstain:
        return AgentResult(answer=ABSTAIN_MESSAGE, citations=[], found_in_doc=False, abstained=True,
                           verification=_abstain_verification(reason), trace=trace, steps_used=1)

    collected: dict[str, Clause] = {r.clause.chunk_id: r.clause for r in results}
    visited: set[tuple[str, str]] = {(c.source, c.clause_id) for c in collected.values()}
    steps_used = 1
    for step in range(2, max_steps + 1):
        pending: list[tuple[str, str]] = []  # (clause_id, 참조한 청크의 source)
        for c in list(collected.values()):
            for ref in extract_clause_refs(c.text, exclude_clause_id=c.clause_id):
                if (c.source, ref) not in visited and (ref, c.source) not in pending:
                    pending.append((ref, c.source))
        if not pending:
            break
        steps_used = step
        for ref, source in pending:
            visited.add((source, ref))  # 못 찾은 참조도 재시도하지 않는다(순환·무한루프 방지)
            found = tools.get_clause(ref, source=source)
            trace.append(ToolTrace(step=step, tool="get_clause", args={"clause_id": ref, "source": source},
                                   returned_chunk_ids=[f.chunk_id for f in found]))
            for f in found:
                collected.setdefault(f.chunk_id, f)
                visited.add((f.source, f.clause_id))

    context = list(collected.values())
    gen = generate_fn(_format_context(context), question)
    return AgentResult(**_gate(gen, collected), trace=trace, steps_used=steps_used)
