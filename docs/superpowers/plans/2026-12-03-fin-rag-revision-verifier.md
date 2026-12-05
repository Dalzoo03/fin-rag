# 금융 약관 개정 분석 및 근거 검증 시스템 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 구버전·신버전 금융 약관 PDF를 조항 단위로 파싱·매칭해 개정 영향을 분석하고, `chunk_id` 기반 원문 근거 검증 게이트와 청킹 독립적 3종 정량 비교 실험 하네스를 갖춘 RAG 시스템을 구축한다.

**Architecture:** 기존 PyMuPDF 페이지 추출(`app/parser.py`) 위에 고유 `chunk_id`를 부여하는 조항 분할기(`app/chunker.py`), 정렬 점수와 원시 관련성 점수를 분리한 하이브리드 검색기(`app/retriever.py`), 검색 보류 판단과 인용·수치 검증을 분리한 게이트(`app/verifier.py`), 구/신 조항 매칭 및 Diff(`app/diff.py`)를 독립 모듈로 쌓는다. FastAPI(`app/main.py`)는 `EmbedFn`과 `GenerateFn`을 주입받아 오프라인 테스트가 가능하며, 검증 실패 시 답변을 보류 메시지로 교체한다.

**Tech Stack:** Python 3.11+, FastAPI, PyMuPDF (`fitz`), Pydantic v2, OpenAI SDK (`text-embedding-3-small`, `gpt-4o-mini`), `pytest`, `httpx` (`requirements-dev.txt`에 테스트 의존성 분리)

**Spec:** 대화에서 합의된 취업용 포트폴리오 기획 ("금융 약관 개정 분석 및 근거 검증 시스템": ① 약관 개정 영향 분석 + ③ 답변 근거 검증 + 3종 비교 실험 & 자체 평가셋)

## Global Constraints

- v1 범위는 **텍스트 조항 개정 비교 + `chunk_id` 기반 인용·수치 검증 게이트 + 3종 정량 비교 실험**으로 한정한다.
- 복잡한 표·각주 구조 파싱 및 `"제○조에 따른다"` 교차 참조 자동 추적은 v1 범위에서 제외한다.
- 수치 검증은 **실제로 인용된 조항 원문 내에 해당 수치가 존재하는지**만 확인하며, 조건·주어 일치까지 보장하지는 않는다(코드 주석과 README에 제한 명시).
- `.env`, API 키, 실제 개인정보·비공개 금융 문서는 커밋하지 않는다. 테스트·샘플 데이터는 비식별 텍스트로 작성한다.
- 모든 단위 테스트(`pytest`)는 `OPENAI_API_KEY` 없이 오프라인에서 통과해야 한다.

## Review Focus

- **문서 경계 분리:** `load_data_dir`로 여러 PDF 페이지가 이어져 들어올 때, `source`가 바뀌면 이전 문서의 마지막 조항에 다음 문서 텍스트가 병합되지 않고 즉시 분리되어야 한다. (Task 1)
- **고유 `chunk_id` 보장:** 서로 다른 문서·버전에 모두 `제1조`가 있어도 `chunk_id`가 충돌하지 않아야 하며, 다른 문서의 같은 조항 번호를 인용해도 검증을 통과하지 못해야 한다. (Task 1, Task 3)
- **인용하지 않은 조항의 수치 차단:** 검색된 3개 조항 중 `chunk A`만 인용했는데 답변에 `chunk B`에만 있는 숫자가 들어가면 `unverified_numbers`로 탐지되고 최종 응답이 보류되어야 한다. (Task 3, Task 5)
- **RRF 순위 점수와 관련성 점수 분리:** RRF 점수는 순위 기반이므로 답변 보류(`should_abstain`)에 쓰지 않고, 원시 관련성 점수(`relevance_score`)로 판단해야 한다. (Task 2, Task 3)
- **청킹 독립적 평가:** 길이 분할 청크에는 `제2조` ID가 없으므로, 평가 하네스는 `(source, page, must_contain)` 기준으로 조항 분할과 길이 분할을 공정하게 비교해야 한다. (Task 6)

---

### Task 0: 테스트 환경 설정 (`requirements-dev.txt`)

**Files:**
- Create: `requirements-dev.txt`

- [ ] **Step 1: `requirements-dev.txt` 생성**

```text
pytest>=8.0.0
httpx>=0.27.0
```

- [ ] **Step 2: 테스트 도구 설치 및 기존 테스트 통과 확인**

Run: `pip install -r requirements-dev.txt && pytest -v`
Expected: `tests/test_parser.py::test_load_empty_dir` PASS

- [ ] **Step 3: Commit**

```bash
git add requirements-dev.txt
git commit -m "chore: add dev test dependencies (pytest, httpx)"
```

---

### Task 1: 고유 `chunk_id` 조항 분할기 및 길이 분할 베이스라인 (`app/chunker.py`)

**Files:**
- Create: `app/chunker.py`
- Test: `tests/test_chunker.py`

**Interfaces:**
- Consumes: `app/parser.py`의 `extract_pages` / `load_data_dir` 출력 형식 `list[dict]` (`{"source": str, "page": int, "text": str}`)
- Produces:
  - `Clause(BaseModel)`:
    - `chunk_id: str` (형식: `f"{version}:{source}:{clause_id}:p{page_start}-{page_end}:{seq}"`)
    - `source: str`, `version: str`, `clause_id: str`, `title: str`, `text: str`
    - `page_start: int`, `page_end: int`
  - `split_into_clauses(pages: list[dict], version: str = "default") -> list[Clause]`
  - `split_by_length(pages: list[dict], chunk_size: int = 500, overlap: int = 100, version: str = "default") -> list[Clause]`

- [ ] **Step 1: Write the failing tests in `tests/test_chunker.py`**

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_chunker.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.chunker'`

- [ ] **Step 3: Implement `Clause`, `split_into_clauses`, `split_by_length` in `app/chunker.py`**

`pages`를 순회할 때 `page["source"]`가 바뀌면 진행 중이던 조항을 즉시 flush하고 새 문서 단위로 처리한다. 정규식 `r"^(제\s*\d+\s*조(?:의\s*\d+)?)\s*(?:\(([^)]+)\))?"`로 라인 단위 매칭하며, 문서 내 조항 헤더가 전혀 없으면 페이지별 `p.{page}` fallback 청크를 생성한다. 모든 청크에 전역 고유 `chunk_id`를 부여한다.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_chunker.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add app/chunker.py tests/test_chunker.py
git commit -m "feat: add clause chunker with unique chunk_id and doc boundary handling"
```

---

### Task 2: 정렬 점수·관련성 점수 분리 하이브리드 검색기 (`app/retriever.py`)

**Files:**
- Create: `app/retriever.py`
- Test: `tests/test_retriever.py`

**Interfaces:**
- Consumes: `app.chunker.Clause`
- Produces:
  - `EmbedFn = Callable[[list[str]], list[list[float]]]`
  - `SearchResult(BaseModel)`:
    - `clause: Clause`
    - `rank_score: float` (정렬용 점수: BM25 / Cosine / RRF)
    - `relevance_score: float` (보류 판단용 원시 관련성 점수: 0.0~1.0 정규화 또는 Cosine/BM25 원시 점수)
    - `method: str`
  - `tokenize(text: str) -> list[str]`
  - `make_openai_embed_fn(api_key: str, model: str = "text-embedding-3-small") -> EmbedFn`
  - `BM25Retriever(clauses: list[Clause])` with `.search(query: str, top_k: int = 5) -> list[SearchResult]`
  - `VectorRetriever(clauses: list[Clause], embed_fn: EmbedFn)` with `.search(query: str, top_k: int = 5) -> list[SearchResult]`
  - `HybridRetriever(clauses: list[Clause], embed_fn: EmbedFn)` with `.search(query: str, top_k: int = 5, rrf_k: int = 60) -> list[SearchResult]`

- [ ] **Step 1: Write the failing tests in `tests/test_retriever.py`**

```python
from app.chunker import Clause
from app.retriever import BM25Retriever, HybridRetriever, VectorRetriever


def _sample_clauses() -> list[Clause]:
    return [
        Clause(chunk_id="v1:a.pdf:제1조:p1-1:0", source="a.pdf", version="v1", clause_id="제1조", title="목적", text="이 약관은 예금 거래를 규정한다.", page_start=1, page_end=1),
        Clause(chunk_id="v1:a.pdf:제12조:p3-3:1", source="a.pdf", version="v1", clause_id="제12조", title="중도해지 수수료", text="중도해지 시 수수료 1.5%를 부과한다.", page_start=3, page_end=3),
        Clause(chunk_id="v1:a.pdf:제15조:p4-4:2", source="a.pdf", version="v1", clause_id="제15조", title="면책", text="천재지변으로 인한 손해는 보상하지 않는다.", page_start=4, page_end=4),
    ]


def test_bm25_finds_exact_clause_and_returns_zero_for_unrelated():
    retriever = BM25Retriever(_sample_clauses())
    hit = retriever.search("제12조 중도해지 수수료", top_k=2)
    assert hit[0].clause.clause_id == "제12조"
    assert hit[0].relevance_score > 0

    miss = retriever.search("우주선 발사 비용", top_k=2)
    assert miss[0].relevance_score == 0.0


def test_hybrid_keeps_raw_relevance_separate_from_rrf_rank_score():
    def fake_embed(texts: list[str]) -> list[list[float]]:
        return [[1.0 if "수수료" in t else 0.0, 1.0 if "면책" in t else 0.0] for t in texts]

    retriever = HybridRetriever(_sample_clauses(), embed_fn=fake_embed)
    results = retriever.search("중도해지 수수료", top_k=2)
    assert results[0].clause.clause_id == "제12조"
    assert results[0].method == "hybrid"
    assert results[0].rank_score != results[0].relevance_score
    assert results[0].relevance_score >= 0.9
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_retriever.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.retriever'`

- [ ] **Step 3: Implement `app/retriever.py`**

표준 라이브러리(`math`, `re`, `collections.Counter`)로 BM25(`k1=1.5, b=0.75`)와 코사인 유사도를 구현한다. `HybridRetriever`는 `rank_score`에 RRF 점수를 넣고, `relevance_score`에는 `max(cosine_score, bm25_hit_ratio)`(실제 의미·키워드 일치도)를 넣어 순위 점수와 보류 판단 점수를 분리한다.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_retriever.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/retriever.py tests/test_retriever.py
git commit -m "feat: add BM25, vector, and RRF hybrid retrievers with separate relevance score"
```

---

### Task 3: 검색 보류 판단 및 `chunk_id` 근거 검증 게이트 (`app/verifier.py`)

**Files:**
- Create: `app/verifier.py`
- Test: `tests/test_verifier.py`

**Interfaces:**
- Consumes: `app.chunker.Clause`, `app.retriever.SearchResult`
- Produces:
  - `ABSTAIN_MESSAGE = "문서에서 충분한 근거를 확인할 수 없습니다."`
  - `VerificationResult(BaseModel)`:
    - `passed: bool`
    - `abstained: bool`
    - `resolved_citations: list[str]` (서버가 `chunk_id`에서 변환한 `"파일명 (버전) p.페이지 조항ID"`)
    - `invalid_chunk_ids: list[str]`
    - `unverified_numbers: list[str]`
    - `reason: str`
  - `extract_numbers(text: str) -> set[str]`
  - `should_abstain(results: list[SearchResult], min_relevance: float = 0.2) -> tuple[bool, str]`
  - `verify_grounded_answer(answer: str, cited_chunk_ids: list[str], available_chunks: dict[str, Clause]) -> VerificationResult`

- [ ] **Step 1: Write the failing tests in `tests/test_verifier.py`**

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_verifier.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.verifier'`

- [ ] **Step 3: Implement `app/verifier.py`**

`should_abstain`은 검색 결과가 비어 있거나 최고 `relevance_score < min_relevance`일 때 `(True, reason)`을 반환한다. `verify_grounded_answer`는 `cited_chunk_ids`가 비어 있거나 `available_chunks`에 없는 ID가 있으면 실패 처리하고, **실제로 인용된 청크들의 텍스트 합집합에서만** `extract_numbers` 교차 검증을 수행한다.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_verifier.py -v`
Expected: PASS (4 passed)

- [ ] **Step 5: Commit**

```bash
git add app/verifier.py tests/test_verifier.py
git commit -m "feat: separate relevance abstention from chunk_id citation and numeric verification"
```

---

### Task 4: 구/신 약관 조항 매칭 및 개정 Diff 분석기 (`app/diff.py`)

**Files:**
- Create: `app/diff.py`
- Test: `tests/test_diff.py`

**Interfaces:**
- Consumes: `app.chunker.Clause`, `app.retriever.tokenize`, `app.verifier.extract_numbers`
- Produces:
  - `ClauseDiff(BaseModel)`: `status: Literal["modified", "added", "removed", "unchanged"]`, `old_clause: Clause | None`, `new_clause: Clause | None`, `match_score: float`, `match_reason: str`, `removed_numbers: list[str]`, `added_numbers: list[str]`
  - `match_clauses(old_clauses: list[Clause], new_clauses: list[Clause], threshold: float = 0.35) -> list[ClauseDiff]`

- [ ] **Step 1: Write the failing tests in `tests/test_diff.py`**

```python
from app.chunker import Clause
from app.diff import match_clauses


def test_matches_shifted_clause_number_and_detects_number_change():
    old = [
        Clause(chunk_id="old:o.pdf:제10조:p2-2:0", source="o.pdf", version="old", clause_id="제10조", title="중도해지 수수료", text="중도해지 수수료는 1.5%로 한다.", page_start=2, page_end=2),
    ]
    new = [
        Clause(chunk_id="new:n.pdf:제10조:p2-2:0", source="n.pdf", version="new", clause_id="제10조", title="정의", text="이 약관에서 사용하는 용어는 다음과 같다.", page_start=2, page_end=2),
        Clause(chunk_id="new:n.pdf:제11조:p3-3:1", source="n.pdf", version="new", clause_id="제11조", title="중도해지 수수료", text="중도해지 수수료는 2.0%로 한다.", page_start=3, page_end=3),
    ]
    diffs = match_clauses(old, new)
    modified = [d for d in diffs if d.status == "modified"]
    added = [d for d in diffs if d.status == "added"]

    assert len(modified) == 1
    assert modified[0].old_clause.clause_id == "제10조"
    assert modified[0].new_clause.clause_id == "제11조"
    assert "1.5%" in modified[0].removed_numbers
    assert "2.0%" in modified[0].added_numbers
    assert len(added) == 1
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_diff.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'app.diff'`

- [ ] **Step 3: Implement `ClauseDiff` and `match_clauses` in `app/diff.py`**

제목 유사도(0.5) + 본문 토큰 Jaccard 유사도(0.5)로 모든 `(old, new)` 쌍의 점수를 계산해 높은 점수 순으로 1:1 greedy 매칭한다(`score >= threshold`).

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_diff.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add app/diff.py tests/test_diff.py
git commit -m "feat: add clause-level revision matching and diff analyzer"
```

---

### Task 5: 생성 계약·차단 게이트가 통합된 FastAPI (`/ask`, `/compare`) (`app/main.py`)

**Files:**
- Modify: `app/main.py`
- Test: `tests/test_api.py`

**Interfaces:**
- Consumes: `app.parser`, `app.chunker`, `app.retriever`, `app.verifier`, `app.diff`
- Produces:
  - `GeneratedAnswer(BaseModel)`: `answer: str`, `cited_chunk_ids: list[str]`, `found_in_doc: bool`
  - `GenerateFn = Callable[[str, str], GeneratedAnswer]` (`(context, question) -> GeneratedAnswer`)
  - `AskResponse(BaseModel)`: `answer: str`, `citations: list[str]`, `found_in_doc: bool`, `abstained: bool`, `verification: VerificationResult`
  - `CompareRequest(BaseModel)`: `old_pdf: str`, `new_pdf: str`, `question: str`
  - `CompareResponse(BaseModel)`: `answer: str`, `citations: list[str]`, `found_in_doc: bool`, `abstained: bool`, `diffs: list[ClauseDiff]`, `verification: VerificationResult`
  - **차단 게이트 규칙:** `should_abstain`이 True이거나 `verify_grounded_answer(...).passed`가 False이면, 최종 응답의 `answer`를 `ABSTAIN_MESSAGE`로 교체하고 `citations=[]`, `found_in_doc=False`, `abstained=True`로 반환한다.

- [ ] **Step 1: Write the failing tests in `tests/test_api.py`**

```python
from fastapi.testclient import TestClient
from app.main import GeneratedAnswer, app, get_embed_fn, get_generate_fn
from app.verifier import ABSTAIN_MESSAGE

client = TestClient(app)


def test_health():
    res = client.get("/health")
    assert res.status_code == 200


def test_compare_rejects_missing_pdf():
    res = client.post("/compare", json={"old_pdf": "missing1.pdf", "new_pdf": "missing2.pdf", "question": "수수료 변경?"})
    assert res.status_code == 400


def test_ask_blocks_unverified_answer_with_abstain_message(monkeypatch):
    monkeypatch.setattr("app.main.load_data_dir", lambda _: [
        {"source": "terms.pdf", "page": 1, "text": "제1조(수수료)\n중도해지 수수료는 1.5%이다."}
    ])
    app.dependency_overrides[get_embed_fn] = lambda: (lambda texts: [[1.0] for _ in texts])
    app.dependency_overrides[get_generate_fn] = lambda: (
        lambda ctx, q: GeneratedAnswer(answer="수수료는 9.9%입니다.", cited_chunk_ids=["default:terms.pdf:제1조:p1-1:0"], found_in_doc=True)
    )
    try:
        res = client.post("/ask", json={"question": "중도해지 수수료?"})
        body = res.json()
        assert res.status_code == 200
        assert body["abstained"] is True
        assert body["found_in_doc"] is False
        assert body["answer"] == ABSTAIN_MESSAGE
    finally:
        app.dependency_overrides.clear()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_api.py -v`
Expected: FAIL (`ImportError: cannot import name 'GeneratedAnswer'`)

- [ ] **Step 3: Update `app/main.py`**

`Depends(get_embed_fn)`과 `Depends(get_generate_fn)`로 외부 OpenAI 호출을 주입 가능하게 구성한다. `/ask`는 `should_abstain` → `generate_fn` → `verify_grounded_answer` 순으로 실행하고, `/compare`는 `old_pdf`/`new_pdf`를 `data/` 내부 경로로 제한해 로드한 뒤 `match_clauses` → `generate_fn` → `verify_grounded_answer`(검색 점수 없이 `diffs`의 구/신 청크 사전으로 검증)를 실행한다. 두 엔드포인트 모두 검증 실패 시 `ABSTAIN_MESSAGE`로 응답을 차단·교체한다.

- [ ] **Step 4: Run test to verify it passes**

Run: `pytest tests/test_api.py -v`
Expected: PASS (3 passed)

- [ ] **Step 5: Commit**

```bash
git add app/main.py tests/test_api.py
git commit -m "feat: integrate DI-based RAG, blocking verification gate, and /compare API"
```

---

### Task 6: 청킹 독립적 3종 비교 실험 하네스 (`eval/run_eval.py`)

**Files:**
- Create: `eval/sample_dataset.json`
- Create: `eval/run_eval.py`
- Test: `tests/test_eval.py`

**Interfaces:**
- Consumes: `app.chunker`, `app.retriever`, `app.verifier`
- Produces:
  - 평가셋 항목 스키마:
    - `question: str`
    - `should_abstain: bool`
    - `expected_evidence: list[dict]` (`{"source": str, "page": int, "must_contain": str}`) — 청킹 방식과 무관한 원문 위치·키워드 기준
    - `candidate_answer: str`, `candidate_cited_chunk_ids: list[str]` (검증 전/후 비교용)
  - `evaluate_retrieval(queries: list[dict], retriever, top_k: int = 3) -> dict` (`recall_at_k`, `mrr`)
  - `evaluate_verification(queries: list[dict], chunks_by_id: dict[str, Clause]) -> dict` (`abstain_f1`, `hallucination_block_rate`)
  - CLI: `python -m eval.run_eval --dataset eval/sample_dataset.json` → 3종 비교 실험 Markdown 표 출력

- [ ] **Step 1: Write the failing test in `tests/test_eval.py`**

```python
from app.chunker import split_by_length, split_into_clauses
from app.retriever import BM25Retriever
from eval.run_eval import evaluate_retrieval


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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_eval.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'eval'`

- [ ] **Step 3: Implement `eval/sample_dataset.json` and `eval/run_eval.py`**

비식별 가상 약관 구/신 텍스트와 샘플 질문셋(정상·예외·미존재·환각 수치 케이스)을 `eval/sample_dataset.json`에 작성하고, `eval/run_eval.py`에서 ① 길이 vs 조항 분할, ② 벡터 vs 하이브리드 검색, ③ 근거 검증 전·후 차단율·거절 F1을 계산해 Markdown 표로 출력한다.

- [ ] **Step 4: Run full test suite**

Run: `pytest -v`
Expected: All tests PASS

- [ ] **Step 5: Commit**

```bash
git add eval/sample_dataset.json eval/run_eval.py tests/test_eval.py
git commit -m "feat: add chunking-agnostic evaluation harness for 3-way experiments"
```
