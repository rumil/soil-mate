"""Every language has the same keys and placeholders as strings.json (brief section 18)."""

from tools.translations import problems


def test_translations_are_complete() -> None:
    assert problems() == {}
