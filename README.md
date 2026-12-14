# fin-rag (금융 약관 개정 분석 및 근거 검증 RAG 시스템)

구버전·신버전 금융 약관 PDF를 조항 단위로 파싱·매칭해 개정 영향(금액·기간·조건 변경)을 분석하고, `chunk_id` 기반 원문 근거 검증 차단 게이트와 3종 정량 비교 실험 하네스를 제공하는 RAG 시스템입니다.

## 핵심 기능 (v1)

- **조항 단위 분할 (`app/chunker.py`):** `제N조(제목)` 패턴으로 분할하고 페이지 경계에 걸친 조항을 병합합니다. 문서 경계(`source`)에서 병합을 차단하고, 본문의 조항 참조(`제2조에 따른...`) 오분할을 방지하며, 모든 청크에 전역 고유 `chunk_id`를 부여합니다.
- **하이브리드 검색 (`app/retriever.py`):** 표준 라이브러리 기반 BM25 + 벡터 검색을 RRF로 결합합니다. 정렬용 `rank_score`와 답변 보류 판단용 원시 `relevance_score`를 분리합니다.
- **근거 검증 차단 게이트 (`app/verifier.py`):** 검색 관련성이 낮거나, 모델이 반환한 `chunk_id`가 검색 결과에 없거나, 답변의 수치(부호·단위 포함, 예: `-1.5%`, `30일`)가 **실제로 인용한 조항 원문**에 없으면 답변을 보류 메시지(`ABSTAIN_MESSAGE`)로 교체합니다.
- **구/신 약관 개정 비교 (`app/diff.py`, `POST /compare`):** 조항 번호가 밀리거나 표현이 바뀐 구/신 조항을 제목·본문 유사도로 1:1 매칭하고, 수치 변경점(`removed_numbers`, `added_numbers`)을 추출해 근거 검증된 요약 답변을 제공합니다.
- **정량 비교 실험 하네스 (`eval/run_eval.py`):** 청킹 방식에 독립적인 `(source, page, must_contain)` 정답 기준으로 ① 청킹, ② 검색, ③ 근거 검증 게이트 전·후를 자동 측정합니다.

## 폴더 구조

```text
fin-rag/
├── data/                 # 금융 약관 PDF (구버전/신버전, 비공개 문서는 커밋 금지)
├── app/
│   ├── parser.py         # PyMuPDF 페이지별 텍스트 추출
│   ├── normalize.py      # 수치(부호·단위 포함) 및 텍스트 정규화
│   ├── chunker.py        # 조항 단위 분할 + 길이 분할 베이스라인
│   ├── retriever.py      # BM25 / 벡터 / RRF 하이브리드 검색
│   ├── verifier.py       # 검색 보류 판단 + chunk_id·수치 검증 게이트
│   ├── diff.py           # 구/신 조항 매칭 및 수치 변경점 추출
│   └── main.py           # FastAPI 서버 (/health, /ask, /compare)
├── eval/
│   ├── sample_dataset.json  # 비식별 가상 약관 샘플 평가셋 (12개 질의)
│   └── run_eval.py          # 3종 비교 실험 CLI
├── tests/                # 오프라인 pytest 단위/API 테스트 (32건)
├── docs/
│   ├── superpowers/plans/   # 구현 계획서
│   └── mediator-log.md      # 멀티 에이전트 중재·리뷰·판단 근거 로그
├── requirements.txt
└── requirements-dev.txt
```

## 시작하기

협업 및 AI 에이전트 작업 전에는 [에이전트 규칙](AGENTS.md)과 [브랜치 규칙](CONTRIBUTING.md)을 확인하세요.

```bash
cd ~/Desktop/fin-rag
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt

cp .env.example .env
# .env 파일에 OPENAI_API_KEY 입력 (테스트와 오프라인 실험은 API 키 불필요)
```

유료 API 키 없이 로컬 Ollama로 실행하려면 `.env`에 OpenAI 호환 주소를 지정한다(`OPENAI_API_KEY` 생략 가능):

```bash
ollama pull qwen2.5:3b && ollama pull bge-m3
OPENAI_BASE_URL=http://localhost:11434/v1
OPENAI_MODEL=qwen2.5:3b
OPENAI_EMBED_MODEL=bge-m3
```

## 실행 및 검증

```bash
# 1. 전체 오프라인 테스트 (API 키 불필요)
pytest -v

# 2. 3종 비교 실험 (오프라인 로컬 해시 임베딩)
python -m eval.run_eval --dataset eval/sample_dataset.json

# 3. OpenAI 실제 임베딩으로 비교 실험 (.env 필요)
python -m eval.run_eval --dataset eval/sample_dataset.json --openai

# 4. API 서버 실행 (http://127.0.0.1:8000/docs 에서 /ask, /compare 테스트)
uvicorn app.main:app --reload
```

## 3종 비교 실험 결과 (로컬 `bge-m3` 30문항 실측)

> 아래 수치는 `eval/extended_dataset.json`(비식별 합성 약관, 질의 30개: 검색 18개 + 차단 12개, `top_k=3`, 로컬 Ollama `bge-m3`, API 비용 0원) 기준 실측값입니다.

### ① 청킹: 길이 분할 vs 조항 분할 (BM25)

| 방식 | 청크 수 | Recall@3 | MRR | n | avg_ms |
|---|---:|---:|---:|---:|---:|
| 길이 분할 (80자/중첩 20) | 16 | 0.944 | 0.713 | 18 | 0.028 |
| 조항 분할 | 19 | **1.000** | 0.685 | 18 | 0.029 |

### ② 검색: BM25 vs 벡터 vs 하이브리드 (조항 분할)

| 검색기 | Recall@3 | MRR | n | avg_ms |
|---|---:|---:|---:|---:|
| BM25 | 1.000 | 0.685 | 18 | 0.143 |
| 벡터 (`bge-m3`) | 1.000 | **0.861** | 18 | 37.818 |
| 하이브리드 RRF (`bge-m3`) | 1.000 | 0.741 | 18 | 39.084 |

### ③ 근거 검증 게이트 전·후

| 설정 | 환각 차단율 | 정상 답변 오차단율 | 거절 F1 | avg_ms |
|---|---:|---:|---:|---:|
| 검증 전 (게이트 없음) | 0.000 | 0.000 | 0.000 | 0.000 |
| 검증 후 (검색 보류 + `chunk_id`·수치 검증) | **1.000** | **0.000** | **1.000** | 36.422 |

## v2 로컬 LoRA 파인튜닝 전·후 비교 (`Qwen2.5-3B-Instruct-4bit`, Apple Silicon MLX)

> 평가셋(`eval/sample_dataset.json`, 12문항)과 질문·문서 중복 0건인 별도 학습셋(`train=75`, `valid=15`)으로 MLX LoRA(16 layers, rank 8, trainable `0.216%`)를 학습한 동일 조건 hold-out 실측 결과입니다.

| 모델 | parse 성공률 | 근거 통과율 | **거절 F1** | **환각 차단율** | 정상 오차단율 | avg_ms |
|---|---:|---:|---:|---:|---:|---:|
| **BASE (`Qwen2.5-3B-Instruct-4bit`)** | 1.000 | 1.000 | 0.500 | 0.333 | 0.000 | 1812.7 ms |
| **LoRA 300 iter (과적합 실패)** | 0.000 | 0.000 | 0.667 | 1.000 | 1.000 | 633.1 ms |
| **LoRA 40 iter (`lr=5e-6`, 조기종료)** | 0.917 | **1.000** | **0.667 (+0.167)** | **0.500 (+0.167)** | **0.000** | 1932.1 ms |

- 300 iter 학습 시 `iter 60`에서 `train_loss 0.000`에 도달하며 소규모 데이터 과적합이 발생했으나, `iters=40, lr=5e-6` 조기종료(`val_loss 2.443 → 0.253`)로 정상 답변 품질(`근거 통과율 1.000`, `정상 오차단율 0.000`)을 유지하면서 거절 F1과 환각 차단율을 모두 `+0.167` 개선했습니다.

## v2.1 실제 공개 은행 약관 PDF 검증 (`kb_loan_terms.pdf` vs `woori_loan_terms.pdf`)

> 실제 은행권 공개 여신거래기본약관 PDF 2종(로컬 `data/`, 커밋 제외)을 투입해 실문서 실패 케이스를 진단·수정하고, KB 약관 20문항(정상 14 + 거절 6)으로 `bge-m3` 및 `BASE vs LoRA-40`을 실측했습니다.

### 실문서 파싱·매칭 개선 (Before → After)

| 지표 | Before (`main`) | After (`fcf76fc`) | 발견한 실문서 실패 원인 |
|---|---:|---:|---|
| 우리은행 조항 분할 수 | 3개 | **24개** | PDF 추출 시 `제1 조적용범위` 띄어쓰기 붕괴 |
| KB국민은행 조항 제목 추출 | 0 / 25 | **25 / 25** | 괄호 없는 `제1조 적용범위` 형식 미지원 |
| KB vs 우리은행 조항 매칭 수 | 0건 (0%) | **17건 (73.9%)** | 번호 밀림(`제17→16조`, `제21→19조` 등) 실제 연결 |

### 실문서 20문항 검색 & E2E 생성 (`kb_loan_terms.pdf`, `bge-m3`, API 비용 0원)

- **검색 (`top_k=3`):** 길이 분할 BM25 `MRR 0.893` → 조항 분할 BM25 / 벡터 `bge-m3` / 하이브리드 `bge-m3` 모두 **`MRR 0.929`** (`Recall@3 0.929`)
- **E2E 생성 (`Hybrid bge-m3`):**
  - **BASE (`Qwen2.5-3B-Instruct-4bit`):** `parse 0.850` / **`grounded_pass 1.000`** / **`abstain_f1 0.909`** / `false_block 0.000` / `8569.5 ms`
  - **LoRA-40 (`finetune/fused-model-40`):** **`parse 0.950 (+0.100)`** / `grounded_pass 0.857` / `abstain_f1 0.769` / `false_block 0.143` / **`7836.2 ms (-8.6%)`**
- **발견한 한계:** 단문 합성 데이터로 학습한 LoRA-40은 실문서에서도 JSON 형식 준수율(`+0.100`)과 응답 속도(`-8.6%`)를 높였으나, 조항당 1,000~2,500자에 달하는 장문 실문서에서는 과보류(`false_block 0.143`)가 발생해 **합성 단문 vs 장문 실문서 간 분포 차이(Distribution Shift)**를 확인했습니다.

## v3 Agentic RAG — 교차 참조 자율 탐색 (`app/agent.py`, `POST /ask/agent`)

- **동작 방식:** 1차 검색(`search_clauses`)으로 찾은 약관 조항에 `"제7조에 의한..."`, `"제16조 제2항에 의한..."` 같은 교차 참조가 있으면, 에이전트가 `get_clause` 도구를 자율 호출해 참조 조항을 컨텍스트에 추가하고 실행 궤적(`trace: list[ToolTrace]`)을 기록합니다. 순환 참조(`A ↔ B`)는 `visited` 집합과 `max_steps` 상한으로 차단하며, 최종 답변은 기존 근거·수치 검증 게이트(`_gate`)를 동일하게 통과합니다.
- **실제 KB은행 PDF 교차 참조 4문항 실측 (`kb_loan_terms.pdf`, `top_k=1`, `max_steps=3`):**
  - Single-shot RAG: 참조 대상 조항 Recall **`1/4 (25%)`**
  - **Agentic RAG:** 참조 대상 조항 Recall **`4/4 (100%)`** (`제8조→제7조`, `제18조→제16조`, `제12조→제10조` 자율 탐색 완료)

## v4 MCP 서버 (`app/mcp_server.py`)

공식 `mcp>=2.0.0` (`MCPServer("fin-rag")`) SDK로 핵심 금융 약관 기능을 외부 AI 에이전트(Claude Desktop, Cursor 등)에서 바로 호출할 수 있는 표준 MCP 도구 3종으로 노출합니다.

- `search_financial_terms(question, top_k=3, include_cross_refs=True, data_dir="data")` — 조항 단위 검색 + 1-hop 교차 참조 자동 확장 + 보류 판단
- `compare_financial_terms(old_pdf, new_pdf, data_dir="data")` — 구/신 약관 조항 매칭 및 수치 변경점 Diff (`data_dir` 외부 경로·심볼릭 링크 차단)
- `verify_financial_answer(answer, cited_chunk_ids, data_dir="data")` — 외부 에이전트가 작성한 답변의 `chunk_id`·부호·단위 수치 원문 대조 검증

```bash
# MCP stdio 서버 실행
python -m app.mcp_server
```

## v5 LLMOps — 관측성 트레이싱 & 평가 회귀 CI (`app/telemetry.py`, `.github/workflows/ci.yml`)

- **프라이버시 안전 트레이싱 & 메트릭 (`GET /metrics`):** `/ask`, `/ask/agent`, `/compare` 호출 시 질문 원문·금융 문서 본문·API 키는 제외하고 지연시간(`latency_ms`), 검증 통과/보류 여부, 스텝 수, 인용 수만 메모리 링버퍼(최근 1,000건) 및 선택적 JSONL(`FIN_RAG_TRACE_LOG`)로 기록해 실시간 집계합니다.
- **평가 회귀 차단 CI (`.github/workflows/ci.yml`):** `main` push 및 PR마다 Python 3.12 환경에서 전체 `pytest`와 두 평가셋(`sample`, `extended`)의 `--min-recall 0.9 --min-abstain-f1 0.95` 회귀 게이트를 자동 실행합니다.

## 알려진 제한사항 (v5)

- **수치 검증 범위:** 답변의 수치(부호·단위 포함)가 *실제로 인용된 조항 원문*에 존재하는지만 확인합니다. 해당 수치가 같은 조건·주어에 대한 것인지는 보장하지 않습니다.
- **문서 구조:** 복잡한 표·각주 구조 파싱은 v3 범위 밖입니다.
- **LoRA 장문 일반화:** 현재 LoRA-40은 단문 합성 데이터(75건)로 학습되어 장문 실문서에서 과보류 경향이 있으며, 장문 약관 학습 데이터 확장이 후속 과제입니다.
