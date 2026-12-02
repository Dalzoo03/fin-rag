from app.parser import load_data_dir


def test_load_empty_dir(tmp_path):
    assert load_data_dir(tmp_path) == []
