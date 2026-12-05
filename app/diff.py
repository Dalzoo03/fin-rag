"""구/신 약관 조항 매칭 및 개정 Diff.

조항 번호가 밀려도(제10조 → 제11조) 제목·본문 유사도로 매칭한다.
점수 = 0.5 * 제목 토큰 Jaccard + 0.5 * 본문 토큰 Jaccard, 높은 점수부터 1:1 greedy 매칭.
"""
import re
from typing import Literal

from pydantic import BaseModel

from app.chunker import Clause
from app.retriever import tokenize
from app.verifier import extract_numbers


class ClauseDiff(BaseModel):
    status: Literal["modified", "added", "removed", "unchanged"]
    old_clause: Clause | None
    new_clause: Clause | None
    match_score: float
    match_reason: str
    removed_numbers: list[str]
    added_numbers: list[str]


def _jaccard(a: str, b: str) -> float:
    sa, sb = set(tokenize(a)), set(tokenize(b))
    return len(sa & sb) / len(sa | sb) if sa | sb else 0.0


def _same_text(a: Clause, b: Clause) -> bool:
    return re.sub(r"\s+", "", a.text) == re.sub(r"\s+", "", b.text)


def match_clauses(old_clauses: list[Clause], new_clauses: list[Clause],
                  threshold: float = 0.35) -> list[ClauseDiff]:
    pairs = []
    for i, o in enumerate(old_clauses):
        for j, n in enumerate(new_clauses):
            t, b = _jaccard(o.title, n.title), _jaccard(o.text, n.text)
            score = 0.5 * t + 0.5 * b
            if score >= threshold:
                pairs.append((score, t, b, i, j))
    pairs.sort(key=lambda p: p[0], reverse=True)

    matched_old: dict[int, tuple] = {}
    used_new: set[int] = set()
    for score, t, b, i, j in pairs:
        if i in matched_old or j in used_new:
            continue
        matched_old[i] = (score, t, b, j)
        used_new.add(j)

    out: list[ClauseDiff] = []
    for i, o in enumerate(old_clauses):
        if i not in matched_old:
            out.append(ClauseDiff(status="removed", old_clause=o, new_clause=None, match_score=0.0,
                                  match_reason="신버전에 대응 조항 없음",
                                  removed_numbers=sorted(extract_numbers(o.text)), added_numbers=[]))
            continue
        score, t, b, j = matched_old[i]
        n = new_clauses[j]
        old_nums, new_nums = extract_numbers(o.text), extract_numbers(n.text)
        out.append(ClauseDiff(
            status="unchanged" if _same_text(o, n) else "modified",
            old_clause=o, new_clause=n, match_score=round(score, 4),
            match_reason=f"제목 유사도 {t:.2f}, 본문 유사도 {b:.2f} ({o.clause_id} → {n.clause_id})",
            removed_numbers=sorted(old_nums - new_nums), added_numbers=sorted(new_nums - old_nums),
        ))
    for j, n in enumerate(new_clauses):
        if j not in used_new:
            out.append(ClauseDiff(status="added", old_clause=None, new_clause=n, match_score=0.0,
                                  match_reason="구버전에 대응 조항 없음",
                                  removed_numbers=[], added_numbers=sorted(extract_numbers(n.text))))
    return out
