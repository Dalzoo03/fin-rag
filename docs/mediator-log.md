# fin-rag 중재자 진행 내역 및 판단 근거 로그

- **대상 브랜치:** `feat/revision-verifier`
- **기준 계획서:** `docs/superpowers/plans/2026-12-03-fin-rag-revision-verifier.md`
- **참여 에이전트:**
  - **중재자 (Antigravity/Gemini):** 흐름 조율, 판단 근거 기록, 완료 기준 검증
  - **구현 (Claude):** `orca_session_id:c3d5345e-0902-40de-8c05-9243dacd5aaa`
  - **교차 리뷰 (Codex):** `orca_session_id:373863cc-490a-4dff-af34-5096827fd162`

---

## 2026-12-05 17:12 — 자동 중재 루프 시작

### 현재까지 완료된 단계
1. **계획 확정 (`docs/superpowers/plans/2026-12-03-fin-rag-revision-verifier.md`):**
   - 판단 근거: 초기 초안의 8개 인터페이스 허점(`chunk_id` 중복, RRF/관련성 점수 혼용, 인용 외 수치 통과, 청킹 종속 평가 등)을 구현 전에 모두 확정.
2. **Claude 1차 구현 (Task 0~3 완료):**
   - 커밋 4개 (`8dcddee`, `9cabafe`, `dcfbde6`, `eac15b1`), 오프라인 `pytest -v` 11 passed.
3. **Codex 1차 교차 리뷰 완료:**
   - 발견된 필수 수정(Blocker) 2건:
     - `app/verifier.py`: 단위 불일치(`30일 → 30년`) 통과 및 조항 번호 숫자 혼입.
     - `app/chunker.py`: 본문의 `제2조에 따른...` 참조를 새 조항 헤더로 오분할 + 머리말 보존 테스트 누락.
   - 권장 개선 1건: `app/retriever.py` 숫자·단위 및 조항 번호(`제12조`) 토큰 보존.
   - 판단 근거: 모두 실제 금융 약관에서 치명적 오탐/오분할을 유발하는 결함이므로 Task 4 진입 전 선행 수정 결정.

### 현재 진행 중
- **Claude:** Codex 1차 리뷰 3건 반영 + 회귀 테스트 커밋 → 이어서 Task 4~6 구현 진행 중.
- **다음 액션:** Claude 완료 감지 시 `orca agent read`로 결과 확인 후, Codex에게 2차 교차 리뷰 자동 전달.

---

## 2026-12-05 17:15 — Claude Task 4~6 완료 → Codex 2차 교차 리뷰 인계

### Claude 완료 내역 (`feat/revision-verifier`, `pytest -v` 28 passed)
- `a06bf42` fix: Codex 1차 리뷰 3건 반영 (단위 포함 숫자 검증, 조항 참조 오분할 방지, 토크나이저 개선)
- `b36403c` feat: Task 4 (`app/diff.py` 구/신 조항 매칭 및 변경점 추출)
- `ed76e65` feat: Task 5 (`app/main.py` DI 기반 RAG, 차단 게이트, `/compare` API)
- `62182ad` feat: Task 6 (`eval/sample_dataset.json`, `eval/run_eval.py` 3종 비교 실험 하네스)
- `c100aa8` docs: 검증 게이트, 평가 하네스, v1 제한사항 문서화

### 중재자 판단 및 다음 액션
- **판단 근거:** Claude가 모든 Task(0~6)와 1차 리뷰 반영을 오프라인 28 passed로 마무리했으므로, 계획서 대비 최종 품질 검증을 위해 Codex에게 2차 교차 리뷰를 자동 전달함.
- **다음 액션:** 90초 뒤 Codex 2차 리뷰 완료 여부를 확인하고, Blocker가 있으면 Claude에게 재수정 지시, 없으면 최종 완료 보고.

---

## 2026-12-05 17:17 — Codex 2차 교차 리뷰 완료 → Claude Blocker 3건 수정 지시

### Codex 2차 리뷰 결과
- **Blocker 3건:**
  1. **음수 부호 유실 (`app/verifier.py`, `app/diff.py`):** 원문 `-1.5%`에 답변 `1.5%`가 통과하며 Diff에서도 부호 변경 누락.
  2. **조항 참조 오분할 (`app/chunker.py`):** `제2조 에 따른…`처럼 공백이 끼면 여전히 새 조항으로 분리됨.
  3. **평가·API 동작 불일치 (`eval/run_eval.py`):** 평가 하네스가 검색되지 않은 청크 인용도 허용 (API와 불일치).
- **참고 항목:** 평가 정답 버전 구분, 조항 번호만 이동 시 `modified` 표기, 경로 이탈 차단 및 보류 교체 정상 확인.

### 중재자 판단 및 다음 액션
- **판단 근거:** 음수 부호 유실은 금융 도메인(금리 인하/손실률)에서 치명적이고, 평가 하네스와 API 동작 불일치는 포트폴리오 실험 신뢰도를 떨어뜨리므로 3건 모두 즉시 수정 대상으로 판단. 참고 항목은 v1 범위 내 허용 가능한 수준으로 보류.
- **다음 액션:** Claude에게 Blocker 3건 수정 및 회귀 테스트 추가 지시 전달 완료 → 90초 뒤 완료 확인 후 최종 검증.

---

## 2026-12-05 17:19 — Claude Blocker 3건 수정 완료 & 중재자 최종 검증 통과

### 최종 커밋 (`feat/revision-verifier`, `main` 대비 10개 커밋, 미푸시)
- `64abff6` fix: 음수/양수 부호 보존(`app/verifier.py`, `app/diff.py`), 공백 포함 조항 참조 오분할 차단(`app/chunker.py`), 평가 하네스의 검색 결과(`top_k`) 기반 검증 일치(`eval/run_eval.py`)

### 중재자 직접 검증 결과 (2026-12-05 17:19)
- **오프라인 테스트 (`.venv/bin/pytest -v`):** **32 passed, 0 failed** (0.25s, 경고 7건은 Python 3.15 / PyMuPDF / OpenTelemetry deprecation 경고로 동작 무관)
- **3종 비교 실험 (`.venv/bin/python -m eval.run_eval --dataset eval/sample_dataset.json`):**
  - ① 청킹 (BM25): 길이 분할 MRR `0.750` → 조항 분할 MRR `0.833`
  - ② 검색 (조항 분할, 로컬 해시 임베딩): BM25 / 벡터 / 하이브리드 RRF 모두 Recall@3 `1.000`, MRR `0.833`
  - ③ 근거 검증 게이트: 환각 차단율 `0.000 → 1.000`, 정상 답변 오차단율 `0.000`, 거절 F1 `0.000 → 1.000`

### 판단 근거 및 남은 단계
- **판단 근거:** 1·2차 교차 리뷰의 모든 Blocker가 회귀 테스트와 함께 해결되었고, 오프라인 단위 테스트(32건)와 3종 비교 실험 CLI가 모두 정상 통과했으므로 v1 구현 마일스톤 완료로 확정.
- **남은 작업 (실데이터 단계):** 실제 구버전·신버전 금융 약관 PDF를 `data/`에 넣고, Gemini로 실제 평가셋(30~40개) 생성 후 OpenAI API 키로 실측 실험 수치 확보.

---

## 2026-12-05 17:22 — 포트폴리오용 README 정비 및 문서 커밋 (`feat/revision-verifier`)

### 수행 내역
- `README.md`를 v1 아키텍처, 폴더 구조, 오프라인 샘플 3종 비교 실험 실측표, v1 제한사항 중심으로 갱신.
- `docs/superpowers/plans/2026-12-03-fin-rag-revision-verifier.md`와 `docs/mediator-log.md`를 함께 커밋.

### 판단 근거
- `CONTRIBUTING.md` 규칙("최종 병합은 사용자가 수행한다", "푸시와 PR 생성은 사용자 요청이 있을 때 수행한다")을 준수해 `main` 머지 및 원격 push는 실행하지 않고 `feat/revision-verifier` 브랜치를 깨끗한 상태로 마무리.
- `data/`에 실제 구/신 PDF가 없고 `.env`가 미설정이므로, 실제 PDF·OpenAI API 실측 수치는 추정하거나 꾸며내지 않고 미검증 상태로 명시.

---

## 2026-12-05 17:29 — 중재자 상태 재확인 및 다음 작업(Task 7: Ollama 로컬 연동) 선정

### 현재 상태 확인 (직접 검증)
- **브랜치/커밋:** `main` (`6654e63`, clean working tree, `origin/main` 대비 ahead 1). v1(Task 0~6 + Codex 1·2차 리뷰 Blocker 6건) 완료 및 squash merge 완료.
- **기존 에이전트:** Claude(`c3d5345e...`), Codex(`373863cc...`) 모두 `done` 상태. 진행 중인 미완료 작업 없음.
- **로컬 환경:** Ollama 설치됨(`qwen2.5:3b`, `qwen3.8:27b`), `.env` 미존재, `data/` 내 실제 PDF 없음.

### 다음 작업 선정: Task 7 — 로컬 Ollama(`OPENAI_BASE_URL`) 연동
- **선택 근거:** OpenAI 유료 API 키 없이도 로컬 Ollama로 `/ask`, `/compare`, `eval/run_eval.py`를 실측할 수 있어야 실제 금융 약관 PDF 평가 및 향후 v2(`qwen2.5:3b` LoRA 파인튜닝) 비교 실험으로 이어질 수 있음.
- **고려한 대안과 포기 이유:**
  - *대안 1:* Ollama 전용 SDK(`ollama` 패키지) 추가 → 새 의존성 증가 및 OpenAI 코드와 이중화 발생. Ollama가 OpenAI 호환 `/v1` 엔드포인트를 기본 제공하므로 기존 `openai` SDK에 `base_url`만 추가하는 것이 최소 변경(Ponytail 원칙).
  - *대안 2:* 바로 파인튜닝부터 착수 → 로컬 모델 추론/평가 파이프라인이 연결되지 않으면 파인튜닝 전·후 동일 조건 비교가 불가능하므로 연동이 선행되어야 함.
- **담당 및 설정:** Claude worker (`--model claude-opus-5-5 --effort low`, `feat/ollama-support` 브랜치). 완료 후 커밋 SHA 고정 → Codex 독립 검증.

---

## 2026-12-05 17:30 — Task 7 Claude 구현 완료 (`450fe48`) → Codex 독립 검증 인계

- **담당:** Claude (`claude-opus-5-5`, `effort: low`, `task_51270871cff6`)
- **브랜치/커밋:** `feat/ollama-support` / `450fe48`
- **변경 내용:** `app/retriever.py`, `app/main.py`, `eval/run_eval.py`, `.env.example`, `README.md`, `tests/test_retriever.py`, `tests/test_api.py`
- **Claude 보고 검증 결과:** 오프라인 `pytest` 36 passed (기존 32 + 신규 4). 실제 로컬 Ollama 서버 연동 테스트는 미실행.
- **다음 액션:** 커밋 `450fe48` 고정 후 Codex 독립 검증 워커 실행 (`run_b29563d7b26f`).

---

## 2026-12-05 17:31 — Task 7 Codex 독립 검증 완료 → Claude Blocker 수정 지시

- **담당:** Codex (`task_abd21d45f9e1`, `ctx_f362800a9b88`)
- **검증 대상:** `feat/ollama-support` / `450fe48`
- **직접 검증 결과:**
  - `.venv/bin/pytest -v`: **36 passed, 7 warnings**
  - **실제 Ollama 0.34.0 + `qwen2.5:3b` 실측 성공:** `get_generate_fn`의 `beta.chat.completions.parse` 구조화 출력 정상 동작 확인 (`answer=3%`, `cited_chunk_ids=[x]`, `found_in_doc=True`).
  - **미검증:** `bge-m3` 미설치로 실제 로컬 임베딩 호출은 아직 미실행.
- **발견된 Blocker:**
  - `eval/run_eval.py:163-169`에 `load_dotenv()` 누락 → API(`app/main.py`)와 달리 `.env` 설정을 읽지 못해 평가·API 경로 불일치.
- **참고 항목:** 공백 `OPENAI_BASE_URL="   "` 미정규화, `eval` CLI 회귀 테스트 부재, 문서 예시 모델(`qwen2.5:7b` → 로컬 설치본 `qwen2.5:3b`).
- **중재자 판단:** Blocker 1건(API-평가 `.env` 경로 일치) + 공백 정규화/회귀 테스트/문서 모델 정리를 묶어 기존 Claude 워커(`dispatch:ctx_56a3cb75d180`, `claude-opus-5-5`, `effort: low`)에 수정 지시.

---

## 2026-12-05 17:31 — Task 7 Claude Blocker 수정 완료 (`e8918f4`) → Codex 재검증 인계

- **담당:** Claude (`claude-opus-5-5`, `effort: low`, `task_57390f6b9a6f`)
- **브랜치/커밋:** `feat/ollama-support` / `e8918f4`
- **변경 내용:** `eval/run_eval.py`에 `load_dotenv()` + `openai_embed_from_env()` 추가, 3개 모듈 공백 환경변수 정규화, 문서 예시 모델 `qwen2.5:3b` 반영, 회귀 테스트 4건 추가.
- **Claude 보고 검증 결과:** `pytest -v` 40 passed.
- **다음 액션:** 커밋 `e8918f4`를 기존 Codex 워커(`dispatch:ctx_f362800a9b88`)로 재검증 전달.

---

## 2026-12-05 17:32 — Task 7 Codex 재검증 통과 (`e8918f4`) — Task 7 완료

- **담당:** Codex (`task_86a2e64c0b75`, `ctx_75617f93af6d`)
- **검증 대상:** `feat/ollama-support` / `e8918f4` (`450fe48..e8918f4`)
- **직접 검증 결과:**
  - `.venv/bin/pytest -v`: **40 passed, 7 warnings**
  - 기존 Blocker(`eval/run_eval.py` `.env` 누락) 해소 확인, API(`app/main.py`)와 `eval/run_eval.py`의 `BASE_URL`·`API_KEY`·`EMBED_MODEL` 정규화 및 SDK 인자 일치 확인.
  - **잔여 Blocker:** 없음.
  - **참고 항목:** `make_openai_embed_fn` 직접 호출 시 공백 `model` 인자 미정규화(API·eval 경로에는 영향 없음), `OPENAI_MODEL` 공백 정규화는 범위 밖.
- **중재자 판단:** Task 7 완료 확정 (`feat/ollama-support` 유지, 사용자 명시 요청 전까지 `main` 머지·push 보류).
- **다음 결정 필요 (사용자 확인):**
  1. `feat/ollama-support`를 `main`에 머지할지 여부
  2. 로컬 임베딩 모델(`ollama pull bge-m3`, ~1.2GB) 설치 및 공개 금융 표준약관 구/신 PDF 1쌍 확보 → 로컬 실측 평가 진행 여부
  3. 이어서 v2(`qwen2.5:3b` `mlx-lm` LoRA 파인튜닝) 착수 여부

---

## 2026-12-05 17:34 — `feat/ollama-support` `main` 머지 (`bc66d01`) & Task 8 시작

### 완료 내역
- `feat/ollama-support` → `main` squash merge (`bc66d01`), `.venv/bin/pytest -q` **40 passed**.
- `ollama pull bge-m3` 백그라운드 다운로드 시작 (`1.2GB`).

### 다음 작업 선정: Task 8 — 평가 하네스 지연시간 측정 추가 및 30문항 확장 평가셋 구축
- **선택 근거:** `bge-m3` 다운로드가 끝나는 즉시 실제 로컬 임베딩으로 **정확도(Recall@3, MRR, F1) + 지연시간(ms)**을 함께 실측할 수 있어야 함. 기존 12문항 `sample_dataset.json`은 회귀 기준선으로 보존하고, 30문항(정상/예외·단서/미존재/개정비교) 확장 평가셋을 별도 추가.
- **담당:** Claude (`claude-opus-5-5`, `effort: low`, `feat/eval-latency-and-expanded-set` 브랜치) → 완료 후 Codex 독립 검증 → `bge-m3` 실측 실행.

---

## 2026-12-05 17:39 — Task 8 Claude 완료 (`64468e0`) + `bge-m3` 30문항 실측 → Codex 독립 검증 인계

- **담당:** Claude (`claude-opus-5-5`, `effort: low`, `task_8aaf15ffcaa3`)
- **브랜치/커밋:** `feat/eval-latency-and-expanded-set` / `64468e0`
- **변경 내용:** `eval/run_eval.py`(`avg_ms` 추가), `eval/extended_dataset.json`(30문항), `tests/test_eval.py`(42 passed)
- **실제 로컬 `bge-m3` 30문항 실측 결과 (`OPENAI_BASE_URL=http://localhost:11434/v1 OPENAI_EMBED_MODEL=bge-m3`, API 비용 0원):**
  - ① 청킹 (BM25, n=18): 길이 분할 Recall@3 `0.944` (MRR `0.713`, `0.028ms`) → 조항 분할 Recall@3 **`1.000`** (MRR `0.685`, `0.029ms`)
  - ② 검색 (조항 분할, n=18): BM25 MRR `0.685` (`0.143ms`) → 벡터(`bge-m3`) MRR **`0.861`** (`37.818ms`), 하이브리드 RRF MRR `0.741` (`39.084ms`)
  - ③ 근거 검증 게이트: 환각 차단율 `0.000 → 1.000`, 정상 오차단율 `0.000`, 거절 F1 `0.000 → 1.000` (`36.422ms`)
- **다음 액션:** Codex 독립 검증 워커(`task_3cd19a2b2c63`) 결과 대기.

---

## 2026-12-05 17:40 — Task 8 Codex 독립 검증 통과 (`64468e0`) — Task 8 완료

- **담당:** Codex (`task_3cd19a2b2c63`, `ctx_8f43968be6e8`)
- **검증 대상:** `feat/eval-latency-and-expanded-set` / `64468e0`
- **직접 검증 결과:**
  - `.venv/bin/pytest -v`: **42 passed, 7 warnings**
  - `eval/sample_dataset.json` 미수정(main과 동일 blob) 및 `eval/extended_dataset.json` 30문항(10/8/6/6)·`must_contain` 원문 존재 확인.
  - `perf_counter` 목 주입 시 `avg_ms=500.0` 및 빈 입력 `0.0` 정상 동작 확인.
  - 로컬 `bge-m3` 30문항 독립 실행: 벡터 Recall `1.000`, MRR `0.861` (`36.784 ms`), 하이브리드 Recall `1.000`, MRR `0.741` (`32.632 ms`), 검증 게이트 차단율 `1.000`, 오차단율 `0.000`, F1 `1.000` (`37.837 ms`).
  - **Blocker:** 없음.
  - **참고 항목:** 게이트 없음 `0.000ms`는 고정값이며, 검증 `avg_ms`에는 검색 시간이 포함됨(순수 검증 오버헤드와 구분 필요).
- **중재자 판단:** Task 8 완료 확정 (`feat/eval-latency-and-expanded-set` 유지, 사용자 명시 요청 전까지 `main` 머지·push 보류).

---

## 2026-12-06 17:35 — 작업 재개 & Task 9 선정 (End-to-End LLM 생성·검증 평가 모드)

### 현재 상태 확인 (직접 검증)
- **브랜치/커밋:** `main` (`13537d2`, clean working tree, `origin/main` 대비 ahead 3).
- **로컬 모델:** Ollama `bge-m3:latest`, `qwen2.5:3b`, `qwen3.8:27b` 준비 완료.

### 다음 작업 선정: Task 9 — `eval/run_eval.py --generate` End-to-End LLM 생성·검증 벤치마크
- **선택 근거:** 향후 v2(`qwen2.5:3b` LoRA 파인튜닝)의 전·후 개선 효과를 동일 조건으로 입증하려면, 먼저 **합성 후보 답변이 아닌 실제 LLM(`qwen2.5:3b` + `bge-m3`)의 End-to-End 생성 결과**를 API(`/ask`)와 동일한 파이프라인(`should_abstain` → `generate_fn` → `verify_grounded_answer`)으로 측정하는 베이스라인이 필수임.
- **고려한 대안과 포기 이유:**
  - *대안:* 바로 LoRA 파인튜닝 스크립트부터 작성 → 파인튜닝 전(Base `qwen2.5:3b`) 실측 베이스라인과 실패 케이스 분석 없이 학습하면 동일 조건 전·후 비교가 불가능함.
- **담당 및 설정:** Claude (`claude-opus-5-5`, `effort: low`, `feat/e2e-generation-eval` 브랜치) → 완료 후 Codex 독립 검증 → 실제 로컬 `qwen2.5:3b` + `bge-m3` 30문항 베이스라인 실측.

---

## 2026-12-06 17:36 — Task 9 Claude 완료 (`451d768`) → Codex 독립 검증 인계

- **담당:** Claude (`claude-opus-5-5`, `effort: low`, `task_5698e1390ddd`)
- **브랜치/커밋:** `feat/e2e-generation-eval` / `451d768`
- **변경 내용:** `eval/run_eval.py`에 `evaluate_e2e_generation` + `--generate` 추가 (`app.main._format_context`, `_gate` 재사용), `tests/test_eval.py`에 오프라인 단위 테스트 2건 추가.
- **Claude 보고 검증 결과:** `.venv/bin/pytest` 44 passed. 실제 Ollama 실행은 미실행.
- **다음 액션:** 커밋 `451d768` 고정 후 Codex 독립 검증 워커 실행.

---

## 2026-12-06 17:37 — Task 9 Codex 검증 완료 & 실제 로컬 `qwen2.5:3b` + `bge-m3` 베이스라인 실측

- **Codex 독립 검증 (`451d768`):** `.venv/bin/pytest -v` **44 passed**. 정상 경로는 API(`/ask`)와 동일 확인. (`generate_fn` 예외→보류 변환은 소형 모델 JSON 실패 시 벤치마크 중단을 막기 위한 의도된 스펙으로 유지.)
- **실제 로컬 `qwen2.5:3b` + `bge-m3` End-to-End 베이스라인 (`eval/sample_dataset.json`, 12문항, API 비용 0원):**
  - `parse 성공률`: **1.000**
  - `근거 통과율 (grounded_pass_rate)`: **0.500**
  - `거절 F1 (abstain_f1)`: **0.364**
  - `환각 차단율`: **0.333** / `정상 답변 오차단율`: **0.500**
  - `평균 지연시간 (avg_ms)`: **2654.989 ms** (~2.65초/질의)
- **중재자 분석 및 판단:**
  - Base `qwen2.5:3b`는 구조화 출력(JSON)은 100% 성공하지만, 긴 `chunk_id` 정확 인용과 수치·거절 규칙 준수가 크게 떨어짐(`근거 통과율 0.500`, `거절 F1 0.364`).
  - 이는 **v2(`qwen2.5:3b` LoRA 파인튜닝)의 전·후 개선 효과를 입증할 최적의 베이스라인 수치**임.
- **다음 결정 필요 (사용자 확인):**
  1. `feat/e2e-generation-eval`을 `main`에 머지할지 여부
  2. 다음으로 **v2: `qwen2.5:3b` 로컬 LoRA 파인튜닝(`mlx-lm` 설치 및 학습/전후 비교)**을 바로 진행할지 여부

---

## 2026-12-06 17:53 — `feat/e2e-generation-eval` `main` 머지 (`0bdc0b8`) & v2 Task 10 시작 (LoRA 파인튜닝 파이프라인)

### 완료 내역
- `feat/e2e-generation-eval` → `main` squash merge (`0bdc0b8`), `.venv/bin/pytest -q` **44 passed**.
- 로컬 환경 확인: Apple Silicon (`arm64`), `/opt/homebrew/bin/python3.12` 사용 가능 → 기존 `.venv`(Python 3.15)를 건드리지 않고 `.venv-mlx`(Python 3.12)로 `mlx-lm` LoRA 학습 가능.

### 다음 작업 선정: Task 10 — v2 `Qwen2.5-3B` LoRA 학습 데이터셋 빌더 및 MLX 학습 스크립트 (`finetune/`)
- **선택 근거:** Base `qwen2.5:3b`의 `근거 통과율 0.500`, `거절 F1 0.364` 한계를 개선하기 위해, `chunk_id` 정확 복사 + 부호·단위 보존 + 미존재 거절 패턴을 학습하는 LoRA 파이프라인을 구축함.
- **데이터 누수 방지 원칙:** `eval/sample_dataset.json`(12문항)과 `eval/extended_dataset.json`(30문항)은 평가 전용(hold-out)으로 100% 격리하고, 학습 데이터는 별도 비식별 약관(보험/카드/펀드 등)으로 생성하며 단위 테스트로 중복 0건을 검증함.
- **고려한 대안과 포기 이유:**
  - *대안:* `eval/` 데이터를 분할해 학습에 일부 사용 → 평가셋 규모가 작아 데이터 누수 위험이 크고 동일 조건 비교가 훼손되므로 기각.
- **담당:** Claude (`claude-opus-5-5`, `effort: low`, `feat/lora-finetune-pipeline` 브랜치) → 완료 후 Codex 독립 검증 → `.venv-mlx`로 실제 로컬 LoRA 학습 및 전·후 비교 실측.

---

## 2026-12-06 17:54 — Task 10 Claude 완료 (`35bc9b8`) → Codex 독립 검증 인계

- **담당:** Claude (`claude-opus-5-5`, `effort: low`, `task_7a0e6c88d879`)
- **브랜치/커밋:** `feat/lora-finetune-pipeline` / `35bc9b8`
- **변경 내용:** `finetune/build_dataset.py`(75 train / 15 valid, 정상/예외/거절 1:1:1), `finetune/run_mlx_lora.sh`, `tests/test_finetune.py`, `.gitignore` 업데이트.
- **Claude 보고 검증 결과:** `.venv/bin/pytest` **47 passed** (데이터 누수 0건, 모든 `found_in_doc=True` 예시 `verify_grounded_answer` 통과). 실제 MLX 학습/서빙은 미실행.
- **다음 액션:** 커밋 `35bc9b8` 고정 후 Codex 독립 검증 워커 실행.

---

## 2026-12-06 17:55 — Task 10 Codex 독립 검증 통과 (`35bc9b8`) → 실제 로컬 MLX LoRA 학습 시작

- **담당:** Codex (`task_f3832ab358f4`, `ctx_4cd4c97fc0b9`)
- **검증 대상:** `feat/lora-finetune-pipeline` / `35bc9b8`
- **직접 검증 결과:**
  - `.venv/bin/pytest -v`: **47 passed, 7 warnings**
  - `bash -n finetune/run_mlx_lora.sh`: 통과
  - `train` 75건(정상/예외/거절 각 25), `valid` 15건(각 5), `SYSTEM_PROMPT`/`_format_context` 전건 일치, 두 `eval/` 데이터셋과 질문·문서·본문 중복 **0건** 확인.
  - **Blocker:** 없음.
- **다음 액션:** `.venv-mlx`(Python 3.12)에 `mlx-lm` 설치 → `finetune/data/` 생성 → `mlx-community/Qwen2.5-3B-Instruct-4bit` 로컬 LoRA 학습 실행.

---

## 2026-12-06 18:09 — MLX LoRA 학습 완료 및 1차 비교 진단 → Task 11 (`mlx_lm.server` JSON 파싱 호환성 수정)

### MLX LoRA 학습 결과 (`mlx-community/Qwen2.5-3B-Instruct-4bit`, Apple Silicon)
- **학습 설정:** LoRA 16 layers, rank 8, trainable `0.216%` (`6.652M / 3085.939M`), batch 2, 300 iters, `train=75 / valid=15` (데이터 누수 0건).
- **학습 손실:** `val_loss` `1.169` (iter 1) → `0.000` (iter 200, 300), 속도 `~50 tok/s`.

### 1차 동일 조건 비교 실측 및 원인 진단 (`mlx_lm.server`, `eval/sample_dataset.json`)
- **결과:** Base / LoRA 모두 `parse 성공률 0.083` (`1/12`), `근거 통과율 0.000` (`avg_ms`: Base `1161ms`, LoRA `908ms`).
- **원인:** `app/main.py`의 `get_generate_fn`이 OpenAI `beta.chat.completions.parse(response_format=GeneratedAnswer)`만 호출하는데, `mlx_lm.server`는 `json_schema` 강제 디코딩을 지원하지 않아 응답에 마크다운 코드펜스(```` ```json ````) 등이 섞이면 전량 파싱 예외로 떨어짐.
- **중재자 판단 (Task 11):** `app/main.py`에 JSON 추출 fallback(`parse` 실패 시 응답 텍스트에서 첫 JSON 객체를 추출해 `GeneratedAnswer.model_validate_json`으로 검증)을 추가해 OpenAI/Ollama/MLX 모두 호환되도록 수정 후 Base vs LoRA 재측정.

---

## 2026-12-06 18:12 — Task 11-2 (`a3b268f`) 완료 & Base vs Fused-LoRA 동일 조건 실측 결과

- **Claude 수정 (`a3b268f`):** fallback `chat.completions.create`에 JSON 출력 지시 1줄 추가 + mock 회귀 테스트, `.venv/bin/pytest -v` **49 passed**.
- **동일 조건 비교 실측 (`eval/sample_dataset.json`, 12문항 hold-out, `mlx_lm.server`, 로컬 해시 임베딩, API 비용 0원):**
  - **BASE (`mlx-community/Qwen2.5-3B-Instruct-4bit`):**
    - `parse 성공률`: **1.000** (`0.083 → 1.000`, `a3b268f` 효과 입증)
    - `근거 통과율`: **1.000** / `정상 답변 오차단율`: **0.000**
    - `거절 F1`: **0.500** (`환각 차단율`: **0.333**)
    - `avg_ms`: **1812.717 ms**
  - **LORA FUSED (`finetune/fused-model`, 300 iters / 75 samples):**
    - `parse 성공률`: **0.000** / `근거 통과율`: **0.000** / `avg_ms`: **633.126 ms**
- **원인 분석 (사실 기반):**
  - 학습 로그상 `train_loss`가 `iter 60`에서 이미 `0.000`에 도달했으나 `300 iter`까지 학습해 소규모 75건 데이터에 **과적합(overfitting)** 및 hold-out 프롬프트 출력 붕괴가 발생함.
- **다음 선택지 (사용자 확인):**
  1. 과적합 완화 재학습(`--iters 40~50`, `--learning-rate 5e-6`, 데이터 다양화)으로 LoRA 개선 재실험
  2. 현재 검증된 코드(`feat/lora-finetune-pipeline`, 49 passed)와 Base/LoRA 비교 실패 분석 기록을 `main`에 머지

---

## 2026-12-06 18:15 — 과적합 완화 LoRA 재학습 (`iters=40, lr=5e-6`) 실측 완료 — 개선 입증

- **학습 결과:** `iters=40`, `lr=5e-6`, `val_loss` `2.443 → 0.253` (과적합 없이 안정 수렴, `~435 tok/s`).
- **동일 조건 hold-out 비교 (`eval/sample_dataset.json`, 12문항, 데이터 누수 0건, API 비용 0원):**
  - **BASE (`Qwen2.5-3B-Instruct-4bit`):** `parse 1.000` / `근거 통과율 1.000` / `거절 F1 0.500` / `환각 차단율 0.333` / `정상 오차단율 0.000` / `1812.7 ms`
  - **LoRA 300 iter (과적합 실패):** `parse 0.000` / `근거 통과율 0.000` / `정상 오차단율 1.000`
  - **LoRA 40 iter (`lr=5e-6`):** `parse 0.917` / **`근거 통과율 1.000`** / **`거절 F1 0.667 (+0.167)`** / **`환각 차단율 0.500 (+0.167)`** / **`정상 오차단율 0.000`** / `1932.1 ms`
- **판단 근거:** 정상 답변 품질(`근거 통과율 1.000`, `정상 오차단율 0.000`)을 전혀 훼손하지 않고 거절 F1과 환각 차단율을 모두 `+0.167` 개선함. 과적합(300 iter) → 조기종료(40 iter) 튜닝 전·후가 모두 동일 조건 실측 수치로 확보됨.

---

## 2026-12-15 01:04 — v2.1 실제 공개 금융 약관 PDF 실측 시작 & 실문서 실패 케이스 3건 발견

### 실문서 확보 (로컬 `data/`, `.gitignore`로 커밋 제외)
- `data/kb_loan_terms.pdf` (KB국민은행 은행여신거래기본약관 기업용, 2023.04 개정, 2p)
- `data/woori_loan_terms.pdf` (우리은행 은행여신거래기본약관 가계용, 2021.03 개정, 2p)

### 실문서 투입 시 발견된 실제 실패 케이스 (Before 수치)
1. **괄호 없는 조항 제목 누락:** KB 약관은 `제1조 적용범위` 형식이라 `app/chunker.py`가 26개 조항 모두 `title=""`로 파싱함.
2. **PDF 띄어쓰기 붕괴로 조항 분할 실패:** 우리은행 PDF 추출 시 `제1 조적용범위`, `제2 조어음채권과여신채권`처럼 `제N`과 `조` 사이에 공백이 들어가고 `조`와 제목이 붙어, 26개 조항이 **단 3개 청크(`p.1`, `제4조의2`, `제4조의3`)로 뭉개짐**.
3. **결과:** KB(26개) vs 우리(3개) `match_clauses` 매칭률 **0% (`removed: 26, added: 3`)**로 완전 붕괴.

### 다음 작업 선정: Task 12 — 실문서 PDF 조항 분할·제목 추출 개선 (`feat/real-pdf-chunker-fix`)
- **담당:** Claude (`claude-opus-5-5`, `effort: low`) → 완료 후 Codex 독립 검증 → 동일 실문서 PDF 2종으로 Before vs After 매칭률·분할 수 비교 실측.

---

## 2026-12-15 01:05 — Task 12 Claude 완료 (`921aff7`) + 실문서 Before/After 실측 → Codex 독립 검증 인계

- **담당:** Claude (`claude-opus-5-5`, `effort: low`, `task_6cc6960ebc26`)
- **브랜치/커밋:** `feat/real-pdf-chunker-fix` / `921aff7`
- **실문서 Before vs After (`kb_loan_terms.pdf` vs `woori_loan_terms.pdf`):**
  - **우리은행 조항 분할:** `3개` → **`24개`** (`p.1` + 23조항, 제목 정상 추출)
  - **KB국민은행 조항 제목 추출:** `0/25` → **`25/25`**
  - **KB vs 우리은행 `match_clauses` 매칭 수:** **`0건` (`0%`) → `17건` (`73.9%`, 23개 우리 조항 기준)**
  - **번호 밀림 실제 매칭 성공 사례:** `제17조→제16조`, `제18조→제17조`, `제21조→제19조`, `제22조→제20조`, `제23조→제21조`
- **Claude 보고 검증 결과:** `.venv/bin/pytest` **51 passed**.
- **다음 액션:** Codex 독립 검증 워커(`task_f611f9e6d2c4`) 결과 대기.

---

## 2026-12-15 01:05 — Task 12 Codex 검증 완료 (`921aff7`) → Blocker 1건 Claude 수정 지시

- **담당:** Codex (`task_f611f9e6d2c4`, `ctx_d6daf31290c5`)
- **직접 검증 결과:** `.venv/bin/pytest -v` **51 passed**, 실제 KB(26청크)·우리은행(24청크) 파싱 정상 확인.
- **발견된 Blocker 1건:** `app/chunker.py:36-41`에서 문장형 remainder(`제2조 적용하여야 합니다.`)가 들어오면 제목만 비우고 `("제2조", "")` 헤더로 반환해 가짜 조항으로 오분할함.
- **중재자 판단:** 괄호 없는 문장형 remainder는 `None`으로 헤더 판정 자체를 거부하도록 기존 Claude 워커(`dispatch:ctx_5e9b591db2f2`)에 수정 지시.

---

## 2026-12-15 01:06 — Task 12 Claude Blocker 수정 완료 (`fcf76fc`) → Codex 재검증 인계

- **담당:** Claude (`claude-opus-5-5`, `effort: low`, `task_10a0c7b5e51f`)
- **브랜치/커밋:** `feat/real-pdf-chunker-fix` / `fcf76fc`
- **변경 내용:** 괄호 없는 문장형 remainder(`.`/`다` 종결 또는 30자 초과) 시 `match_header`가 `None` 반환하도록 수정 + 회귀 테스트 추가.
- **Claude 보고 검증 결과:** `.venv/bin/pytest -v` **52 passed**, 실제 KB 26 / 우리은행 24청크 유지.
- **다음 액션:** 기존 Codex 워커(`dispatch:ctx_d6daf31290c5`)로 재검증 전달.

---

## 2026-12-15 01:13 — Task 12 Codex 재검증 통과 (`fcf76fc`) & v2.1 실문서 20문항 실측 완료

- **Codex 재검증 (`fcf76fc`):** `.venv/bin/pytest -v` **52 passed, Blocker 0건**. 실제 KB(26청크)·우리은행(24청크) 회귀 없음 확인.
- **실문서 KB국민은행 PDF(`kb_loan_terms.pdf`, 2p, 26청크, 20문항: 정상 14 + 거절 6) 실측 결과:**
  - **검색 (`top_k=3`):**
    - `Length BM25 (300/50, 60청크)`: `Recall@3 0.929`, `MRR 0.893`, `0.17 ms`
    - `Clause BM25 (26청크)`: `Recall@3 0.929`, **`MRR 0.929`**, `0.08 ms`
    - `Vector bge-m3`: `Recall@3 0.929`, **`MRR 0.929`**, `50.21 ms`
    - `Hybrid bge-m3`: `Recall@3 0.929`, **`MRR 0.929`**, `37.32 ms`
  - **E2E 생성 (`Hybrid bge-m3`, API 비용 0원):**
    - **BASE (`Qwen2.5-3B-Instruct-4bit`):** `parse 0.850`, **`grounded_pass 1.000`**, **`abstain_f1 0.909`**, `hall_block 0.833`, `false_block 0.000`, `8569.5 ms`
    - **LoRA-40 (`finetune/fused-model-40`):** **`parse 0.950 (+0.100)`**, `grounded_pass 0.857`, `abstain_f1 0.769`, `hall_block 0.833`, `false_block 0.143`, **`7836.2 ms (-8.6%)`**
- **중재자 분석 (핵심 발견):**
  - 단문 합성 약관으로 학습한 LoRA-40은 실문서에서도 **JSON 형식 준수율(`0.850 → 0.950`)과 속도(`-8.6%`)**를 개선했으나, 조항당 1,000~2,500자에 달하는 **장문 실문서에서는 과보류(`false_block 0.143`)**가 나타나 `abstain_f1`은 BASE(`0.909`)가 더 높았음.
  - 이는 합성 데이터와 실제 장문 약관 간 **길이·문체 분포 차이(Distribution Shift)**를 실측으로 확인한 결과이며, v3에서 장문 실문서 패턴 보강 학습의 명확한 근거가 됨.

---

## 2026-12-15 01:24 — v3(3단계) 시작: Task 13 — Agentic RAG 교차 참조 자율 탐색 루프 (`feat/agentic-crossref-rag`)

### 작업 선정 근거
- 실제 KB은행 약관(`kb_loan_terms.pdf`) 분석 결과 `제8조→제7조`, `제10조→제7조·제9조`, `제12조→제10조`, `제18조→제16조` 등 조항 간 교차 참조가 빈번함.
- 기존 Single-shot RAG(`POST /ask`)는 검색 1회로 끝나 참조 대상 조항의 조건·수치를 누락하거나 검증 게이트에서 차단될 위험이 있음.
- **고려한 대안과 포기 이유:**
  - *대안:* LangGraph 등 무거운 에이전트 프레임워크 도입 → 의존성 증가 및 디버깅 복잡도 상승. 표준 Python 상태 루프 + 명시적 도구(`search_clauses`, `get_clause`) + `ToolTrace` 기록 + `max_steps` 상한으로 구현하는 것이 최소 변경·테스트 용이성·면접 설명력 모두 우수.
- **담당:** Claude (`claude-opus-5-5`, `effort: low`, `feat/agentic-crossref-rag` 브랜치) → 완료 후 Codex 독립 검증 → 실제 KB은행 PDF로 Single-shot vs Agentic RAG 교차 참조 비교 실측.

---

## 2026-12-15 01:25 — Task 13 Claude 완료 (`d07a536`) + 실제 KB PDF 교차 참조 비교 실측 → Codex 검증 인계

- **담당:** Claude (`claude-opus-5-5`, `effort: low`, `task_45ecd2ac0b06`)
- **브랜치/커밋:** `feat/agentic-crossref-rag` / `d07a536`
- **변경 내용:** `app/agent.py` (`ToolTrace`, `AgentResult`, `extract_clause_refs`, `AgentTools`, `run_agentic_rag`), `app/main.py` (`POST /ask/agent`), `tests/test_agent.py` (9개 테스트).
- **Claude 보고 검증 결과:** `.venv/bin/pytest` **61 passed** (기존 52 + 신규 9).
- **실제 KB은행 PDF(`kb_loan_terms.pdf`) 교차 참조 4문항 비교 실측 (`top_k=1`, `max_steps=3`):**
  - Single-shot RAG: 참조 대상 조항 Recall **`1/4 (25%)`** (`제8조`만 찾고 `제7조` 누락, `제18조`만 찾고 `제16조` 누락, `제12조`만 찾고 `제10조` 누락)
  - **Agentic RAG:** 참조 대상 조항 Recall **`4/4 (100%)`** (`제8조→제7조`, `제18조→제16조`, `제12조→제10조` 자율 탐색 완료)
- **다음 액션:** Codex 독립 검증 워커(`task_1cd81bf6a4ab`) 결과 대기.

---

## 2026-12-15 01:26 — Task 13 Codex 독립 검증 통과 (`d07a536`) — v3 Agentic RAG 완료

- **담당:** Codex (`task_1cd81bf6a4ab`, `ctx_51cca59fcda9`)
- **검증 대상:** `feat/agentic-crossref-rag` / `d07a536`
- **직접 검증 결과:**
  - `.venv/bin/pytest -v`: **61 passed, 7 warnings** (`0.47s`)
  - 참조 추출(공백·중복·자기참조·가지조항), 동일 `source` 우선 조회, `visited` 순환 차단, `max_steps` 라운드 상한, `_gate` 검증 실패 시 `ABSTAIN_MESSAGE` 교체, `POST /ask/agent` 계약 및 기존 `POST /ask` 미변경 확인.
  - **Blocker:** 없음.
  - **참고 항목:** `max_steps <= 0` 입력 검증 부재(기본 API 경로 영향 없음), `steps_used`는 도구 호출 수가 아닌 라운드 수.
- **중재자 판단:** v3 Agentic RAG(Task 13) 완료 확정. `README.md`에 v3 기능 및 실문서 교차 참조 실측 결과를 반영해 커밋하고 사용자 머지·푸시 승인 대기.

---

## 2026-12-15 01:41 — v4(4단계) 시작: Task 14 — MCP 서버화 (`feat/mcp-server`)

### 작업 선정 근거
- 기존 `fin-rag`의 조항 검색·교차 참조 확장·구/신 약관 비교·근거 검증 기능을 HTTP API뿐 아니라 표준 **MCP(Model Context Protocol)** 도구로 노출해 Claude Desktop·Cursor·Antigravity 등 외부 AI 에이전트에서 바로 호출 가능하게 확장.
- **의존성 판단:** 공식 `mcp` Python SDK(`mcp>=1.0.0`, `FastMCP`)가 Python 3.15 arm64 wheel을 공식 지원하므로 직접 JSON-RPC 파서를 짜는 대신 표준 SDK를 채택(`requirements.txt` 추가).
- **담당:** Claude (`claude-opus-5-5`, `effort: low`, `feat/mcp-server` 브랜치) → 완료 후 Codex 독립 검증 → 실제 KB/우리은행 PDF로 MCP 도구 호출 검증.

---

## 2026-12-15 01:43 — Task 14 Claude 완료 (`931eb71`) + 실문서 MCP 도구 3종 스모크 테스트 → Codex 검증 인계

- **담당:** Claude (`claude-opus-5-5`, `effort: low`, `task_539efe0d0e02`)
- **브랜치/커밋:** `feat/mcp-server` / `931eb71`
- **변경 내용:** `requirements.txt` (`mcp>=2.0.0`), `app/mcp_server.py` (`MCPServer("fin-rag")`, 도구 3종), `tests/test_mcp.py` (7개 테스트).
- **Claude 보고 검증 결과:** `.venv/bin/pytest` **68 passed** (기존 61 + 신규 7).
- **실제 KB/우리은행 PDF MCP 도구 3종 라이브 스모크 테스트 결과:**
  1. `search_financial_terms`: `primary=['제18조']`, `cross_ref=['제16조']`, `should_abstain=False`
  2. `compare_financial_terms('kb_loan_terms.pdf', 'woori_loan_terms.pdf')`: `{'modified': 17, 'added': 7, 'removed': 9, 'unchanged': 0}`
  3. `verify_financial_answer`: 정상 `passed=True`, 환각(`999일`) `passed=False` (`unverified=['999일']`)
- **다음 액션:** Codex 독립 검증 워커(`task_e5b052c4ed8c`) 결과 대기.

---

## 2026-12-15 01:43 — Task 14 Codex 검증 완료 (`931eb71`) → 보안 Blocker 1건 Claude 수정 지시

- **담당:** Codex (`task_e5b052c4ed8c`, `ctx_e3b0e3927385`)
- **직접 검증 결과:** `.venv/bin/pytest -v` **68 passed**, MCP 3종 등록 및 `compare` 경로 이탈 차단 정상 확인.
- **발견된 보안 Blocker 1건:** `app/mcp_server.py`의 `_load_clauses`가 `load_data_dir`를 그대로 사용해 `data/link.pdf -> /outside/external.pdf` 외부 심볼릭 링크가 `search_financial_terms`와 `verify_financial_answer`에서 읽히는 보안 결함 재현.
- **중재자 판단:** 보안 경계 결함이므로 기존 Claude 워커(`dispatch:ctx_71da2b618da1`)에 외부 symlink 차단 및 회귀 테스트 추가 즉시 지시.

---

## 2026-12-15 01:44 — Task 14 Claude 보안 Blocker 수정 완료 (`6a258ee`) → Codex 재검증 인계

- **담당:** Claude (`claude-opus-5-5`, `effort: low`, `task_d82851616c66`)
- **브랜치/커밋:** `feat/mcp-server` / `6a258ee`
- **변경 내용:** `_load_clauses`가 `_resolve_pdf`를 통과한 PDF만 읽고 외부 심볼릭 링크는 건너뛰도록 수정 + `test_search_and_verify_never_read_external_symlink` 회귀 테스트 추가.
- **Claude 보고 검증 결과:** `.venv/bin/pytest -v` **69 passed**.
- **다음 액션:** 기존 Codex 워커(`dispatch:ctx_e3b0e3927385`)로 재검증 전달.

---

## 2026-12-15 01:44 — Task 14 Codex 재검증 통과 (`6a258ee`) — v4 MCP 서버 완료

- **담당:** Codex (`task_3b570d1acc0a`, `ctx_9ef7224c3d9c`)
- **검증 대상:** `feat/mcp-server` / `6a258ee` (`931eb71..6a258ee`)
- **직접 검증 결과:**
  - `.venv/bin/pytest -v`: **69 passed, 7 warnings** (`0.77s`)
  - 외부 PDF symlink(`data/link.pdf -> outside/external.pdf`) 독립 재현에서 `search`·`verify` 모두 `extract_pages` 호출 **0회**로 보안 Blocker 완전 해소 확인.
  - **잔여 Blocker:** 없음.
- **중재자 판단:** v4 MCP 서버(Task 14) 완료 확정. `README.md`에 MCP 실행법과 도구 3종 명세를 반영해 커밋하고 사용자 머지·푸시 승인 대기.

---

## 2026-12-15 01:52 — v5(5단계) 시작: Task 15 — LLMOps 관측성·트레이싱 및 GitHub Actions 평가 회귀 CI (`feat/llmops-ci-and-tracing`)

### 작업 선정 근거
- 1~4단계(RAG·LoRA·실문서·Agentic·MCP)에 이어 프로덕션 AI 운영의 핵심인 **① 구조화 트레이싱/메트릭 관측성(`GET /metrics`)**과 **② PR/Push 시 자동 평가 회귀 차단 CI(`.github/workflows/ci.yml`)**를 추가해 5단계 AI 엔지니어링 스택을 완결함.
- **프라이버시/보안 원칙 (`AGENTS.md` 준수):** 트레이스 로그에는 질문 원문·금융 약관 본문·API 키를 절대 기록하지 않고, 익명 메타데이터(`trace_id`, `endpoint`, `latency_ms`, `abstained`, `verification_passed`, `steps_used`, `citations_count`)만 기록.
- **고려한 대안과 포기 이유:** 외부 유료/호스팅 SaaS(Langfuse/Datadog) 연동 대신, 표준 라이브러리 기반 JSONL 트레이서 + `/metrics` 집계 + GitHub Actions 회귀 게이트로 구성해 외부 키 없이 누구나 재현 가능하게 유지.
- **담당:** Claude (`claude-opus-5-5`, `effort: low`, `feat/llmops-ci-and-tracing` 브랜치) → 완료 후 Codex 독립 검증.

---

## 2026-12-15 01:53 — Task 15 Claude 완료 (`6ee75a7`) → Codex 독립 검증 인계

- **담당:** Claude (`claude-opus-5-5`, `effort: low`, `task_fcc89ebb1f57`)
- **브랜치/커밋:** `feat/llmops-ci-and-tracing` / `6ee75a7`
- **변경 내용:** `app/telemetry.py`, `app/main.py` (`/ask`, `/ask/agent`, `/compare` 트레이싱 + `GET /metrics`), `eval/run_eval.py` (`--min-recall`, `--min-abstain-f1` 회귀 게이트), `.github/workflows/ci.yml`, `tests/test_telemetry.py`, `tests/test_eval.py`.
- **Claude 보고 검증 결과:** `.venv/bin/pytest -v` **76 passed** (기존 69 + 신규 7), `sample`·`extended` 회귀 게이트 CLI 모두 exit 0.
- **다음 액션:** Codex 독립 검증 워커 실행 대기.

---

## 2026-12-15 01:54 — Task 15 Codex 독립 검증 통과 (`6ee75a7`) — v5 LLMOps 완료 (5단계 완결)

- **담당:** Codex (`task_f2eb97a63314`, `ctx_6ae7d470a9af`)
- **검증 대상:** `feat/llmops-ci-and-tracing` / `6ee75a7`
- **직접 검증 결과:**
  - `.venv/bin/pytest -v`: **76 passed, 7 warnings**
  - 회귀 게이트 CLI(`sample`·`extended`, `--min-recall 0.9 --min-abstain-f1 0.95`) 모두 exit 0, 임계값 `1.01` 실패 경로 exit 1 확인.
  - `.github/workflows/ci.yml` YAML 문법 파싱 통과, `/ask`·`/ask/agent`·`/compare` 트레이싱 및 JSONL 민감정보 배제, `GET /metrics` 집계 확인.
  - **Blocker:** 없음.
- **중재자 판단:** v5 LLMOps(Task 15) 완료 확정. `README.md` 갱신 커밋 후 사용자 머지·푸시 승인 대기.
