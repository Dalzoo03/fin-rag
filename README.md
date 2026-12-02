# fin-rag (금융 약관·공시 RAG 스타터)

금융 상품설명서·약관 PDF를 파싱하고, 근거 조항(출처)과 함께 답변하는 1주차 스타터 템플릿입니다.

## 폴더 구조

```text
fin-rag/
├── data/               # 여기에 금융 약관/공시 PDF 파일을 넣으세요
├── app/
│   ├── parser.py       # PDF 페이지별 텍스트 추출
│   └── main.py         # FastAPI 서버 (/health, /ask)
├── tests/
│   └── test_parser.py  # 파서 간단 테스트
├── .env.example        # API 키 설정 예시
└── requirements.txt
```

## 시작하기

협업 및 AI 에이전트 작업 전에는 [에이전트 규칙](AGENTS.md)과 [브랜치 규칙](CONTRIBUTING.md)을 확인하세요.

```bash
cd ~/Desktop/fin-rag
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env
# .env 파일에 OPENAI_API_KEY 입력
```

## 실행

1. `data/` 폴더에 금융 약관 PDF 파일을 1개 이상 넣습니다.
2. 파싱 테스트:
   ```bash
   python -m app.parser data/파일명.pdf
   ```
3. API 서버 실행:
   ```bash
   uvicorn app.main:app --reload
   ```
4. 브라우저에서 `http://127.0.0.1:8000/docs` 접속 후 `/ask` 테스트
