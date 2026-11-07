import base64
import csv
import hashlib
from html import unescape
from html.parser import HTMLParser
import json
import mimetypes
import os
import re
import shutil
import ssl
import subprocess
import zipfile
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from pathlib import Path
from typing import Any

import pandas as pd
import py7zr
import pytesseract
import rarfile
from PIL import Image
from docx import Document
from openpyxl import load_workbook
from pptx import Presentation
import tiktoken

from config import (
    UPLOADS_DIR,
    CACHE_DIR,
    MISTRAL_OCR_ENABLED,
    MISTRAL_OCR_INSECURE,
    MISTRAL_OCR_MAX_FILE_MB,
    MISTRAL_OCR_MAX_PAGES_PER_PART,
    MISTRAL_OCR_MODEL,
    MISTRAL_OCR_TIMEOUT_SECONDS,
    MISTRAL_OCR_URL,
    TESSERACT_CMD,
    TESSDATA_DIR,
)


TEXT_EXTENSIONS = {
    ".txt",
    ".md",
    ".jsonl",
    ".py",
    ".log",
}

HTML_EXTENSIONS = {
    ".html",
    ".htm",
}

IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".bmp",
    ".tif",
    ".tiff",
    ".webp",
}

ARCHIVE_EXTENSIONS = {
    ".zip",
    ".7z",
    ".rar",
}

SUPPORTED_IN_ARCHIVE_EXTENSIONS = (
    TEXT_EXTENSIONS
    | HTML_EXTENSIONS
    | IMAGE_EXTENSIONS
    | {
        ".json",
        ".csv",
        ".docx",
        ".xlsx",
        ".xls",
        ".pptx",
        ".pdf",
    }
)

TOKEN_ENCODING = tiktoken.get_encoding("cl100k_base")

# Limites para evitar Markdown excessivamente grande.
MAX_EXCEL_ROWS = 5_000
MAX_EXCEL_COLUMNS = 100
MAX_CSV_ROWS = 5_000
MAX_ARCHIVE_FILES = 200
MISTRAL_SPLIT_CACHE_DIR = CACHE_DIR / "mistral_parts"
LAST_EXTRACTION_DETAILS: dict[str, dict[str, str]] = {}
MISTRAL_OCR_MODE_OVERRIDE: str | None = None


class SimpleResponse:
    def __init__(self, status_code: int, body: bytes, headers=None):
        self.status_code = status_code
        self._body = body
        self.headers = headers or {}

    @property
    def ok(self) -> bool:
        return 200 <= self.status_code < 300

    @property
    def text(self) -> str:
        return self._body.decode("utf-8", errors="replace")

    def json(self):
        return json.loads(self.text)


def build_network_error_message(action: str, exc: URLError) -> str:
    reason = getattr(exc, "reason", exc)
    detail = str(reason)
    if "CERTIFICATE_VERIFY_FAILED" in detail:
        return (
            f"Erro de rede ao {action}: falha na validacao do certificado SSL. "
            "Configure MISTRAL_OCR_INSECURE=true para teste local ou instale a cadeia "
            "de certificados da rede no Windows."
        )
    return f"Erro de rede ao {action}: {exc}"


def get_mistral_token(required: bool = True) -> str:
    token = (
        os.getenv("MISTRAL_OCR_TOKEN")
        or os.getenv("LIA_GPT_API_KEY")
        or os.getenv("OPENAI_API_KEY")
        or os.getenv("LIA_API_KEY")
        or ""
    ).strip()
    if not token and required:
        raise RuntimeError(
            "Nenhum token do Mistral OCR encontrado. Defina MISTRAL_OCR_TOKEN, LIA_GPT_API_KEY, OPENAI_API_KEY ou LIA_API_KEY."
        )
    return token


def get_mistral_ocr_mode() -> str:
    if MISTRAL_OCR_MODE_OVERRIDE in {"auto", "mistral", "local"}:
        return str(MISTRAL_OCR_MODE_OVERRIDE)
    return "auto"


def should_try_mistral_ocr() -> bool:
    mode = get_mistral_ocr_mode()
    token_available = bool(get_mistral_token(required=False))

    if mode == "local":
        return False
    if mode == "mistral":
        return token_available
    return MISTRAL_OCR_ENABLED and token_available


def set_mistral_ocr_mode(mode: str | None) -> None:
    global MISTRAL_OCR_MODE_OVERRIDE
    MISTRAL_OCR_MODE_OVERRIDE = mode if mode in {"auto", "mistral", "local"} else None


def set_last_extraction_details(path: Path, backend: str, note: str = "") -> None:
    LAST_EXTRACTION_DETAILS[str(path.resolve())] = {
        "backend": backend,
        "note": note,
    }


def get_last_extraction_details(path: Path) -> dict[str, str]:
    return LAST_EXTRACTION_DETAILS.get(str(path.resolve()), {})


def metadata_cache_path(markdown_path: Path) -> Path:
    return markdown_path.with_suffix(".meta.json")


def save_markdown_metadata(markdown_path: Path, metadata: dict[str, str]) -> None:
    metadata_cache_path(markdown_path).write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_markdown_metadata(markdown_path: Path) -> dict[str, str]:
    meta_path = metadata_cache_path(markdown_path)
    if not meta_path.exists():
        return {
            "backend": "cache_legado",
            "note": "Documento carregado de cache antigo, sem metadados do backend de extração.",
        }
    try:
        data = json.loads(meta_path.read_text(encoding="utf-8", errors="ignore"))
    except ValueError:
        return {
            "backend": "cache_legado",
            "note": "Documento carregado de cache antigo, sem metadados válidos do backend de extração.",
        }
    return data if isinstance(data, dict) else {}


def should_refresh_legacy_cache(path: Path, metadata: dict[str, str]) -> bool:
    extension = path.suffix.lower()
    backend = metadata.get("backend")
    is_visual_document = extension == ".pdf" or extension in IMAGE_EXTENSIONS

    if not is_visual_document:
        return False

    if backend == "cache_legado":
        return True

    if backend == "fallback_local" and MISTRAL_OCR_INSECURE:
        note = metadata.get("note", "")
        if "CERTIFICATE_VERIFY_FAILED" in note or "certificado SSL" in note:
            return True

    return False


def encode_file_as_data_url(path: Path, mime_type: str) -> str:
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def build_mistral_document_payload(path: Path) -> dict:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return {
            "type": "document_url",
            "document_url": encode_file_as_data_url(path, "application/pdf"),
            "file_name": path.name,
        }

    mime_type, _ = mimetypes.guess_type(path.name)
    mime_type = mime_type or "image/png"
    return {
        "type": "image_url",
        "image_url": encode_file_as_data_url(path, mime_type),
        "file_name": path.name,
    }


def call_mistral_ocr(document_payload: dict, insecure: bool | None = None) -> dict:
    ssl_context = None
    if MISTRAL_OCR_INSECURE if insecure is None else insecure:
        ssl_context = ssl._create_unverified_context()

    request = Request(
        MISTRAL_OCR_URL,
        data=json.dumps(
            {
                "model": MISTRAL_OCR_MODEL,
                "document": document_payload,
            }
        ).encode("utf-8"),
        headers={
            "accept": "application/json",
            "Authorization": f"Bearer {get_mistral_token()}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urlopen(request, timeout=MISTRAL_OCR_TIMEOUT_SECONDS, context=ssl_context) as response:
            payload = SimpleResponse(
                status_code=response.status,
                body=response.read(),
                headers=dict(response.headers.items()),
            )
    except HTTPError as exc:
        payload = SimpleResponse(
            status_code=exc.code,
            body=exc.read(),
            headers=dict(exc.headers.items()),
        )
    except URLError as exc:
        raise RuntimeError(build_network_error_message("chamar o Mistral OCR", exc)) from exc

    if not payload.ok:
        raise RuntimeError(f"Falha no Mistral OCR ({payload.status_code}): {payload.text}")

    data = payload.json()
    if not isinstance(data, dict):
        raise RuntimeError("Resposta invalida do Mistral OCR.")
    return data


def clear_mistral_split_dir(output_dir: Path) -> None:
    if output_dir.exists():
        shutil.rmtree(output_dir, ignore_errors=True)
    output_dir.mkdir(parents=True, exist_ok=True)


def split_pdf_for_mistral(path: Path) -> list[tuple[Path, int]]:
    import pymupdf as fitz

    max_size_bytes = max(1, MISTRAL_OCR_MAX_FILE_MB) * 1024 * 1024
    max_pages_per_part = max(1, MISTRAL_OCR_MAX_PAGES_PER_PART)
    file_hash = calculate_file_hash(path)
    output_dir = MISTRAL_SPLIT_CACHE_DIR / f"{file_hash}_{path.stem}"
    clear_mistral_split_dir(output_dir)

    parts: list[tuple[Path, int]] = []

    with fitz.open(path) as source:
        total_pages = len(source)
        start_page = 0
        part_index = 1

        while start_page < total_pages:
            final_path = output_dir / f"{path.stem}.part{part_index:03d}.pdf"
            temp_path = output_dir / f"{path.stem}.part{part_index:03d}.tmp.pdf"
            last_good_end = start_page
            page_index = start_page + 1

            while page_index <= total_pages and (page_index - start_page) <= max_pages_per_part:
                partial = fitz.open()
                partial.insert_pdf(source, from_page=start_page, to_page=page_index - 1)
                partial.save(temp_path, garbage=4, deflate=True)
                partial.close()

                if temp_path.stat().st_size > max_size_bytes:
                    if page_index == start_page + 1:
                        raise RuntimeError(
                            f"A pagina {page_index} sozinha excede o tamanho maximo permitido para o Mistral OCR."
                        )
                    temp_path.unlink(missing_ok=True)
                    break

                temp_path.replace(final_path)
                last_good_end = page_index
                page_index += 1

            temp_path.unlink(missing_ok=True)

            if last_good_end == start_page:
                raise RuntimeError("Nao foi possivel gerar uma parte valida do PDF para o Mistral OCR.")

            parts.append((final_path, start_page))
            start_page = last_good_end
            part_index += 1

    return parts


def format_mistral_pages(pages: list[dict], total_pages: int | None = None) -> str:
    parts: list[str] = []

    for index, page in enumerate(pages, start=1):
        page_number = page.get("index")
        if isinstance(page_number, int):
            page_number += 1
        else:
            page_number = index

        label = f"## Página {page_number}"
        if total_pages:
            label += f" de {total_pages}"

        markdown = str(page.get("markdown", "")).strip()
        parts.extend(
            [
                "",
                label,
                "",
                "*Extração: Mistral OCR*",
                "",
                markdown if markdown else "> Nenhum texto identificado nesta página.",
            ]
        )

    return "\n".join(parts)


def read_pdf_file_with_mistral(path: Path) -> str:
    aggregated_pages: list[dict] = []
    split_parts = split_pdf_for_mistral(path)

    for part_path, page_offset in split_parts:
        data = call_mistral_ocr(build_mistral_document_payload(part_path))
        pages = data.get("pages") or []
        if not isinstance(pages, list):
            raise RuntimeError(f"Resposta inesperada do Mistral OCR para {part_path.name}.")

        for index, page in enumerate(pages):
            page_copy = dict(page) if isinstance(page, dict) else {"markdown": str(page)}
            provided_index = page_copy.get("index")
            if isinstance(provided_index, int):
                page_copy["index"] = provided_index + page_offset
            else:
                page_copy["index"] = page_offset + index
            aggregated_pages.append(page_copy)

    return format_mistral_pages(aggregated_pages, total_pages=len(aggregated_pages))


def read_image_file_with_mistral(path: Path) -> str:
    data = call_mistral_ocr(build_mistral_document_payload(path))
    pages = data.get("pages") or []
    if not isinstance(pages, list) or not pages:
        raise RuntimeError(f"Resposta inesperada do Mistral OCR para {path.name}.")

    content = str((pages[0] or {}).get("markdown", "")).strip()
    if not content:
        return "> O Mistral OCR nao identificou texto na imagem."
    return content


def configure_tesseract() -> None:
    if not TESSERACT_CMD.exists():
        raise FileNotFoundError(
            "Tesseract não encontrado em: "
            f"{TESSERACT_CMD}"
        )

    pytesseract.pytesseract.tesseract_cmd = str(
        TESSERACT_CMD
    )

    if TESSDATA_DIR.exists():
        os.environ["TESSDATA_PREFIX"] = str(
            TESSDATA_DIR
        )


def select_ocr_language() -> str:
    if not TESSDATA_DIR.exists():
        return "eng"

    languages = []

    if (TESSDATA_DIR / "por.traineddata").exists():
        languages.append("por")

    if (TESSDATA_DIR / "eng.traineddata").exists():
        languages.append("eng")

    return "+".join(languages) if languages else "eng"


def calculate_file_hash(path: Path) -> str:
    sha256 = hashlib.sha256()

    with open(path, "rb") as file:
        while True:
            block = file.read(1024 * 1024)

            if not block:
                break

            sha256.update(block)

    return sha256.hexdigest()


def sanitize_filename(filename: str) -> str:
    invalid_chars = '<>:"/\\|?*'

    for char in invalid_chars:
        filename = filename.replace(char, "_")

    return filename.strip()


def save_uploaded_file(uploaded_file) -> Path:
    safe_name = sanitize_filename(uploaded_file.name)
    destination = UPLOADS_DIR / safe_name

    with open(destination, "wb") as file:
        if hasattr(uploaded_file, "chunks"):
            for chunk in uploaded_file.chunks():
                file.write(chunk)
        elif hasattr(uploaded_file, "getbuffer"):
            file.write(uploaded_file.getbuffer())
        else:
            file.write(uploaded_file.read())

    if hasattr(uploaded_file, "seek"):
        try:
            uploaded_file.seek(0)
        except Exception:
            pass

    return destination


def read_text_file(path: Path) -> str:
    return path.read_text(
        encoding="utf-8",
        errors="ignore",
    )


class MarkdownHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip_depth = 0
        self.link_href = ""

    def append_text(self, text: str) -> None:
        if self.skip_depth:
            return

        if text.strip():
            self.parts.append(text)

    def append_break(self) -> None:
        if self.skip_depth:
            return

        if self.parts and not self.parts[-1].endswith("\n"):
            self.parts.append("\n")

    def handle_starttag(
        self,
        tag: str,
        attrs: list[tuple[str, str | None]],
    ) -> None:
        tag = tag.lower()

        if tag in {"script", "style", "noscript"}:
            self.skip_depth += 1
            return

        if tag in {
            "address",
            "article",
            "aside",
            "blockquote",
            "br",
            "div",
            "footer",
            "form",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "header",
            "hr",
            "li",
            "main",
            "nav",
            "p",
            "section",
            "table",
            "tr",
        }:
            self.append_break()

        if tag == "li":
            self.parts.append("- ")

        if tag in {"td", "th"}:
            if self.parts and not self.parts[-1].endswith(("\n", "\t")):
                self.parts.append("\t")

        if tag == "a":
            attrs_dict = dict(attrs)
            self.link_href = attrs_dict.get("href") or ""

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()

        if tag in {"script", "style", "noscript"}:
            self.skip_depth = max(0, self.skip_depth - 1)
            return

        if self.skip_depth:
            return

        if tag == "a" and self.link_href:
            self.parts.append(f" ({self.link_href})")
            self.link_href = ""

        if tag in {
            "address",
            "article",
            "aside",
            "blockquote",
            "div",
            "footer",
            "form",
            "h1",
            "h2",
            "h3",
            "h4",
            "h5",
            "h6",
            "header",
            "li",
            "main",
            "nav",
            "p",
            "section",
            "table",
            "tr",
        }:
            self.append_break()

    def handle_data(self, data: str) -> None:
        self.append_text(data)

    def markdown(self) -> str:
        text = "".join(self.parts)
        text = unescape(text)
        text = re.sub(r"[ \t]+\n", "\n", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = re.sub(r"[ \t]{2,}", " ", text)
        return text.strip()


def read_html_file(path: Path) -> str:
    parser = MarkdownHTMLParser()
    parser.feed(
        path.read_text(
            encoding="utf-8",
            errors="ignore",
        )
    )
    parser.close()
    return parser.markdown()


def read_json_file(path: Path) -> str:
    with open(
        path,
        "r",
        encoding="utf-8",
        errors="ignore",
    ) as file:
        data = json.load(file)

    return (
        "```json\n"
        + json.dumps(
            data,
            ensure_ascii=False,
            indent=2,
        )
        + "\n```"
    )


def read_jsonl_file(path: Path) -> str:
    parts = ["```json"]

    with open(
        path,
        "r",
        encoding="utf-8",
        errors="ignore",
    ) as file:
        for line_number, line in enumerate(file, start=1):
            line = line.strip()

            if not line:
                continue

            try:
                data = json.loads(line)
                parts.append(
                    json.dumps(
                        data,
                        ensure_ascii=False,
                        indent=2,
                    )
                )
            except json.JSONDecodeError:
                parts.append(
                    f"// Linha {line_number} não é JSON válido"
                )
                parts.append(line)

    parts.append("```")

    return "\n\n".join(parts)


def escape_markdown_cell(value: Any) -> str:
    if value is None:
        return ""

    text = str(value)

    text = text.replace("\r\n", " ")
    text = text.replace("\n", " ")
    text = text.replace("\r", " ")
    text = text.replace("|", "\\|")

    return text.strip()


def markdown_table(rows: list[list[Any]]) -> str:
    if not rows:
        return "> Nenhum dado encontrado."

    column_count = max(
        len(row)
        for row in rows
    )

    normalized_rows = []

    for row in rows:
        normalized = list(row)

        while len(normalized) < column_count:
            normalized.append("")

        normalized_rows.append(normalized)

    header = normalized_rows[0]

    parts = [
        "| "
        + " | ".join(
            escape_markdown_cell(value)
            for value in header
        )
        + " |",
        "| "
        + " | ".join(
            ["---"] * column_count
        )
        + " |",
    ]

    for row in normalized_rows[1:]:
        parts.append(
            "| "
            + " | ".join(
                escape_markdown_cell(value)
                for value in row
            )
            + " |"
        )

    return "\n".join(parts)


def read_csv_file(path: Path) -> str:
    rows = []

    with open(
        path,
        "r",
        encoding="utf-8",
        errors="ignore",
        newline="",
    ) as file:
        reader = csv.reader(file)

        for index, row in enumerate(reader):
            rows.append(row)

            if index + 1 >= MAX_CSV_ROWS:
                break

    parts = [
        "## Informações do CSV",
        "",
        f"- Linhas carregadas: {len(rows):,}".replace(
            ",",
            ".",
        ),
    ]

    if rows:
        parts.append(
            f"- Colunas identificadas: "
            f"{max(len(row) for row in rows)}"
        )

    if len(rows) >= MAX_CSV_ROWS:
        parts.append(
            f"- Aviso: leitura limitada às primeiras "
            f"{MAX_CSV_ROWS:,} linhas.".replace(
                ",",
                ".",
            )
        )

    parts.extend(
        [
            "",
            "## Dados",
            "",
            markdown_table(rows),
        ]
    )

    return "\n".join(parts)


def read_docx_file(path: Path) -> str:
    document = Document(path)
    parts = []

    for paragraph in document.paragraphs:
        text = paragraph.text.strip()

        if not text:
            continue

        style_name = (
            paragraph.style.name
            if paragraph.style
            else ""
        )

        if style_name.startswith("Heading"):
            try:
                level = int(
                    style_name.replace(
                        "Heading",
                        "",
                    ).strip()
                )
            except ValueError:
                level = 2

            level = min(max(level, 1), 6)

            parts.append(
                f"{'#' * level} {text}"
            )
        else:
            parts.append(text)

    for table_number, table in enumerate(
        document.tables,
        start=1,
    ):
        rows = []

        for row in table.rows:
            rows.append(
                [
                    cell.text.strip()
                    for cell in row.cells
                ]
            )

        parts.extend(
            [
                "",
                f"### Tabela {table_number}",
                "",
                markdown_table(rows),
            ]
        )

    return "\n\n".join(parts)


def format_excel_value(
    formula_value: Any,
    calculated_value: Any,
) -> str:
    if formula_value is None:
        return ""

    if (
        isinstance(formula_value, str)
        and formula_value.startswith("=")
    ):
        if calculated_value not in {
            None,
            "",
        }:
            return (
                f"{calculated_value} "
                f"(fórmula: {formula_value})"
            )

        return f"Fórmula: {formula_value}"

    return str(formula_value)


def find_effective_excel_range(
    worksheet,
) -> tuple[int, int]:
    max_row = worksheet.max_row or 1
    max_column = worksheet.max_column or 1

    last_nonempty_row = 0
    last_nonempty_column = 0

    for row in worksheet.iter_rows():
        for cell in row:
            if cell.value not in {
                None,
                "",
            }:
                last_nonempty_row = max(
                    last_nonempty_row,
                    cell.row,
                )

                last_nonempty_column = max(
                    last_nonempty_column,
                    cell.column,
                )

    return (
        last_nonempty_row,
        last_nonempty_column,
    )


def extract_excel_comments(
    worksheet,
    max_items: int = 100,
) -> list[str]:
    comments = []

    for row in worksheet.iter_rows():
        for cell in row:
            if cell.comment:
                author = (
                    cell.comment.author
                    or "Autor não informado"
                )

                text = escape_markdown_cell(
                    cell.comment.text
                )

                comments.append(
                    f"- **{cell.coordinate}** - "
                    f"{author}: {text}"
                )

                if len(comments) >= max_items:
                    comments.append(
                        "- Lista de comentários limitada "
                        f"a {max_items} itens."
                    )

                    return comments

    return comments


def extract_excel_hyperlinks(
    worksheet,
    max_items: int = 100,
) -> list[str]:
    hyperlinks = []

    for row in worksheet.iter_rows():
        for cell in row:
            if cell.hyperlink:
                target = (
                    cell.hyperlink.target
                    or cell.hyperlink.location
                    or ""
                )

                hyperlinks.append(
                    f"- **{cell.coordinate}** - "
                    f"{escape_markdown_cell(cell.value)}: "
                    f"{target}"
                )

                if len(hyperlinks) >= max_items:
                    hyperlinks.append(
                        "- Lista de links limitada "
                        f"a {max_items} itens."
                    )

                    return hyperlinks

    return hyperlinks


def extract_excel_data(
    formula_sheet,
    value_sheet,
    effective_rows: int,
    effective_columns: int,
) -> list[list[str]]:
    row_limit = min(
        effective_rows,
        MAX_EXCEL_ROWS,
    )

    column_limit = min(
        effective_columns,
        MAX_EXCEL_COLUMNS,
    )

    rows = []

    for row_number in range(
        1,
        row_limit + 1,
    ):
        current_row = []

        for column_number in range(
            1,
            column_limit + 1,
        ):
            formula_cell = formula_sheet.cell(
                row=row_number,
                column=column_number,
            )

            calculated_cell = value_sheet.cell(
                row=row_number,
                column=column_number,
            )

            current_row.append(
                format_excel_value(
                    formula_cell.value,
                    calculated_cell.value,
                )
            )

        rows.append(current_row)

    return rows


def read_xlsx_file(path: Path) -> str:
    formula_workbook = load_workbook(
        path,
        data_only=False,
        read_only=False,
    )

    value_workbook = load_workbook(
        path,
        data_only=True,
        read_only=False,
    )

    parts = [
        "# Estrutura da planilha",
        "",
        f"- Arquivo: {path.name}",
        f"- Quantidade de abas: "
        f"{len(formula_workbook.sheetnames)}",
        "- Abas: "
        + ", ".join(
            formula_workbook.sheetnames
        ),
    ]

    for sheet_name in formula_workbook.sheetnames:
        formula_sheet = formula_workbook[
            sheet_name
        ]

        value_sheet = value_workbook[
            sheet_name
        ]

        (
            effective_rows,
            effective_columns,
        ) = find_effective_excel_range(
            formula_sheet
        )

        visibility = (
            "visível"
            if formula_sheet.sheet_state == "visible"
            else formula_sheet.sheet_state
        )

        parts.extend(
            [
                "",
                "---",
                "",
                f"# Aba: {sheet_name}",
                "",
                "## Informações da aba",
                "",
                f"- Estado: {visibility}",
                f"- Linhas com conteúdo: "
                f"{effective_rows:,}".replace(
                    ",",
                    ".",
                ),
                f"- Colunas com conteúdo: "
                f"{effective_columns:,}".replace(
                    ",",
                    ".",
                ),
            ]
        )

        if formula_sheet.auto_filter.ref:
            parts.append(
                "- Filtro automático: "
                f"{formula_sheet.auto_filter.ref}"
            )

        if formula_sheet.freeze_panes:
            parts.append(
                "- Painéis congelados em: "
                f"{formula_sheet.freeze_panes}"
            )

        merged_ranges = [
            str(cell_range)
            for cell_range
            in formula_sheet.merged_cells.ranges
        ]

        if merged_ranges:
            parts.extend(
                [
                    "",
                    "## Células mescladas",
                    "",
                    ", ".join(merged_ranges[:100]),
                ]
            )

            if len(merged_ranges) > 100:
                parts.append(
                    "\n> Lista limitada às primeiras "
                    "100 áreas mescladas."
                )

        table_names = list(
            formula_sheet.tables.keys()
        )

        if table_names:
            parts.extend(
                [
                    "",
                    "## Tabelas estruturadas do Excel",
                    "",
                ]
            )

            for table_name in table_names:
                table = formula_sheet.tables[
                    table_name
                ]

                parts.append(
                    f"- **{table_name}**: "
                    f"{table.ref}"
                )

        comments = extract_excel_comments(
            formula_sheet
        )

        if comments:
            parts.extend(
                [
                    "",
                    "## Comentários",
                    "",
                    *comments,
                ]
            )

        hyperlinks = extract_excel_hyperlinks(
            formula_sheet
        )

        if hyperlinks:
            parts.extend(
                [
                    "",
                    "## Links",
                    "",
                    *hyperlinks,
                ]
            )

        if (
            effective_rows == 0
            or effective_columns == 0
        ):
            parts.extend(
                [
                    "",
                    "## Dados",
                    "",
                    "> A aba não contém dados.",
                ]
            )

            continue

        rows = extract_excel_data(
            formula_sheet=formula_sheet,
            value_sheet=value_sheet,
            effective_rows=effective_rows,
            effective_columns=effective_columns,
        )

        parts.extend(
            [
                "",
                "## Dados da aba",
                "",
                markdown_table(rows),
            ]
        )

        if effective_rows > MAX_EXCEL_ROWS:
            parts.append(
                "\n> Aviso: esta aba possui "
                f"{effective_rows:,} linhas, mas somente "
                f"as primeiras {MAX_EXCEL_ROWS:,} foram "
                "incluídas no contexto.".replace(
                    ",",
                    ".",
                )
            )

        if effective_columns > MAX_EXCEL_COLUMNS:
            parts.append(
                "\n> Aviso: esta aba possui "
                f"{effective_columns:,} colunas, mas somente "
                f"as primeiras {MAX_EXCEL_COLUMNS:,} foram "
                "incluídas no contexto.".replace(
                    ",",
                    ".",
                )
            )

    formula_workbook.close()
    value_workbook.close()

    return "\n".join(parts)


def read_legacy_xls_file(path: Path) -> str:
    workbook = pd.ExcelFile(path)
    parts = [
        "# Estrutura da planilha",
        "",
        f"- Arquivo: {path.name}",
        f"- Quantidade de abas: "
        f"{len(workbook.sheet_names)}",
        "- Abas: "
        + ", ".join(workbook.sheet_names),
    ]

    for sheet_name in workbook.sheet_names:
        dataframe = pd.read_excel(
            path,
            sheet_name=sheet_name,
            header=None,
        )

        total_rows = len(dataframe)
        total_columns = len(
            dataframe.columns
        )

        dataframe = dataframe.iloc[
            :MAX_EXCEL_ROWS,
            :MAX_EXCEL_COLUMNS,
        ].fillna("")

        rows = dataframe.values.tolist()

        parts.extend(
            [
                "",
                "---",
                "",
                f"# Aba: {sheet_name}",
                "",
                "## Informações da aba",
                "",
                f"- Linhas: {total_rows:,}".replace(
                    ",",
                    ".",
                ),
                f"- Colunas: {total_columns:,}".replace(
                    ",",
                    ".",
                ),
                "",
                "## Dados da aba",
                "",
                markdown_table(rows),
            ]
        )

        if total_rows > MAX_EXCEL_ROWS:
            parts.append(
                f"\n> Leitura limitada às primeiras "
                f"{MAX_EXCEL_ROWS:,} linhas.".replace(
                    ",",
                    ".",
                )
            )

    return "\n".join(parts)


def read_excel_file(path: Path) -> str:
    if path.suffix.lower() == ".xlsx":
        return read_xlsx_file(path)

    return read_legacy_xls_file(path)


def read_pptx_file(path: Path) -> str:
    presentation = Presentation(path)
    parts = []

    for slide_number, slide in enumerate(
        presentation.slides,
        start=1,
    ):
        parts.append(
            f"\n## Slide {slide_number}\n"
        )

        slide_texts = []

        for shape in slide.shapes:
            if hasattr(shape, "text"):
                text = shape.text.strip()

                if text:
                    slide_texts.append(text)

        if slide_texts:
            parts.extend(slide_texts)
        else:
            parts.append(
                "> Nenhum texto extraível neste slide."
            )

    return "\n\n".join(parts)


def run_ocr_on_image(
    image: Image.Image,
) -> str:
    configure_tesseract()

    language = select_ocr_language()

    text = pytesseract.image_to_string(
        image,
        lang=language,
        config="--psm 3",
    )

    return text.strip()


def read_image_file(path: Path) -> str:
    if should_try_mistral_ocr():
        try:
            set_last_extraction_details(path, "mistral", "OCR remoto Mistral")
            return read_image_file_with_mistral(path)
        except Exception as error:
            local_text = read_image_file_local(path)
            set_last_extraction_details(
                path,
                "fallback_local",
                f"Falha no Mistral OCR; fallback local com Tesseract. Detalhe: {error}",
            )
            return "\n\n".join(
                [
                    f"> Aviso: falha ao usar o Mistral OCR ({error}). Foi aplicado fallback local com Tesseract.",
                    local_text,
                ]
            )

    set_last_extraction_details(path, "tesseract", "OCR local com Tesseract")
    return read_image_file_local(path)


def read_image_file_local(path: Path) -> str:
    with Image.open(path) as image:
        image = image.convert("RGB")
        text = run_ocr_on_image(image)

    if not text:
        return (
            "> O OCR não identificou texto "
            "na imagem."
        )

    return text


def find_archive_extractor() -> tuple[str, str]:
    configured_path = (
        os.getenv("ARCHIVE_EXTRACTOR_PATH")
        or os.getenv("SEVEN_ZIP_PATH")
        or os.getenv("ZIP_7Z_PATH")
        or os.getenv("WINRAR_PATH")
        or os.getenv("UNRAR_PATH")
    )

    def detect_extractor_type(candidate: Path) -> str | None:
        name = candidate.name.lower()

        if name in {"7z.exe", "7za.exe", "7zr.exe", "7z", "7za", "7zr"}:
            return "7zip"

        if name in {"winrar.exe", "rar.exe", "unrar.exe", "winrar", "rar", "unrar"}:
            return "winrar"

        return None

    if configured_path:
        configured = Path(configured_path)

        if configured.is_dir():
            for executable_name in ("7z.exe", "7za.exe", "7zr.exe"):
                candidate = configured / executable_name

                if candidate.exists():
                    return ("7zip", str(candidate))

            for executable_name in (
                "WinRAR.exe",
                "Rar.exe",
                "UnRAR.exe",
                "winrar.exe",
                "rar.exe",
                "unrar.exe",
            ):
                candidate = configured / executable_name

                if candidate.exists():
                    return ("winrar", str(candidate))
        elif configured.exists():
            extractor_type = detect_extractor_type(configured)

            if extractor_type:
                return (extractor_type, str(configured))

    for command in ("7z", "7za", "7zr"):
        executable = shutil.which(command)

        if executable:
            return ("7zip", executable)

    for command in ("winrar", "rar", "unrar"):
        executable = shutil.which(command)

        if executable:
            return ("winrar", executable)

    candidates = [
        Path("C:/Program Files/7-Zip"),
        Path("C:/Program Files (x86)/7-Zip"),
        Path("C:/Program Files/WinRAR"),
        Path("C:/Program Files (x86)/WinRAR"),
    ]

    for candidate_dir in candidates:
        for executable_name in ("7z.exe", "7za.exe", "7zr.exe"):
            candidate = candidate_dir / executable_name

            if candidate.exists():
                return ("7zip", str(candidate))

        for executable_name in ("WinRAR.exe", "Rar.exe", "UnRAR.exe"):
            candidate = candidate_dir / executable_name

            if candidate.exists():
                return ("winrar", str(candidate))

    raise FileNotFoundError(
        "Nenhum extrator compativel foi encontrado. Instale 7-Zip ou WinRAR, "
        "adicione o executavel ao PATH ou configure ARCHIVE_EXTRACTOR_PATH, "
        "SEVEN_ZIP_PATH, WINRAR_PATH ou UNRAR_PATH com o caminho do executavel."
    )


def create_archive_extract_dir(path: Path) -> Path:
    archive_hash = calculate_file_hash(path)
    extract_dir = CACHE_DIR / "archives" / f"{archive_hash}_{path.stem}"

    if extract_dir.exists():
        return extract_dir

    extract_dir.mkdir(
        parents=True,
        exist_ok=True,
    )
    return extract_dir


def extract_zip_archive(path: Path, extract_dir: Path) -> None:
    with zipfile.ZipFile(path) as archive_file:
        archive_file.extractall(extract_dir)


def extract_7z_archive(path: Path, extract_dir: Path) -> None:
    try:
        with py7zr.SevenZipFile(path, mode="r") as archive_file:
            archive_file.extractall(path=extract_dir)
    except (py7zr.exceptions.ArchiveError, OSError):
        extract_with_external_extractor(path, extract_dir)


def prepare_rarfile_tool() -> None:
    rarfile.BSDTAR_TOOL = "tar"
    rarfile.tool_setup(force=True)


def extract_rar_archive(path: Path, extract_dir: Path) -> None:
    try:
        prepare_rarfile_tool()
        with rarfile.RarFile(path) as archive_file:
            archive_file.extractall(path=extract_dir)
    except (rarfile.Error, OSError):
        extract_with_external_extractor(path, extract_dir)


def extract_with_external_extractor(path: Path, extract_dir: Path) -> None:
    extractor_type, executable = find_archive_extractor()

    if extractor_type == "7zip":
        command = [
            executable,
            "x",
            str(path),
            f"-o{extract_dir}",
            "-y",
            "-bd",
        ]
        tool_name = "7-Zip"
    else:
        command = [
            executable,
            "x",
            "-ibck",
            "-y",
            "-o+",
            str(path),
            f"{extract_dir}{os.sep}",
        ]
        tool_name = "WinRAR"

    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="ignore",
        timeout=300,
        check=False,
    )

    if result.returncode != 0:
        raise RuntimeError(
            f"Nao foi possivel extrair o arquivo compactado com {tool_name}: "
            f"{result.stderr or result.stdout}"
        )


def extract_archive(path: Path) -> Path:
    extract_dir = create_archive_extract_dir(path)

    try:
        if path.suffix.lower() == ".zip":
            extract_zip_archive(path, extract_dir)
        elif path.suffix.lower() == ".7z":
            extract_7z_archive(path, extract_dir)
        elif path.suffix.lower() == ".rar":
            extract_rar_archive(path, extract_dir)
        else:
            extract_with_external_extractor(path, extract_dir)
    except (
        zipfile.BadZipFile,
        py7zr.exceptions.Bad7zFile,
        py7zr.exceptions.CrcError,
        rarfile.Error,
        OSError,
        RuntimeError,
    ) as exc:
        shutil.rmtree(
            extract_dir,
            ignore_errors=True,
        )
        raise RuntimeError(
            "Nao foi possivel extrair o arquivo compactado: "
            f"{exc}"
        ) from exc

    return extract_dir


def read_archive_file(path: Path) -> str:
    extract_dir = extract_archive(path)
    extracted_files = [
        item
        for item in sorted(extract_dir.rglob("*"))
        if item.is_file()
    ]

    parts = [
        "# Arquivo compactado",
        "",
        f"- Arquivo: {path.name}",
        f"- Itens extraidos: {len(extracted_files)}",
    ]

    supported_files = [
        item
        for item in extracted_files
        if item.suffix.lower() in SUPPORTED_IN_ARCHIVE_EXTENSIONS
    ]
    ignored_files = [
        item
        for item in extracted_files
        if item.suffix.lower() not in SUPPORTED_IN_ARCHIVE_EXTENSIONS
    ]

    if len(supported_files) > MAX_ARCHIVE_FILES:
        parts.append(
            f"- Aviso: leitura limitada aos primeiros {MAX_ARCHIVE_FILES} "
            "arquivos internos suportados."
        )
        supported_files = supported_files[:MAX_ARCHIVE_FILES]

    if ignored_files:
        parts.extend(
            [
                "",
                "## Arquivos internos ignorados",
                "",
            ]
        )
        for item in ignored_files[:100]:
            parts.append(
                f"- {item.relative_to(extract_dir)}"
            )

        if len(ignored_files) > 100:
            parts.append(
                f"- ... mais {len(ignored_files) - 100} arquivo(s)."
            )

    if not supported_files:
        parts.extend(
            [
                "",
                "> Nenhum arquivo interno suportado foi encontrado.",
            ]
        )
        return "\n".join(parts)

    parts.extend(
        [
            "",
            "## Conteudo dos arquivos internos",
        ]
    )

    for index, item in enumerate(
        supported_files,
        start=1,
    ):
        relative_name = item.relative_to(extract_dir)
        parts.extend(
            [
                "",
                "---",
                "",
                f"# Arquivo interno {index}: {relative_name}",
                "",
            ]
        )

        try:
            parts.append(
                convert_file_to_markdown(item)
            )
        except Exception as error:
            parts.append(
                f"> Nao foi possivel ler este arquivo interno: {error}"
            )

    return "\n".join(parts)


def page_to_image(page):
    import pymupdf as fitz

    matrix = fitz.Matrix(2.5, 2.5)

    pixmap = page.get_pixmap(
        matrix=matrix,
        alpha=False,
    )

    return Image.frombytes(
        "RGB",
        [pixmap.width, pixmap.height],
        pixmap.samples,
    )


def read_pdf_file(path: Path) -> str:
    if should_try_mistral_ocr():
        try:
            set_last_extraction_details(path, "mistral", "OCR remoto Mistral")
            return read_pdf_file_with_mistral(path)
        except Exception as error:
            local_text = read_pdf_file_local(path)
            set_last_extraction_details(
                path,
                "fallback_local",
                f"Falha no Mistral OCR; fallback local com PyMuPDF/Tesseract. Detalhe: {error}",
            )
            return "\n\n".join(
                [
                    f"> Aviso: falha ao usar o Mistral OCR ({error}). Foi aplicado fallback local com PyMuPDF/Tesseract.",
                    local_text,
                ]
            )

    set_last_extraction_details(path, "pymupdf_tesseract", "Extração local com PyMuPDF/Tesseract")
    return read_pdf_file_local(path)


def read_pdf_file_local(path: Path) -> str:
    import pymupdf as fitz

    parts = []

    with fitz.open(path) as document:
        total_pages = len(document)

        for page_number, page in enumerate(
            document,
            start=1,
        ):
            text = page.get_text(
                "text"
            ).strip()

            extraction_method = (
                "texto nativo"
            )

            if len(text) < 40:
                image = page_to_image(page)

                ocr_text = run_ocr_on_image(
                    image
                )

                if ocr_text:
                    text = ocr_text
                    extraction_method = (
                        "OCR Tesseract"
                    )
                else:
                    extraction_method = (
                        "sem texto identificado"
                    )

            parts.extend(
                [
                    "",
                    f"## Página {page_number} "
                    f"de {total_pages}",
                    "",
                    f"*Extração: "
                    f"{extraction_method}*",
                    "",
                    text
                    if text
                    else (
                        "> Nenhum texto identificado "
                        "nesta página."
                    ),
                ]
            )

    return "\n".join(parts)


def convert_file_to_markdown(
    path: Path,
) -> str:
    extension = path.suffix.lower()

    set_last_extraction_details(path, "nativo", "Extração nativa")

    if extension == ".json":
        content = read_json_file(path)

    elif extension == ".jsonl":
        content = read_jsonl_file(path)

    elif extension in TEXT_EXTENSIONS:
        content = read_text_file(path)

    elif extension in HTML_EXTENSIONS:
        content = read_html_file(path)

    elif extension == ".csv":
        content = read_csv_file(path)

    elif extension == ".docx":
        content = read_docx_file(path)

    elif extension in {
        ".xlsx",
        ".xls",
    }:
        content = read_excel_file(path)

    elif extension == ".pptx":
        content = read_pptx_file(path)

    elif extension == ".pdf":
        content = read_pdf_file(path)

    elif extension in IMAGE_EXTENSIONS:
        content = read_image_file(path)

    elif extension in ARCHIVE_EXTENSIONS:
        content = read_archive_file(path)

    else:
        raise ValueError(
            "Tipo de arquivo não suportado: "
            f"{extension}"
        )

    return f"""# Documento anexado

**Nome do arquivo:** {path.name}

**Tipo:** {extension}

---

# Conteúdo extraído

{content}
"""


def get_or_create_markdown(
    path: Path,
) -> tuple[str, Path, bool, dict[str, str]]:
    file_hash = calculate_file_hash(path)

    cache_path = (
        CACHE_DIR
        / f"{file_hash}_{path.stem}.md"
    )

    if cache_path.exists():
        markdown = cache_path.read_text(
            encoding="utf-8",
            errors="ignore",
        )
        metadata = load_markdown_metadata(cache_path)

        if should_refresh_legacy_cache(path, metadata):
            markdown = convert_file_to_markdown(path)
            metadata = get_last_extraction_details(path) or {
                "backend": "desconhecido",
                "note": "Backend de extração não informado.",
            }
            cache_path.write_text(
                markdown,
                encoding="utf-8",
            )
            save_markdown_metadata(cache_path, metadata)
            return (
                markdown,
                cache_path,
                False,
                metadata,
            )

        return (
            markdown,
            cache_path,
            True,
            metadata,
        )

    markdown = convert_file_to_markdown(
        path
    )
    metadata = get_last_extraction_details(path) or {
        "backend": "desconhecido",
        "note": "Backend de extração não informado.",
    }

    cache_path.write_text(
        markdown,
        encoding="utf-8",
    )
    save_markdown_metadata(cache_path, metadata)

    return (
        markdown,
        cache_path,
        False,
        metadata,
    )


def load_markdown_document(
    markdown_path: str,
) -> str:
    path = Path(markdown_path)

    if not path.exists():
        raise FileNotFoundError(
            f"Markdown não encontrado: "
            f"{path}"
        )

    return path.read_text(
        encoding="utf-8",
        errors="ignore",
    )


def estimate_tokens(text: str) -> int:
    if not text:
        return 0

    try:
        return len(TOKEN_ENCODING.encode(text, disallowed_special=()))
    except Exception:
        pass

    return max(
        1,
        len(text) // 3,
    )
