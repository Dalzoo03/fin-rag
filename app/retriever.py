"""BM25 / 벡터 / RRF 하이브리드 검색기.

rank_score는 정렬 전용(BM25 원점수, 코사인, RRF)이고, relevance_score는 답변 보류 판단용
원시 관련성(0.0~1.0)이다. RRF는 순위만 반영하므로 relevance_score로 쓰면 안 된다.
"""
import math
import re
from collections import Counter
from typing import Callable

from pydantic import BaseModel

from app.chunker import Clause
from app.normalize import CLAUSE_REF, NUMBER, norm

EmbedFn = Callable[[list[str]], list[list[float]]]

_TOKEN = re.compile(rf"(?P<ref>{CLAUSE_REF})|(?P<num>{NUMBER})|(?P<word>[가-힣]+|[a-z]+)")


class SearchResult(BaseModel):
    clause: Clause
    rank_score: float
    relevance_score: float
    method: str


def tokenize(text: str) -> list[str]:
    """조항 번호('제12조')·수치('1000원', '1.5%')는 정규화된 단일 토큰,
    한글 어절은 단어 + 문자 bigram(조사가 붙은 어절도 부분 매칭되도록)."""
    tokens: list[str] = []
    for m in _TOKEN.finditer(text.lower()):
        if m.lastgroup != "word":
            tokens.append(norm(m.group()))
            continue
        word = m.group()
        tokens.append(word)
        if re.fullmatch(r"[가-힣]{3,}", word):
            tokens.extend(word[i:i + 2] for i in range(len(word) - 1))
    return tokens


def _doc_text(c: Clause) -> str:
    return f"{c.clause_id} {c.title}\n{c.text}"


def _cosine(a: list[float], b: list[float]) -> float:
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(x * x for x in b))
    if na == 0 or nb == 0:
        return 0.0
    return sum(x * y for x, y in zip(a, b)) / (na * nb)


def make_openai_embed_fn(
    api_key: str, model: str = "text-embedding-3-small", base_url: str | None = None
) -> EmbedFn:
    from openai import OpenAI

    # 로컬 Ollama 등 OpenAI 호환 서버는 키를 검사하지 않지만 SDK는 빈 키를 거부한다.
    base_url = (base_url or "").strip() or None
    api_key = (api_key or "").strip()
    if base_url and not api_key:
        api_key = "ollama"
    client = OpenAI(api_key=api_key, base_url=base_url)

    def embed(texts: list[str]) -> list[list[float]]:
        res = client.embeddings.create(model=model, input=texts)
        return [d.embedding for d in res.data]

    return embed


class BM25Retriever:
    def __init__(self, clauses: list[Clause], k1: float = 1.5, b: float = 0.75):
        self.clauses = clauses
        self.k1, self.b = k1, b
        self.doc_tokens = [Counter(tokenize(_doc_text(c))) for c in clauses]
        self.doc_len = [sum(t.values()) for t in self.doc_tokens]
        self.avgdl = (sum(self.doc_len) / len(clauses)) if clauses else 0.0
        df: Counter = Counter()
        for t in self.doc_tokens:
            df.update(t.keys())
        n = len(clauses)
        self.idf = {term: math.log(1 + (n - f + 0.5) / (f + 0.5)) for term, f in df.items()}

    def score_all(self, query: str) -> list[tuple[float, float]]:
        """문서별 (BM25 점수, 질의 토큰 적중 비율 0~1)."""
        q_terms = set(tokenize(query))
        out = []
        for tf, dl in zip(self.doc_tokens, self.doc_len):
            score = 0.0
            for term in q_terms:
                f = tf.get(term, 0)
                if f:
                    denom = f + self.k1 * (1 - self.b + self.b * dl / (self.avgdl or 1))
                    score += self.idf[term] * f * (self.k1 + 1) / denom
            hit = sum(1 for t in q_terms if t in tf) / len(q_terms) if q_terms else 0.0
            out.append((score, hit))
        return out

    def search(self, query: str, top_k: int = 5) -> list[SearchResult]:
        scored = self.score_all(query)
        order = sorted(range(len(self.clauses)), key=lambda i: scored[i][0], reverse=True)[:top_k]
        return [SearchResult(clause=self.clauses[i], rank_score=scored[i][0],
                             relevance_score=scored[i][1], method="bm25") for i in order]


class VectorRetriever:
    def __init__(self, clauses: list[Clause], embed_fn: EmbedFn):
        self.clauses = clauses
        self.embed_fn = embed_fn
        self.vectors = embed_fn([_doc_text(c) for c in clauses]) if clauses else []

    def score_all(self, query: str) -> list[float]:
        if not self.clauses:
            return []
        q = self.embed_fn([query])[0]
        return [_cosine(q, v) for v in self.vectors]

    def search(self, query: str, top_k: int = 5) -> list[SearchResult]:
        scores = self.score_all(query)
        order = sorted(range(len(self.clauses)), key=lambda i: scores[i], reverse=True)[:top_k]
        return [SearchResult(clause=self.clauses[i], rank_score=scores[i],
                             relevance_score=max(0.0, scores[i]), method="vector") for i in order]


class HybridRetriever:
    def __init__(self, clauses: list[Clause], embed_fn: EmbedFn):
        self.clauses = clauses
        self.bm25 = BM25Retriever(clauses)
        self.vector = VectorRetriever(clauses, embed_fn)

    def search(self, query: str, top_k: int = 5, rrf_k: int = 60) -> list[SearchResult]:
        n = len(self.clauses)
        bm25 = self.bm25.score_all(query)
        cos = self.vector.score_all(query)
        bm25_rank = sorted(range(n), key=lambda i: bm25[i][0], reverse=True)
        vec_rank = sorted(range(n), key=lambda i: cos[i], reverse=True)
        rrf = [0.0] * n
        for ranking in (bm25_rank, vec_rank):
            for r, i in enumerate(ranking, start=1):
                rrf[i] += 1.0 / (rrf_k + r)
        order = sorted(range(n), key=lambda i: rrf[i], reverse=True)[:top_k]
        return [SearchResult(clause=self.clauses[i], rank_score=rrf[i],
                             relevance_score=max(max(0.0, cos[i]), bm25[i][1]), method="hybrid")
                for i in order]
