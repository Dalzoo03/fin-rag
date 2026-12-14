"""약관 페이지 텍스트를 조항 단위(또는 길이 단위 베이스라인)로 분할한다."""
import re
from itertools import groupby

from pydantic import BaseModel

# 조항 번호 뒤에는 '(제목)' 또는 공백/줄끝만 허용한다.
# '제2조에 따른 …', '제2조의 규정 …'처럼 조사가 바로 붙으면 본문 내 참조로 보고 헤더로 취급하지 않는다.
# '제2조 에 따른 …', '제3조 및 제4조 …'처럼 공백 뒤에 조사·접속어가 단독으로 오는 경우도 본문 참조로 본다.
# ('제5조 이자'처럼 조사로 시작하는 일반 명사는 뒤에 글자가 이어지므로 헤더로 유지된다.)
_PARTICLE = r"(?:에서|으로|부터|까지|에|의|를|을|은|는|이|가|와|과|도|로|및|또는)"
CLAUSE_HEADER = re.compile(
    rf"^(제\s*\d+\s*조(?:의\s*\d+)?)(?:\s*\(([^)]+)\)|(?=\s|$)(?!\s+{_PARTICLE}(?:[\s,.]|$))\s*(.*))"
)
# PDF 띄어쓰기 붕괴: '제1 조적용범위'처럼 숫자와 '조' 사이에 공백이 있고 '조' 뒤에 제목이 바로 붙는 헤더.
# 제목이 조사로 시작하면('제2 조에 따른 …') 본문 참조로 보고, 짧은 제목일 때만 헤더로 인정한다.
COLLAPSED_HEADER = re.compile(
    rf"^(제\s*\d+\s+조(?:의\s*\d+)?)(?!{_PARTICLE}(?:[\s,.]|$))(\S.*)$"
)
_MAX_TITLE_LEN = 30


def _short_title(rest: str) -> str:
    """줄 나머지가 짧은 명사구면 제목으로, 문장('…한다.', '…합니다.')이면 ''을 돌려준다."""
    rest = rest.strip()
    if not rest or len(rest) > _MAX_TITLE_LEN or rest.endswith((".", "다")):
        return ""
    return rest


def match_header(line: str) -> tuple[str, str] | None:
    """조항 헤더면 (clause_id, title), 아니면 None."""
    line = line.strip()
    m = CLAUSE_HEADER.match(line)
    if m:
        rest = (m.group(3) or "").strip()
        if m.group(2) is not None:
            title = m.group(2)
        elif not rest:
            title = ""
        elif not (title := _short_title(rest)):
            return None  # 괄호 없는 문장형 본문('제2조 적용하여야 합니다.')은 헤더가 아니다.
    else:
        m = COLLAPSED_HEADER.match(line)
        if not m or not (title := _short_title(m.group(2))):
            return None
    return re.sub(r"\s+", "", m.group(1)), title


class Clause(BaseModel):
    chunk_id: str  # f"{version}:{source}:{clause_id}:p{page_start}-{page_end}:{seq}"
    source: str
    version: str
    clause_id: str
    title: str
    text: str
    page_start: int
    page_end: int


def _make(version: str, source: str, clause_id: str, title: str, text: str,
          page_start: int, page_end: int, seq: int) -> Clause:
    return Clause(
        chunk_id=f"{version}:{source}:{clause_id}:p{page_start}-{page_end}:{seq}",
        source=source, version=version, clause_id=clause_id, title=title,
        text=text.strip(), page_start=page_start, page_end=page_end,
    )


def split_into_clauses(pages: list[dict], version: str = "default") -> list[Clause]:
    """'제N조' 헤더 기준으로 분할한다.

    - 연속된 같은 source 페이지만 하나의 문서로 묶으므로, source가 바뀌면 진행 중 조항이 즉시 끊긴다.
    - 문서에 조항 헤더가 없으면 페이지별 'p.{page}' 청크를 만든다.
    - 첫 조항 헤더 앞의 머리말도 버리지 않고 'p.{page}' 청크로 남긴다.
    - seq는 호출 전체에서 증가하므로 chunk_id는 전역 고유하다.
    """
    out: list[Clause] = []

    for source, doc_iter in groupby(pages, key=lambda p: p["source"]):
        doc_pages = list(doc_iter)
        current: dict | None = None  # {"clause_id", "title", "lines", "start", "end"}

        def flush():
            nonlocal current
            if current and "\n".join(current["lines"]).strip():
                out.append(_make(version, source, current["clause_id"], current["title"],
                                 "\n".join(current["lines"]), current["start"], current["end"], len(out)))
            current = None

        for page in doc_pages:
            for line in page["text"].splitlines():
                header = match_header(line)
                if header:
                    flush()
                    current = {"clause_id": header[0], "title": header[1],
                               "lines": [line], "start": page["page"], "end": page["page"]}
                elif current is None or current["clause_id"].startswith("p."):
                    # 헤더 이전 텍스트(머리말 또는 헤더 없는 문서): 페이지별 fallback 청크
                    if current is None or current["start"] != page["page"]:
                        flush()
                        current = {"clause_id": f"p.{page['page']}", "title": "",
                                   "lines": [], "start": page["page"], "end": page["page"]}
                    current["lines"].append(line)
                else:
                    current["lines"].append(line)
                    current["end"] = page["page"]
        flush()

    return out


def split_by_length(pages: list[dict], chunk_size: int = 500, overlap: int = 100,
                    version: str = "default") -> list[Clause]:
    """비교 실험용 베이스라인: 페이지별 고정 길이(문자) 슬라이딩 윈도 분할."""
    if not 0 <= overlap < chunk_size:
        raise ValueError("overlap은 0 이상 chunk_size 미만이어야 합니다.")
    step = chunk_size - overlap
    out: list[Clause] = []
    for page in pages:
        text = page["text"]
        start = 0
        while start < len(text):
            piece = text[start:start + chunk_size]
            if piece.strip():
                out.append(_make(version, page["source"], f"p.{page['page']}", "", piece,
                                 page["page"], page["page"], len(out)))
            if start + chunk_size >= len(text):
                break
            start += step
    return out
