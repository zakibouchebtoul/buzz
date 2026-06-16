from pathlib import Path


def test_repository_is_available() -> None:
    assert Path("buzz").is_dir()
    assert Path("test.sh").is_file()
