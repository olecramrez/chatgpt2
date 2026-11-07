import json

from django import template
from django.conf import settings
from django.templatetags.static import static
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


@register.simple_tag(name="webchat_frontend_assets")
def webchat_frontend_assets() -> str:
    dev_server_url = getattr(settings, "FRONTEND_DEV_SERVER_URL", "")
    dev_entrypoint = getattr(settings, "FRONTEND_DEV_ENTRYPOINT", "src/main.jsx")
    build_entrypoint = getattr(settings, "FRONTEND_BUILD_ENTRYPOINT", "index.html")
    static_subdir = getattr(settings, "FRONTEND_STATIC_SUBDIR", "frontend")
    runtime_mode = getattr(settings, "FRONTEND_RUNTIME_MODE", "auto")
    global_version = '20261009-6'

    use_dev_server = bool(dev_server_url) and runtime_mode != "build"
    if use_dev_server:
        return mark_safe(
            "\n".join(
                [
                    f'<script type="module" src="{dev_server_url}/@vite/client"></script>',
                    f'<script type="module" src="{dev_server_url}/{dev_entrypoint}"></script>',
                ]
            )
        )

    manifest_path = getattr(settings, "FRONTEND_MANIFEST_PATH", None)
    if not manifest_path:
        return ""

    try:
        manifest_text = manifest_path.read_text(encoding="utf-8")
        manifest = json.loads(manifest_text)
        asset_version = str(int(manifest_path.stat().st_mtime))
    except (FileNotFoundError, OSError, json.JSONDecodeError):
        return ""

    entry = manifest.get(build_entrypoint)
    if not entry:
        return ""

    tags: list[str] = []
    for import_name in entry.get("imports", []):
        imported_entry = manifest.get(import_name)
        imported_file = imported_entry.get("file") if imported_entry else ""
        if imported_file:
            tags.append(
                f'<link rel="modulepreload" href="{static(f"{static_subdir}/{imported_file}")}?v={global_version}-{asset_version}">' 
            )

    for css_file in entry.get("css", []):
        tags.append(
            f'<link rel="stylesheet" href="{static(f"{static_subdir}/{css_file}")}?v={global_version}-{asset_version}">' 
        )

    entry_file = entry.get("file")
    if entry_file:
        tags.append(
            f'<script type="module" src="{static(f"{static_subdir}/{entry_file}")}?v={global_version}-{asset_version}"></script>'
        )

    return mark_safe("\n".join(tags))