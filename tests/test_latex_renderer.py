import pytest

from core.latex_renderer import markdown_latex_to_html


def test_renders_emphasis_and_math():
    html = markdown_latex_to_html("Esta é uma **explicação** com $x^2$.")
    assert "<strong>explicação</strong>" in html
    assert "x^2" in html


def test_strips_script_and_event_handlers():
    html = markdown_latex_to_html("<script>alert('xss')</script><img src=x onerror=alert(1)>")
    assert "<script" not in html.lower()
    assert "onerror" not in html.lower()
    assert "<img" not in html.lower()


def test_strips_javascript_links():
    html = markdown_latex_to_html("[clique](javascript:alert(1))")
    assert "javascript:" not in html.lower()


def test_preserves_code_blocks():
    html = markdown_latex_to_html("```python\nprint('hi')\n```")
    assert "print" in html
    assert "<pre>" in html or "<code>" in html


def test_does_not_double_escape_entities():
    html = markdown_latex_to_html("A & B")
    assert "A &amp; B" in html