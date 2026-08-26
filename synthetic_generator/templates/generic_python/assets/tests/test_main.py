from src.main import summarize


def test_summarize_values():
    assert summarize([6, 8]) == {"count": 2, "average": 7}
