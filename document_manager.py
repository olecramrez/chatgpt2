import csv
import hashlib
import json
import os
from pathlib import Path
from typing import Any

import pandas as pd
import pytesseract
from PIL import Image
from docx import Document
from openpyxl import load_workbook
from pptx import Presentation

from config import (
    UPLOADS_DIR,
    CACHE_DIR,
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

IMAGE_EXTENSIONS = {
    ".png",
    ".jpg",
    ".jpeg",
    ".bmp",
    ".tif",
    ".tiff",
    ".webp",
}

# Limites para evitar Markdown excessivamente grande.
MAX_EXCEL_ROWS = 5_000
MAX_EXCEL_COLUMNS = 100
MAX_CSV_ROWS = 5_000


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
        file.write(uploaded_file.getbuffer())

    return destination


def read_text_file(path: Path) -> str:
    return path.read_text(
        encoding="utf-8",
        errors="ignore",
    )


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
    with Image.open(path) as image:
        image = image.convert("RGB")
        text = run_ocr_on_image(image)

    if not text:
        return (
            "> O OCR não identificou texto "
            "na imagem."
        )

    return text


def page_to_image(page):
    import fitz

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
    import fitz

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

    if extension == ".json":
        content = read_json_file(path)

    elif extension == ".jsonl":
        content = read_jsonl_file(path)

    elif extension in TEXT_EXTENSIONS:
        content = read_text_file(path)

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
) -> tuple[str, Path, bool]:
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

        return (
            markdown,
            cache_path,
            True,
        )

    markdown = convert_file_to_markdown(
        path
    )

    cache_path.write_text(
        markdown,
        encoding="utf-8",
    )

    return (
        markdown,
        cache_path,
        False,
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

    return max(
        1,
        len(text) // 3,
    )
