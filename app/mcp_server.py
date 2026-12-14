"""v4 MCP 서버: fin-rag 검색·개정 비교·근거 검증을 MCP 도구로 노출한다(오프라인, API 키 불필요).

실행: python -m app.mcp_server  (stdio)
"""
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from app.agent import AgentTools, extract_clause_refs
from app.chunker import split_into_clauses
from app.diff import match_clauses
from app.parser import extract_pages
from app.retriever import BM25Retriever
from app.verifier import should_abstain, verify_grounded_answer

mcp = MCPServer("fin-rag")


def _resolve_data_dir(data_dir: str) -> Path:
    base = Path(data_dir).resolve()
    if not base.is_dir():
        raise ValueError(f"data_dir 폴더를 찾을 수 없습니다: {data_dir}")
    return base


def _resolve_pdf(base: Path, name: str) -> Path:
    """data_dir 바로 아래의 기존 PDF만 허용한다(../ 이탈·외부 심볼릭 링크 차단)."""
    path = (base / name).resolve()
    if path.parent != base or path.suffix.lower() != ".pdf" or not path.is_file():
        raise ValueError(f"data_dir 내부의 PDF만 허용됩니다: {name}")
    return path


def _load_clauses(data_dir: str):
    """data_dir 내부로 해석되는 PDF만 읽는다(외부를 가리키는 심볼릭 링크는 건너뜀)."""
    base = _resolve_data_dir(data_dir)
    pages: list[dict] = []
    for pdf in sorted(base.glob("*.pdf")):
        try:
            pages.extend(extract_pages(_resolve_pdf(base, pdf.name)))
        except ValueError:
            continue
    return split_into_clauses(pages)


@mcp.tool()
def search_financial_terms(question: str, top_k: int = 3, include_cross_refs: bool = True,
                           data_dir: str = "data") -> dict:
    """약관 조항을 BM25로 검색하고, 본문의 '제N조' 교차 참조 조항을 1-hop 확장한다."""
    clauses = _load_clauses(data_dir)
    retriever = BM25Retriever(clauses)
    tools = AgentTools(clauses, retriever)
    results = tools.search_clauses(question, top_k=top_k) if clauses else []
    abstain, reason = should_abstain(results)

    chunks = [{**r.clause.model_dump(), "relevance_score": r.relevance_score} for r in results]
    cross: list[dict] = []
    if include_cross_refs:
        seen = {r.clause.chunk_id for r in results}
        for r in results:
            for ref in extract_clause_refs(r.clause.text, exclude_clause_id=r.clause.clause_id):
                for c in tools.get_clause(ref, source=r.clause.source):
                    if c.chunk_id not in seen:
                        seen.add(c.chunk_id)
                        cross.append({**c.model_dump(), "referenced_by": r.clause.chunk_id})
    return {"chunks": chunks, "cross_ref_chunks": cross, "should_abstain": abstain, "abstain_reason": reason}


@mcp.tool()
def compare_financial_terms(old_pdf: str, new_pdf: str, data_dir: str = "data") -> dict:
    """data_dir 안의 구/신 약관 PDF를 조항 단위로 매칭해 개정 Diff를 반환한다."""
    base = _resolve_data_dir(data_dir)
    old_path, new_path = _resolve_pdf(base, old_pdf), _resolve_pdf(base, new_pdf)
    diffs = match_clauses(split_into_clauses(extract_pages(old_path), version="old"),
                          split_into_clauses(extract_pages(new_path), version="new"))
    summary = {s: sum(d.status == s for d in diffs) for s in ("modified", "added", "removed", "unchanged")}
    return {"summary": summary, "diffs": [d.model_dump() for d in diffs]}


@mcp.tool()
def verify_financial_answer(answer: str, cited_chunk_ids: list[str], data_dir: str = "data") -> dict:
    """답변의 인용 chunk_id 존재 여부와 수치가 인용 조항 원문에 있는지 검증한다."""
    available = {c.chunk_id: c for c in _load_clauses(data_dir)}
    v = verify_grounded_answer(answer, cited_chunk_ids, available)
    return v.model_dump(include={"passed", "resolved_citations", "invalid_chunk_ids",
                                 "unverified_numbers", "reason"})


if __name__ == "__main__":
    mcp.run()
