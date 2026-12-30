import html
import re

import bleach

import markdown

_ALLOWED_TAGS = (
    "b", "i", "em", "strong", "code", "pre", "p", "br", "ul", "ol", "li",
    "blockquote", "table", "thead", "tbody", "tr", "th", "td", "math", "annotation",
)
_ALLOWED_ATTRIBUTES: dict[str, list[str]] = {}

_MATH_PATTERNS = [
    r"\$\$(?:.|\n)+?\$\$",
    r"\\\[(?:.|\n)+?\\\]",
    r"\\begin\{(equation\*?|align\*?|aligned|gather\*?|cases|pmatrix|bmatrix|vmatrix)\}(?:.|\n)+?\\end\{\1\}",
    r"\\\((?:.|\n)+?\\\)",
    r"(?<!\\)\$(?!\s)(?:\\.|[^$\n])+?(?<!\s)\$",
]
_COMBINED_MATH_RE = re.compile("|".join(f"({p})" for p in _MATH_PATTERNS))


def _protect_math(text: str):
    placeholders = []

    def _replacer(match):
        raw_math = match.group(0)
        idx = len(placeholders)
        safe_math = html.escape(raw_math, quote=False)
        placeholders.append(safe_math)
        return f"MATHPLACEHOLDERTOKEN{idx}ENDTOKEN"

    protected = _COMBINED_MATH_RE.sub(_replacer, text)
    return protected, placeholders


def _restore_math(html_text: str, placeholders: list[str]) -> str:
    for idx, math_block in enumerate(placeholders):
        html_text = html_text.replace(f"MATHPLACEHOLDERTOKEN{idx}ENDTOKEN", math_block)
    return html_text


def _sanitize_html(html_text: str) -> str:
    return bleach.clean(
        html_text,
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRIBUTES,
        strip=True,
    )


def markdown_latex_to_html(md_text: str) -> str:
    code_blocks = []

    def _code_replacer(match):
        idx = len(code_blocks)
        code_blocks.append(match.group(0))
        return f"CODEBLOCKTOKEN{idx}ENDTOKEN"

    text_no_code = re.sub(r"```(?:.|\n)*?```", _code_replacer, md_text)
    protected_text, math_placeholders = _protect_math(text_no_code)

    for idx, cb in enumerate(code_blocks):
        protected_text = protected_text.replace(f"CODEBLOCKTOKEN{idx}ENDTOKEN", cb)

    rendered = markdown.markdown(
        protected_text,
        extensions=["fenced_code", "tables", "nl2br"],
    )
    rendered = _restore_math(rendered, math_placeholders)
    return _sanitize_html(rendered)
