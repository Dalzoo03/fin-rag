import asyncio
import os

import pytest

import app.mcp_server as srv

PAGES = [{"source": "terms.pdf", "page": 1, "text": (
    "제16조(중도해지 수수료)\n중도해지 수수료는 해지금액의 1.5%로 한다.\n"
    "제18조(만기 전 해지)\n만기 전 해지 시 제16조에 의한 수수료를 부과한다.\n"
    "제3조(면책)\n천재지변은 보상하지 않는다.")}]


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    (tmp_path / "terms.pdf").write_bytes(b"x")
    monkeypatch.setattr(srv, "extract_pages", lambda p: PAGES if p.name == "terms.pdf" else [])
    return str(tmp_path)


def test_three_tools_registered():
    names = {t.name for t in asyncio.run(srv.mcp.list_tools())}
    assert names == {"search_financial_terms", "compare_financial_terms", "verify_financial_answer"}


def test_search_expands_cross_refs(data_dir):
    out = srv.search_financial_terms("만기 전 해지", top_k=1, data_dir=data_dir)
    assert out["chunks"][0]["clause_id"] == "제18조"
    assert [c["clause_id"] for c in out["cross_ref_chunks"]] == ["제16조"]
    assert out["should_abstain"] is False

    plain = srv.search_financial_terms("만기 전 해지", top_k=1, include_cross_refs=False, data_dir=data_dir)
    assert plain["cross_ref_chunks"] == []


def test_search_rejects_missing_data_dir(tmp_path):
    with pytest.raises(ValueError):
        srv.search_financial_terms("수수료", data_dir=str(tmp_path / "nope"))


def test_compare_returns_summary_and_diffs(tmp_path, monkeypatch):
    (tmp_path / "old.pdf").write_bytes(b"x")
    (tmp_path / "new.pdf").write_bytes(b"x")
    texts = {"old.pdf": "제16조(중도해지 수수료)\n수수료는 1.5%로 한다.",
             "new.pdf": "제16조(중도해지 수수료)\n수수료는 2.0%로 한다."}
    monkeypatch.setattr(srv, "extract_pages",
                        lambda p: [{"source": p.name, "page": 1, "text": texts[p.name]}])
    out = srv.compare_financial_terms("old.pdf", "new.pdf", data_dir=str(tmp_path))
    assert out["summary"] == {"modified": 1, "added": 0, "removed": 0, "unchanged": 0}
    assert out["diffs"][0]["removed_numbers"] == ["1.5%"]


def test_compare_blocks_path_escape(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    (data / "ok.pdf").write_bytes(b"x")
    (tmp_path / "secret.pdf").write_bytes(b"x")
    os.symlink(tmp_path / "secret.pdf", data / "link.pdf")
    for bad in ("../secret.pdf", "link.pdf", str(tmp_path / "secret.pdf"), "missing.pdf"):
        with pytest.raises(ValueError):
            srv.compare_financial_terms(bad, "ok.pdf", data_dir=str(data))


def test_verify_passes_grounded_answer(data_dir):
    cid = "default:terms.pdf:제16조:p1-1:0"
    out = srv.verify_financial_answer("중도해지 수수료는 1.5%입니다.", [cid], data_dir=data_dir)
    assert out["passed"] is True and out["resolved_citations"]


def test_verify_blocks_wrong_number_and_unknown_id(data_dir):
    cid = "default:terms.pdf:제16조:p1-1:0"
    bad_num = srv.verify_financial_answer("수수료는 3%입니다.", [cid], data_dir=data_dir)
    assert bad_num["passed"] is False and bad_num["unverified_numbers"] == ["3%"]
    bad_id = srv.verify_financial_answer("수수료는 1.5%입니다.", ["fake:id"], data_dir=data_dir)
    assert bad_id["passed"] is False and bad_id["invalid_chunk_ids"] == ["fake:id"]


def test_search_and_verify_never_read_external_symlink(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    (data / "terms.pdf").write_bytes(b"x")
    outside = tmp_path / "outside.pdf"
    outside.write_bytes(b"x")
    os.symlink(outside, data / "link.pdf")
    read: list = []
    secret = [{"source": "outside.pdf", "page": 1, "text": "제9조(비밀)\n외부 비밀 수수료는 9.9%이다."}]

    def fake_extract(p):
        read.append(p)
        return secret if p.name == "outside.pdf" else PAGES

    monkeypatch.setattr(srv, "extract_pages", fake_extract)
    out = srv.search_financial_terms("외부 비밀 수수료", top_k=5, data_dir=str(data))
    assert all(c["source"] != "outside.pdf" for c in out["chunks"] + out["cross_ref_chunks"])
    v = srv.verify_financial_answer("9.9%", ["default:outside.pdf:제9조:p1-1:0"], data_dir=str(data))
    assert v["passed"] is False and v["invalid_chunk_ids"]
    assert outside.resolve() not in {p.resolve() for p in read}
    assert read and all(p.name == "terms.pdf" for p in read)
