from django import template
from django.utils.safestring import mark_safe

import bleach
import markdown


register = template.Library()


ALLOWED_TAGS = list(bleach.sanitizer.ALLOWED_TAGS) + [
    "p",
    "pre",
    "code",
    "span",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "table",
    "thead",
    "tbody",
    "tr",
    "th",
    "td",
    "blockquote",
    "br",
    "hr",
]

ALLOWED_ATTRIBUTES = {
    "*": ["class"],
    "a": ["href", "title", "target", "rel"],
}


@register.filter(name="render_markdown")
def render_markdown(value: str) -> str:
    html = markdown.markdown(
        value or "",
        extensions=["fenced_code", "tables", "sane_lists", "nl2br"],
    )
    cleaned = bleach.clean(html, tags=ALLOWED_TAGS, attributes=ALLOWED_ATTRIBUTES)
    return mark_safe(cleaned)


@register.filter(name="progress_width")
def progress_width(value: int) -> str:
    try:
        numeric = int(value)
    except (TypeError, ValueError):
        numeric = 0
    return f"width: {max(0, min(numeric, 100))}%;"