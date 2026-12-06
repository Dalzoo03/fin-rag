import json
from pathlib import Path

from app.chunker import split_into_clauses
from app.main import SYSTEM_PROMPT, GeneratedAnswer
from app.verifier import verify_grounded_answer
from finetune.build_dataset import _family_docs, INSTITUTIONS, write_dataset


def _load(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _all_chunks() -> dict:
    chunks = {}
    for i, inst in enumerate(INSTITUTIONS):
        for doc in _family_docs(i, inst):
            pages = [{"source": doc["source"], "page": p + 1, "text": t} for p, t in enumerate(doc["pages"])]
            chunks.update({c.chunk_id: c for c in split_into_clauses(pages, version="default")})
    return chunks


def _build(tmp_path):
    counts = write_dataset(tmp_path)
    return counts, _load(tmp_path / "train.jsonl") + _load(tmp_path / "valid.jsonl")


def test_dataset_counts(tmp_path):
    counts, _ = _build(tmp_path)
    assert counts["train"] >= 60 and counts["valid"] >= 15
    assert len(_load(tmp_path / "train.jsonl")) == counts["train"]


def test_answers_parse_and_grounded(tmp_path):
    _, rows = _build(tmp_path)
    chunks = _all_chunks()
    kinds = {True: 0, False: 0}
    for r in rows:
        roles = [m["role"] for m in r["messages"]]
        assert roles == ["system", "user", "assistant"]
        assert r["messages"][0]["content"] == SYSTEM_PROMPT
        gen = GeneratedAnswer.model_validate_json(r["messages"][2]["content"])
        kinds[gen.found_in_doc] += 1
        if gen.found_in_doc:
            for cid in gen.cited_chunk_ids:
                assert f"[chunk_id: {cid}]" in r["messages"][1]["content"]
            ver = verify_grounded_answer(gen.answer, gen.cited_chunk_ids, chunks)
            assert ver.passed, (gen, ver)
        else:
            assert gen.cited_chunk_ids == []
    assert kinds[False] > 0 and kinds[True] == 2 * kinds[False]


def test_no_question_leakage_with_eval(tmp_path):
    _, rows = _build(tmp_path)
    ours = {r["messages"][1]["content"].rsplit("질문: ", 1)[1].strip() for r in rows}
    eval_qs = set()
    for name in ("sample_dataset.json", "extended_dataset.json"):
        data = json.loads(Path("eval", name).read_text(encoding="utf-8"))
        eval_qs |= {q["question"].strip() for q in data["queries"]}
        eval_sources = {d["source"] for d in data["documents"]}
        assert not any(eval_src in r["messages"][1]["content"] for r in rows for eval_src in eval_sources)
    assert ours.isdisjoint(eval_qs)
