"""README.md and reports/memo.md must match the saved outputs."""

import pytest

from build_docs import DOCS_DIR, DOCUMENTS, build_values, render


def test_unknown_placeholder_is_an_error():
    assert render("Rate {{ a }}", {"a": "1%"}) == "Rate 1%"
    with pytest.raises(KeyError, match="missing_one"):
        render("{{missing_one}}", {"a": "1%"})


@pytest.mark.parametrize("name", list(DOCUMENTS))
def test_saved_document_is_up_to_date(name):
    """Fails if someone edits the finished file or forgets to rebuild it."""
    expected = render((DOCS_DIR / name).read_text(encoding="utf-8"), build_values())
    assert DOCUMENTS[name].read_text(encoding="utf-8").endswith(expected)
