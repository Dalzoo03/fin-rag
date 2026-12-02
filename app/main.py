import os
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from openai import OpenAI
from pydantic import BaseModel, Field

from app.parser import load_data_dir

load_dotenv()

app = FastAPI(title="Fin-RAG Starter")


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, description="약관/공시 관련 질문")


class AskResponse(BaseModel):
    answer: str = Field(..., description="질문에 대한 답변")
    citations: list[str] = Field(default_factory=list, description="근거 출처 (예: 약관.pdf p.3)")
    found_in_doc: bool = Field(..., description="문서에서 근거를 찾았는지 여부")


SYSTEM_PROMPT = (
    "너는 금융 약관·공시 문서를 분석하는 AI 어시스턴트다. "
    "반드시 제공된 문서 내용만 근거로 답하고, 근거 출처(파일명과 페이지)를 citations에 적어라. "
    "문서에 없는 내용은 추측하지 말고 found_in_doc을 false로, answer에는 '문서에서 확인할 수 없습니다.'라고 답하라."
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY가 설정되지 않았습니다.")

    pages = load_data_dir("data")
    if not pages:
        raise HTTPException(status_code=400, detail="data/ 폴더에 PDF 파일을 먼저 넣어주세요.")

    # shortcut: 1주차는 검색(RAG) 전 단계라 앞 5페이지만 컨텍스트로 넣음, 2주차에 Vector DB 검색으로 교체
    context = "\n\n".join(
        f"[{p['source']} p.{p['page']}]\n{p['text']}" for p in pages[:5]
    )

    client = OpenAI(api_key=api_key)
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    completion = client.beta.chat.completions.parse(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"문서:\n{context}\n\n질문: {req.question}"},
        ],
        response_format=AskResponse,
        temperature=0,
    )
    return completion.choices[0].message.parsed
