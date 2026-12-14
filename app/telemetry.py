"""요청 단위 구조화 트레이싱·메트릭.

프라이버시: 질문 원문·문서 본문·API 키는 기록하지 않는다. 수치·플래그만 남긴다.
"""
import os
import threading
import uuid
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, Field


class RequestTrace(BaseModel):
    trace_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    timestamp_utc: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    endpoint: str
    latency_ms: float
    abstained: bool
    verification_passed: bool
    steps_used: int = 1
    citations_count: int = 0
    invalid_chunk_count: int = 0
    unverified_number_count: int = 0


class TraceStore:
    """최근 maxlen건 메모리 링버퍼 + (FIN_RAG_TRACE_LOG 설정 시) JSONL 파일 기록."""

    def __init__(self, maxlen: int = 1000, log_path: str | Path | None = None):
        self._traces: deque[RequestTrace] = deque(maxlen=maxlen)
        self._lock = threading.Lock()
        self._log_path = log_path

    def _path(self) -> Path | None:
        p = self._log_path or (os.getenv("FIN_RAG_TRACE_LOG") or "").strip()
        return Path(p) if p else None

    def record(self, trace: RequestTrace) -> None:
        with self._lock:
            self._traces.append(trace)
            path = self._path()
            if path:
                with path.open("a", encoding="utf-8") as f:
                    f.write(trace.model_dump_json() + "\n")

    def traces(self) -> list[RequestTrace]:
        with self._lock:
            return list(self._traces)

    def clear(self) -> None:
        with self._lock:
            self._traces.clear()

    def summary(self) -> dict:
        traces = self.traces()

        def agg(ts: list[RequestTrace]) -> dict:
            n = len(ts)
            return {
                "total_requests": n,
                "avg_latency_ms": sum(t.latency_ms for t in ts) / n if n else 0.0,
                "pass_rate": sum(t.verification_passed for t in ts) / n if n else 0.0,
                "abstain_rate": sum(t.abstained for t in ts) / n if n else 0.0,
            }

        by_endpoint: dict[str, list[RequestTrace]] = {}
        for t in traces:
            by_endpoint.setdefault(t.endpoint, []).append(t)
        return {**agg(traces), "by_endpoint": {ep: agg(ts) for ep, ts in by_endpoint.items()}}


trace_store = TraceStore()
