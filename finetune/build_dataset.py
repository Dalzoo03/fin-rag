"""v2 LoRA SFT 데이터셋 빌더(MLX chat JSONL).

평가셋(eval/*.json)과 겹치지 않는 비식별 가상 약관(보험/카드/펀드/퇴직연금/적금)을 조항 단위로 분할해
app.main의 SYSTEM_PROMPT·_format_context 형식 그대로 학습 예시를 만든다.
예시 유형: 정상 인용 / 예외·단서 포함 / 문서 미존재 거절을 1:1:1로 균형 있게 생성한다.

사용: python -m finetune.build_dataset --out-dir finetune/data
"""
import argparse
import json
from pathlib import Path

from app.chunker import Clause, split_into_clauses
from app.main import SYSTEM_PROMPT, GeneratedAnswer, _format_context

# 변형별 기관명(비식별 가상)과 수치. 마지막 변형은 valid 전용.
INSTITUTIONS = ["가람", "누리", "다온", "라온", "마루", "바다"]
VALID_VARIANT = len(INSTITUTIONS) - 1


def _family_docs(i: int, inst: str) -> list[dict]:
    """상품군별 약관 정의: pages, 정상/예외/거절 질문·답변 템플릿."""
    n = i + 1
    return [
        {
            "source": f"{inst}_insurance_terms.pdf",
            "pages": [
                f"{inst}손해보험 실손의료비 특약 (비식별 샘플)\n제1조(목적)\n이 특약은 {inst}손해보험 실손의료비 보상에 관한 사항을 정한다.\n"
                f"제2조(자기부담금)\n통원 1회당 자기부담금은 {n}0,000원으로 한다.",
                f"제3조(보상한도)\n입원 의료비 보상한도는 연간 {n + 4},000만원으로 한다.\n"
                f"다만, 가입 후 {n * 30}일 이내 발생한 질병은 보상하지 않습니다.\n"
                f"제4조(보험료 납입)\n보험료 납입 유예기간은 {n + 30}일로 한다.",
            ],
            "normal": (f"{inst}손해보험 특약에서 통원 1회당 자기부담금은 얼마인가?", "제2조",
                       f"통원 1회당 자기부담금은 {n}0,000원입니다."),
            "exception": (f"{inst}손해보험 특약의 입원 의료비 보상한도와 보상 제외 조건을 알려줘.", "제3조",
                          f"입원 의료비 보상한도는 연간 {n + 4},000만원입니다. 다만 가입 후 {n * 30}일 이내 발생한 질병은 보상하지 않습니다."),
            "refusal": f"{inst}손해보험 특약의 해외 치료비 보상 비율은 몇 퍼센트인가?",
        },
        {
            "source": f"{inst}_card_terms.pdf",
            "pages": [
                f"{inst}카드 회원 약관 (비식별 샘플)\n제1조(목적)\n이 약관은 {inst}카드 이용에 관한 사항을 정한다.\n"
                f"제2조(연회비)\n기본 연회비는 {n + 1}5,000원으로 한다.",
                f"제3조(포인트 적립)\n국내 가맹점 이용금액의 {n}.{i}%를 포인트로 적립한다.\n"
                f"단, 월 이용실적이 {n * 10}만원 미만이면 적립하지 않습니다.\n"
                f"제4조(연체이자율)\n연체이자율은 약정이자율에 연 {n}%p를 더한다.",
            ],
            "normal": (f"{inst}카드의 기본 연회비는 얼마야?", "제2조",
                       f"기본 연회비는 {n + 1}5,000원입니다."),
            "exception": (f"{inst}카드 포인트 적립률과 적립이 안 되는 경우는?", "제3조",
                          f"국내 가맹점 이용금액의 {n}.{i}%를 포인트로 적립합니다. 단, 월 이용실적이 {n * 10}만원 미만이면 적립하지 않습니다."),
            "refusal": f"{inst}카드의 해외 결제 수수료율은 얼마인가?",
        },
        {
            "source": f"{inst}_fund_disclosure.pdf",
            "pages": [
                f"{inst}자산운용 채권혼합형 펀드 공시 (비식별 샘플)\n제1조(운용보수)\n연간 총보수는 순자산의 0.{n}5%로 한다.\n"
                f"제2조(운용성과)\n직전 1년 수익률은 -{n}.{i + 2}%이며, 벤치마크 대비 +0.{n}%p이다.",
                f"제3조(환매수수료)\n가입 후 {n * 30}일 미만 환매 시 이익금의 {n * 10}%를 환매수수료로 부과한다.\n"
                f"다만, 적립식 자동이체 계좌는 이를 면제합니다.",
            ],
            "normal": (f"{inst}자산운용 펀드의 직전 1년 수익률과 벤치마크 대비 성과는?", "제2조",
                       f"직전 1년 수익률은 -{n}.{i + 2}%이며, 벤치마크 대비 +0.{n}%p입니다."),
            "exception": (f"{inst}자산운용 펀드를 일찍 환매하면 수수료가 있나?", "제3조",
                          f"가입 후 {n * 30}일 미만 환매 시 이익금의 {n * 10}%를 환매수수료로 부과합니다. 다만 적립식 자동이체 계좌는 면제됩니다."),
            "refusal": f"{inst}자산운용 펀드의 최소 가입금액은 얼마인가?",
        },
        {
            "source": f"{inst}_pension_terms.pdf",
            "pages": [
                f"{inst}생명 확정기여형 퇴직연금 약관 (비식별 샘플)\n제1조(목적)\n이 약관은 {inst}생명 퇴직연금 운용에 관한 사항을 정한다.\n"
                f"제2조(연금 수령)\n가입자는 만 {54 + n}세 이후 연금으로 수령할 수 있다.",
                f"제3조(중도인출)\n중도인출은 적립금의 {n * 10}% 범위에서 연 {n}회까지 허용한다.\n"
                f"다만, 무주택자의 주택구입 사유는 횟수 제한을 적용하지 않습니다.\n"
                f"제4조(운용관리수수료)\n운용관리수수료는 적립금의 연 0.{n}%로 한다.",
            ],
            "normal": (f"{inst}생명 퇴직연금은 몇 세부터 연금으로 받을 수 있어?", "제2조",
                       f"만 {54 + n}세 이후 연금으로 수령할 수 있습니다."),
            "exception": (f"{inst}생명 퇴직연금 중도인출 한도와 예외 사유는?", "제3조",
                          f"중도인출은 적립금의 {n * 10}% 범위에서 연 {n}회까지 허용됩니다. 다만 무주택자의 주택구입 사유는 횟수 제한을 적용하지 않습니다."),
            "refusal": f"{inst}생명 퇴직연금의 사망 시 유족 일시금 지급 기준은?",
        },
        {
            "source": f"{inst}_savings_terms.pdf",
            "pages": [
                f"{inst}저축은행 자유적금 약관 (비식별 샘플)\n제1조(목적)\n이 약관은 {inst}저축은행 자유적금 거래에 관한 사항을 정한다.\n"
                f"제2조(월 납입한도)\n월 납입한도는 {n * 50}만원으로 한다.",
                f"제3조(만기 후 이율)\n만기 후 {n}개월 이내 해지 시 약정이율의 {n * 10}%를 적용한다.\n"
                f"단, 만기일이 휴일이면 다음 영업일까지는 약정이율을 적용합니다.",
            ],
            "normal": (f"{inst}저축은행 자유적금에 한 달에 최대 얼마까지 넣을 수 있나?", "제2조",
                       f"월 납입한도는 {n * 50}만원입니다."),
            "exception": (f"{inst}저축은행 자유적금 만기 후 이율은 어떻게 적용돼?", "제3조",
                          f"만기 후 {n}개월 이내 해지 시 약정이율의 {n * 10}%를 적용합니다. 단, 만기일이 휴일이면 다음 영업일까지는 약정이율을 적용합니다."),
            "refusal": f"{inst}저축은행 자유적금의 비과세 한도는 얼마인가?",
        },
    ]


def _record(context: str, question: str, gen: GeneratedAnswer) -> dict:
    return {"messages": [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"문서:\n{context}\n\n질문: {question}"},
        {"role": "assistant", "content": gen.model_dump_json()},
    ]}


def build_examples() -> tuple[list[dict], list[dict]]:
    train, valid = [], []
    for i, inst in enumerate(INSTITUTIONS):
        for doc in _family_docs(i, inst):
            pages = [{"source": doc["source"], "page": p + 1, "text": t} for p, t in enumerate(doc["pages"])]
            clauses: list[Clause] = split_into_clauses(pages, version="default")
            by_id = {c.clause_id: c for c in clauses}
            context = _format_context(clauses)
            out = valid if i == VALID_VARIANT else train
            for kind in ("normal", "exception"):
                question, clause_id, answer = doc[kind]
                gen = GeneratedAnswer(answer=answer, cited_chunk_ids=[by_id[clause_id].chunk_id], found_in_doc=True)
                out.append(_record(context, question, gen))
            refusal = GeneratedAnswer(answer="제공된 문서에서 해당 내용을 찾을 수 없습니다.",
                                      cited_chunk_ids=[], found_in_doc=False)
            out.append(_record(context, doc["refusal"], refusal))
    return train, valid


def write_dataset(out_dir: Path) -> dict[str, int]:
    out_dir.mkdir(parents=True, exist_ok=True)
    train, valid = build_examples()
    counts = {}
    for name, rows in (("train", train), ("valid", valid)):
        with open(out_dir / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        counts[name] = len(rows)
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="MLX LoRA SFT 데이터셋 생성")
    parser.add_argument("--out-dir", type=Path, default=Path("finetune/data"))
    args = parser.parse_args()
    print(write_dataset(args.out_dir))


if __name__ == "__main__":
    main()
