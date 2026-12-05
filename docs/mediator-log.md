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
