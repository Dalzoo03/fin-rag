from app.chunker import Clause
from app.diff import match_clauses


def test_matches_shifted_clause_number_and_detects_number_change():
    old = [
        Clause(chunk_id="old:o.pdf:제10조:p2-2:0", source="o.pdf", version="old", clause_id="제10조", title="중도해지 수수료", text="중도해지 수수료는 1.5%로 한다.", page_start=2, page_end=2),
    ]
    new = [
        Clause(chunk_id="new:n.pdf:제10조:p2-2:0", source="n.pdf", version="new", clause_id="제10조", title="정의", text="이 약관에서 사용하는 용어는 다음과 같다.", page_start=2, page_end=2),
        Clause(chunk_id="new:n.pdf:제11조:p3-3:1", source="n.pdf", version="new", clause_id="제11조", title="중도해지 수수료", text="중도해지 수수료는 2.0%로 한다.", page_start=3, page_end=3),
    ]
    diffs = match_clauses(old, new)
    modified = [d for d in diffs if d.status == "modified"]
    added = [d for d in diffs if d.status == "added"]

    assert len(modified) == 1
    assert modified[0].old_clause.clause_id == "제10조"
    assert modified[0].new_clause.clause_id == "제11조"
    assert "1.5%" in modified[0].removed_numbers
    assert "2.0%" in modified[0].added_numbers
    assert len(added) == 1


def test_unchanged_and_removed():
    keep = dict(source="o.pdf", clause_id="제1조", title="목적", text="이 약관은 예금 거래를 규정한다.", page_start=1, page_end=1)
    old = [
        Clause(chunk_id="old:1", version="old", **keep),
        Clause(chunk_id="old:2", source="o.pdf", version="old", clause_id="제9조", title="경품", text="경품을 지급한다.", page_start=2, page_end=2),
    ]
    new = [Clause(chunk_id="new:1", version="new", **keep)]
    statuses = sorted(d.status for d in match_clauses(old, new))
    assert statuses == ["removed", "unchanged"]


def test_diff_keeps_sign_of_changed_numbers():
    mk = lambda v, t: Clause(chunk_id=f"{v}:x.pdf:제2조:p1-1:0", source="x.pdf", version=v, clause_id="제2조", title="가산 금리", text=t, page_start=1, page_end=1)
    d = match_clauses([mk("old", "가산 금리는 -1.5%로 한다.")], [mk("new", "가산 금리는 1.5%로 한다.")])[0]
    assert d.status == "modified"
    assert d.removed_numbers == ["-1.5%"] and d.added_numbers == ["1.5%"]
