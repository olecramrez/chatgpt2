import csv
from html import escape as html_escape
import io
import re
import textwrap

import pymupdf as fitz
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches as DocxInches
from docx.shared import Pt as DocxPt
from docx.shared import RGBColor
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.table import Table, TableStyleInfo
from openpyxl.utils import get_column_letter
from pptx import Presentation
from pptx.util import Inches, Pt


EXPORT_FORMATS = [
    {
        "label": "DOCX",
        "extension": "docx",
        "mime": (
            "application/vnd.openxmlformats-officedocument."
            "wordprocessingml.document"
        ),
    },
    {
        "label": "PDF",
        "extension": "pdf",
        "mime": "application/pdf",
    },
    {
        "label": "XLSX",
        "extension": "xlsx",
        "mime": (
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        ),
    },
    {
        "label": "PPTX",
        "extension": "pptx",
        "mime": (
            "application/vnd.openxmlformats-officedocument."
            "presentationml.presentation"
        ),
    },
    {
        "label": "MD",
        "extension": "md",
        "mime": "text/markdown",
    },
    {
        "label": "HTML",
        "extension": "html",
        "mime": "text/html",
    },
    {
        "label": "TXT",
        "extension": "txt",
        "mime": "text/plain",
    },
    {
        "label": "CSV",
        "extension": "csv",
        "mime": "text/csv",
    },
]


def sanitize_filename(title: str) -> str:
    title = re.sub(
        r'[<>:"/\\|?*]',
        "_",
        title or "",
    ).strip()

    return title or "resposta"


def markdown_to_plain_text(markdown: str) -> str:
    text = markdown or ""

    text = re.sub(
        r"```(?:\w+)?\n([\s\S]*?)```",
        r"\1",
        text,
    )

    text = re.sub(
        r"^\s{0,3}#{1,6}\s+",
        "",
        text,
        flags=re.MULTILINE,
    )

    text = re.sub(
        r"\*\*(.*?)\*\*",
        r"\1",
        text,
    )

    text = re.sub(
        r"\*(.*?)\*",
        r"\1",
        text,
    )

    text = text.replace("**", "")
    text = text.replace("__", "")
    text = text.replace("`", "")

    return text.strip()


def clean_markdown_cell(value: str) -> str:
    text = markdown_to_plain_text(value or "")

    text = re.sub(
        r"^\s*[-*]\s+",
        "",
        text,
    )

    text = text.replace("<br>", "\n")
    text = text.replace("<br/>", "\n")
    text = text.replace("<br />", "\n")

    return text.strip()


def split_markdown_row(line: str) -> list[str]:
    line = line.strip()

    if line.startswith("|"):
        line = line[1:]

    if line.endswith("|"):
        line = line[:-1]

    cells = []
    current = []
    escaped = False

    for char in line:
        if escaped:
            current.append(char)
            escaped = False
            continue

        if char == "\\":
            escaped = True
            continue

        if char == "|":
            cells.append(
                "".join(current).strip()
            )
            current = []
            continue

        current.append(char)

    cells.append(
        "".join(current).strip()
    )

    return cells


def is_markdown_separator(line: str) -> bool:
    cells = split_markdown_row(line)

    return bool(cells) and all(
        re.fullmatch(r":?-{3,}:?", cell.strip())
        for cell in cells
        if cell.strip()
    )


def extract_markdown_tables(
    markdown: str,
) -> tuple[list[list[list[str]]], str]:
    lines = (markdown or "").splitlines()
    tables = []
    remaining_lines = []
    index = 0

    while index < len(lines):
        line = lines[index]

        if (
            "|" in line
            and index + 1 < len(lines)
            and is_markdown_separator(lines[index + 1])
        ):
            table_lines = [line]
            index += 2

            while (
                index < len(lines)
                and "|" in lines[index]
                and lines[index].strip()
            ):
                table_lines.append(lines[index])
                index += 1

            tables.append(
                [
                    split_markdown_row(table_line)
                    for table_line in table_lines
                ]
            )
            continue

        remaining_lines.append(line)
        index += 1

    return tables, "\n".join(remaining_lines).strip()


def parse_markdown_blocks(
    markdown: str,
) -> list[dict]:
    lines = (markdown or "").splitlines()
    blocks = []
    paragraph_lines = []
    index = 0

    def flush_paragraph() -> None:
        if not paragraph_lines:
            return

        text = " ".join(
            line.strip()
            for line in paragraph_lines
            if line.strip()
        ).strip()

        if text:
            blocks.append(
                {
                    "type": "paragraph",
                    "text": text,
                }
            )

        paragraph_lines.clear()

    while index < len(lines):
        line = lines[index]
        clean_line = line.strip()

        if not clean_line:
            flush_paragraph()
            index += 1
            continue

        if (
            "|" in line
            and index + 1 < len(lines)
            and is_markdown_separator(lines[index + 1])
        ):
            flush_paragraph()
            table_lines = [line]
            index += 2

            while (
                index < len(lines)
                and "|" in lines[index]
                and lines[index].strip()
            ):
                table_lines.append(lines[index])
                index += 1

            blocks.append(
                {
                    "type": "table",
                    "rows": [
                        split_markdown_row(table_line)
                        for table_line in table_lines
                    ],
                }
            )
            continue

        heading = re.match(
            r"^(#{1,6})\s+(.+)$",
            clean_line,
        )

        if heading:
            flush_paragraph()
            blocks.append(
                {
                    "type": "heading",
                    "level": len(heading.group(1)),
                    "text": heading.group(2).strip(),
                }
            )
            index += 1
            continue

        bullet = re.match(
            r"^[-*]\s+(.+)$",
            clean_line,
        )

        if bullet:
            flush_paragraph()
            blocks.append(
                {
                    "type": "bullet",
                    "text": bullet.group(1).strip(),
                }
            )
            index += 1
            continue

        numbered = re.match(
            r"^\d+[.)]\s+(.+)$",
            clean_line,
        )

        if numbered:
            flush_paragraph()
            blocks.append(
                {
                    "type": "numbered",
                    "text": numbered.group(1).strip(),
                }
            )
            index += 1
            continue

        paragraph_lines.append(line)
        index += 1

    flush_paragraph()

    return blocks


def markdown_inline_parts(text: str) -> list[tuple[str, dict]]:
    pattern = re.compile(
        r"(\*\*.+?\*\*|`.+?`|\*[^*]+?\*)"
    )
    parts = []
    position = 0

    for match in pattern.finditer(text or ""):
        if match.start() > position:
            parts.append(
                (
                    text[position:match.start()],
                    {},
                )
            )

        token = match.group(0)
        style = {}

        if token.startswith("**"):
            token = token[2:-2]
            style["bold"] = True
        elif token.startswith("`"):
            token = token[1:-1]
            style["code"] = True
        elif token.startswith("*"):
            token = token[1:-1]
            style["italic"] = True

        parts.append((token, style))
        position = match.end()

    if position < len(text or ""):
        parts.append((text[position:], {}))

    return parts


def add_docx_markdown_text(
    paragraph,
    text: str,
) -> None:
    for value, style in markdown_inline_parts(text):
        run = paragraph.add_run(value)
        run.bold = style.get("bold", False)
        run.italic = style.get("italic", False)

        if style.get("code"):
            run.font.name = "Consolas"
            run.font.size = DocxPt(9)
            run.font.color.rgb = RGBColor(64, 64, 64)


def set_docx_cell_shading(cell, fill: str) -> None:
    cell_properties = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:fill"), fill)
    cell_properties.append(shading)


def set_docx_cell_borders(cell, color: str = "D0D5DD") -> None:
    cell_properties = cell._tc.get_or_add_tcPr()
    borders = cell_properties.first_child_found_in(
        "w:tcBorders"
    )

    if borders is None:
        borders = OxmlElement("w:tcBorders")
        cell_properties.append(borders)

    for edge in ("top", "left", "bottom", "right"):
        tag = f"w:{edge}"
        element = borders.find(qn(tag))

        if element is None:
            element = OxmlElement(tag)
            borders.append(element)

        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "6")
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), color)


def add_docx_table(
    document: Document,
    rows: list[list[str]],
) -> None:
    if not rows:
        return

    column_count = max(
        len(row)
        for row in rows
    )

    table = document.add_table(
        rows=len(rows),
        cols=column_count,
    )
    table.style = "Table Grid"
    table.autofit = True

    for row_index, row in enumerate(rows):
        for column_index in range(column_count):
            value = (
                row[column_index]
                if column_index < len(row)
                else ""
            )
            table.cell(
                row_index,
                column_index,
            ).text = clean_markdown_cell(value)

            cell = table.cell(
                row_index,
                column_index,
            )

            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.space_after = DocxPt(0)
                paragraph.paragraph_format.space_before = DocxPt(0)

                for run in paragraph.runs:
                    run.font.size = DocxPt(9)

            set_docx_cell_borders(cell)

            if row_index == 0:
                set_docx_cell_shading(cell, "F1F4F9")

                for paragraph in cell.paragraphs:
                    for run in paragraph.runs:
                        run.bold = True
                        run.font.color.rgb = RGBColor(31, 41, 55)


def export_docx(
    markdown: str,
    title: str,
) -> bytes:
    document = Document()
    section = document.sections[0]
    section.top_margin = DocxInches(0.7)
    section.bottom_margin = DocxInches(0.7)
    section.left_margin = DocxInches(0.7)
    section.right_margin = DocxInches(0.7)

    styles = document.styles
    styles["Normal"].font.name = "Aptos"
    styles["Normal"].font.size = DocxPt(10)

    heading = document.add_heading(
        title or "Resposta",
        level=1,
    )
    heading.alignment = WD_ALIGN_PARAGRAPH.LEFT

    for block in parse_markdown_blocks(
        markdown
    ):
        if block["type"] == "heading":
            level = min(
                block["level"] + 1,
                6,
            )
            document.add_heading(
                markdown_to_plain_text(block["text"]),
                level=level,
            )
            continue

        if block["type"] == "bullet":
            paragraph = document.add_paragraph(
                style="List Bullet",
            )
            add_docx_markdown_text(
                paragraph,
                block["text"],
            )
            continue

        if block["type"] == "numbered":
            paragraph = document.add_paragraph(
                style="List Number",
            )
            add_docx_markdown_text(
                paragraph,
                block["text"],
            )
            continue

        if block["type"] == "table":
            add_docx_table(
                document,
                block["rows"],
            )
            document.add_paragraph()
            continue

        paragraph = document.add_paragraph()
        paragraph.paragraph_format.space_after = DocxPt(6)
        add_docx_markdown_text(
            paragraph,
            block["text"],
        )

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def export_pdf(
    markdown: str,
    title: str,
) -> bytes:
    pdf = fitz.open()
    page_width = 595
    page_height = 842
    margin = 48
    content_width = page_width - (margin * 2)
    y = margin

    def add_page() -> fitz.Page:
        return pdf.new_page(
            width=page_width,
            height=page_height,
        )

    def ensure_space(
        page: fitz.Page,
        current_y: float,
        required_height: float,
    ) -> tuple[fitz.Page, float]:
        if current_y + required_height <= page_height - margin:
            return page, current_y

        return add_page(), margin

    def wrap_text(
        text: str,
        width: float,
        fontsize: float,
    ) -> list[str]:
        chars_per_line = max(
            18,
            int(width / (fontsize * 0.48)),
        )
        lines = []

        for raw_line in markdown_to_plain_text(text).splitlines() or [""]:
            lines.extend(
                textwrap.wrap(
                    raw_line,
                    width=chars_per_line,
                    replace_whitespace=False,
                    drop_whitespace=True,
                )
                or [""]
            )

        return lines

    def add_text_block(
        page: fitz.Page,
        current_y: float,
        text: str,
        *,
        fontsize: float = 10,
        fontname: str = "helv",
        indent: float = 0,
        prefix: str = "",
        spacing_after: float = 8,
    ) -> tuple[fitz.Page, float]:
        available_width = content_width - indent
        lines = wrap_text(
            f"{prefix}{text}",
            available_width,
            fontsize,
        )
        line_height = fontsize * 1.35
        required_height = max(line_height, len(lines) * line_height)

        page, current_y = ensure_space(
            page,
            current_y,
            required_height,
        )

        text_y = current_y + fontsize
        for line in lines:
            page.insert_text(
                (margin + indent, text_y),
                line,
                fontsize=fontsize,
                fontname=fontname,
                color=(0.12, 0.16, 0.22),
            )
            text_y += line_height

        return page, current_y + required_height + spacing_after

    def add_table(
        page: fitz.Page,
        current_y: float,
        rows: list[list[str]],
    ) -> tuple[fitz.Page, float]:
        if not rows:
            return page, current_y

        column_count = max(len(row) for row in rows)
        column_width = content_width / column_count
        padding = 5
        fontsize = 8
        line_height = fontsize * 1.35

        for row_index, row in enumerate(rows):
            normalized_row = list(row)

            while len(normalized_row) < column_count:
                normalized_row.append("")

            wrapped_cells = [
                wrap_text(
                    cell,
                    column_width - (padding * 2),
                    fontsize,
                )
                for cell in normalized_row
            ]
            row_height = max(
                22,
                max(len(lines) for lines in wrapped_cells) * line_height
                + (padding * 2),
            )

            page, current_y = ensure_space(
                page,
                current_y,
                row_height,
            )

            for column_index, lines in enumerate(wrapped_cells):
                x0 = margin + (column_index * column_width)
                x1 = x0 + column_width
                rect = fitz.Rect(
                    x0,
                    current_y,
                    x1,
                    current_y + row_height,
                )

                if row_index == 0:
                    page.draw_rect(
                        rect,
                        color=(0.82, 0.84, 0.87),
                        fill=(0.95, 0.96, 0.98),
                        width=0.5,
                    )
                    fontname = "hebo"
                else:
                    page.draw_rect(
                        rect,
                        color=(0.82, 0.84, 0.87),
                        width=0.5,
                    )
                    fontname = "helv"

                text_y = current_y + padding + fontsize
                for line in lines:
                    if text_y > current_y + row_height - padding:
                        break

                    page.insert_text(
                        (x0 + padding, text_y),
                        line,
                        fontsize=fontsize,
                        fontname=fontname,
                        color=(0.12, 0.16, 0.22),
                    )
                    text_y += line_height

            current_y += row_height

        return page, current_y + 12

    page = add_page()
    page, y = add_text_block(
        page,
        y,
        title or "Resposta",
        fontsize=16,
        fontname="hebo",
        spacing_after=16,
    )

    for block in parse_markdown_blocks(markdown):
        if block["type"] == "heading":
            level = min(max(block["level"], 1), 6)
            fontsize = max(10, 15 - level)
            page, y = add_text_block(
                page,
                y,
                block["text"],
                fontsize=fontsize,
                fontname="hebo",
                spacing_after=8,
            )
            continue

        if block["type"] == "bullet":
            page, y = add_text_block(
                page,
                y,
                block["text"],
                prefix="- ",
                indent=10,
                spacing_after=4,
            )
            continue

        if block["type"] == "numbered":
            page, y = add_text_block(
                page,
                y,
                block["text"],
                prefix="1. ",
                indent=10,
                spacing_after=4,
            )
            continue

        if block["type"] == "table":
            page, y = add_table(
                page,
                y,
                block["rows"],
            )
            continue

        page, y = add_text_block(
            page,
            y,
            block["text"],
        )

    return pdf.tobytes()


def safe_sheet_title(title: str) -> str:
    title = re.sub(
        r"[\[\]:*?/\\]",
        "_",
        title or "Tabela",
    )[:31]

    return title or "Tabela"


def style_xlsx_table(
    sheet,
    start_row: int,
    start_column: int,
    rows: list[list[str]],
    table_name: str,
) -> None:
    if not rows:
        return

    header_fill = PatternFill(
        "solid",
        fgColor="F1F4F9",
    )
    header_font = Font(
        bold=True,
        color="1F2937",
    )
    wrap_alignment = Alignment(
        vertical="top",
        wrap_text=True,
    )
    grid_side = Side(
        style="thin",
        color="D0D5DD",
    )
    grid_border = Border(
        left=grid_side,
        right=grid_side,
        top=grid_side,
        bottom=grid_side,
    )

    column_widths = {}
    row_heights = {}

    for row_offset, row in enumerate(rows):
        for column_offset, value in enumerate(row):
            row_index = start_row + row_offset
            column_index = start_column + column_offset
            clean_value = clean_markdown_cell(value)
            cell = sheet.cell(
                row=row_index,
                column=column_index,
                value=clean_value,
            )
            cell.alignment = wrap_alignment
            cell.border = grid_border

            if row_offset == 0:
                cell.fill = header_fill
                cell.font = header_font

            column_widths[column_index] = max(
                column_widths.get(column_index, 0),
                min(max(len(clean_value) + 2, 14), 70),
            )

            row_heights[row_index] = max(
                row_heights.get(row_index, 0),
                min(
                    18
                    + (len(clean_value) // 55) * 14,
                    72,
                ),
            )

    for column_index, width in column_widths.items():
        column_letter = get_column_letter(
            column_index
        )
        current_width = (
            sheet.column_dimensions[
                column_letter
            ].width
            or 0
        )
        sheet.column_dimensions[
            column_letter
        ].width = max(
            current_width,
            width,
            14,
        )

    for row_index, height in row_heights.items():
        sheet.row_dimensions[row_index].height = max(
            height,
            26 if row_index == start_row else 22,
        )

    end_row = start_row + len(rows) - 1
    end_column = start_column + max(
        len(row)
        for row in rows
    ) - 1
    table_ref = (
        f"{get_column_letter(start_column)}{start_row}:"
        f"{get_column_letter(end_column)}{end_row}"
    )
    excel_table = Table(
        displayName=re.sub(
            r"\W+",
            "_",
            table_name,
        ),
        ref=table_ref,
    )
    excel_table.tableStyleInfo = TableStyleInfo(
        name="TableStyleLight1",
        showFirstColumn=False,
        showLastColumn=False,
        showRowStripes=False,
        showColumnStripes=False,
    )
    sheet.add_table(excel_table)

    sheet.freeze_panes = sheet.cell(
        row=start_row + 1,
        column=start_column,
    ).coordinate


def export_xlsx(
    markdown: str,
    title: str,
) -> bytes:
    workbook = Workbook()

    text_sheet = workbook.active
    text_sheet.title = "Resposta"
    text_sheet["A1"] = title or "Resposta"
    text_sheet["A1"].font = Font(
        bold=True,
        size=14,
    )
    text_sheet.column_dimensions["A"].width = 90

    current_row = 3
    table_count = 0

    for block in parse_markdown_blocks(markdown):
        if block["type"] == "heading":
            cell = text_sheet.cell(
                row=current_row,
                column=1,
                value=markdown_to_plain_text(
                    block["text"]
                ),
            )
            cell.font = Font(
                bold=True,
                size=max(12, 15 - block["level"]),
            )
            current_row += 2
            continue

        if block["type"] in {
            "paragraph",
            "bullet",
            "numbered",
        }:
            prefix = ""

            if block["type"] == "bullet":
                prefix = "- "
            elif block["type"] == "numbered":
                prefix = "1. "

            cell = text_sheet.cell(
                row=current_row,
                column=1,
                value=prefix
                + markdown_to_plain_text(
                    block["text"]
                ),
            )
            cell.alignment = Alignment(
                wrap_text=True,
                vertical="top",
            )
            current_row += 1
            continue

        if block["type"] != "table":
            continue

        table_count += 1
        table_rows = block["rows"]

        style_xlsx_table(
            text_sheet,
            current_row,
            1,
            table_rows,
            f"RespostaTabela{table_count}",
        )

        current_row += len(table_rows) + 2

        sheet = workbook.create_sheet(
            safe_sheet_title(
                f"Tabela {table_count}"
            )
        )

        style_xlsx_table(
            sheet,
            1,
            1,
            table_rows,
            f"Tabela{table_count}",
        )

    if table_count == 0:
        for row in text_sheet.iter_rows():
            for cell in row:
                cell.alignment = Alignment(
                    wrap_text=True,
                    vertical="top",
                )

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def export_xlsx_old(
    markdown: str,
    title: str,
) -> bytes:
    workbook = Workbook()
    tables, text = extract_markdown_tables(
        markdown
    )

    text_sheet = workbook.active
    text_sheet.title = "Texto"
    text_sheet["A1"] = title or "Resposta"

    for row_index, line in enumerate(
        markdown_to_plain_text(text).splitlines(),
        start=3,
    ):
        text_sheet.cell(
            row=row_index,
            column=1,
            value=line,
        )

    for table_index, table_rows in enumerate(
        tables,
        start=1,
    ):
        sheet = workbook.create_sheet(
            safe_sheet_title(
                f"Tabela {table_index}"
            )
        )

        for row_index, row in enumerate(
            table_rows,
            start=1,
        ):
            for column_index, value in enumerate(
                row,
                start=1,
            ):
                sheet.cell(
                    row=row_index,
                    column=column_index,
                    value=value,
                )

    if not tables:
        for row in text_sheet.iter_rows():
            for cell in row:
                cell.alignment = cell.alignment.copy(
                    wrap_text=True
                )

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def export_pptx(
    markdown: str,
    title: str,
) -> bytes:
    presentation = Presentation()
    presentation.slide_width = Inches(13.333)
    presentation.slide_height = Inches(7.5)

    plain_text = markdown_to_plain_text(
        markdown
    )

    chunks = textwrap.wrap(
        plain_text,
        width=900,
        break_long_words=False,
        replace_whitespace=False,
    ) or [""]

    for index, chunk in enumerate(chunks):
        slide = presentation.slides.add_slide(
            presentation.slide_layouts[5]
        )

        title_box = slide.shapes.title
        title_box.text = (
            title or "Resposta"
            if index == 0
            else f"{title or 'Resposta'} ({index + 1})"
        )

        text_box = slide.shapes.add_textbox(
            Inches(0.75),
            Inches(1.25),
            Inches(11.85),
            Inches(5.7),
        )
        frame = text_box.text_frame
        frame.word_wrap = True
        paragraph = frame.paragraphs[0]
        paragraph.text = chunk
        paragraph.font.size = Pt(18)

    buffer = io.BytesIO()
    presentation.save(buffer)
    return buffer.getvalue()


def export_csv_from_first_table(
    markdown: str,
) -> bytes:
    tables, text = extract_markdown_tables(
        markdown
    )
    rows = tables[0] if tables else [
        [line]
        for line in markdown_to_plain_text(text).splitlines()
    ]

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerows(rows)

    return buffer.getvalue().encode("utf-8-sig")


def html_inline_text(text: str) -> str:
    fragments = []

    for value, style in markdown_inline_parts(text):
        escaped_value = html_escape(value)

        if style.get("code"):
            escaped_value = f"<code>{escaped_value}</code>"

        if style.get("bold"):
            escaped_value = f"<strong>{escaped_value}</strong>"

        if style.get("italic"):
            escaped_value = f"<em>{escaped_value}</em>"

        fragments.append(escaped_value)

    return "".join(fragments)


def export_html(
    markdown: str,
    title: str,
) -> bytes:
    body_parts = []

    for block in parse_markdown_blocks(markdown):
        if block["type"] == "heading":
            level = min(
                max(block["level"], 1),
                6,
            )
            body_parts.append(
                f"<h{level}>{html_inline_text(block['text'])}</h{level}>"
            )
            continue

        if block["type"] == "paragraph":
            body_parts.append(
                f"<p>{html_inline_text(block['text'])}</p>"
            )
            continue

        if block["type"] == "bullet":
            body_parts.append(
                f"<ul><li>{html_inline_text(block['text'])}</li></ul>"
            )
            continue

        if block["type"] == "numbered":
            body_parts.append(
                f"<ol><li>{html_inline_text(block['text'])}</li></ol>"
            )
            continue

        if block["type"] == "table":
            rows = block["rows"]
            if not rows:
                continue

            table_parts = ["<table>"]
            for row_index, row in enumerate(rows):
                tag = "th" if row_index == 0 else "td"
                cells = "".join(
                    f"<{tag}>{html_inline_text(cell)}</{tag}>"
                    for cell in row
                )
                table_parts.append(f"<tr>{cells}</tr>")
            table_parts.append("</table>")
            body_parts.append("".join(table_parts))

    if not body_parts:
        body_parts.append(
            f"<p>{html_inline_text(markdown or '')}</p>"
        )

    document_title = html_escape(title or "Resposta")
    body_html = "\n  ".join(body_parts)
    html = f"""<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{document_title}</title>
  <style>
    body {{
      color: #1f2937;
      font-family: Arial, sans-serif;
      line-height: 1.55;
      margin: 40px auto;
      max-width: 900px;
      padding: 0 24px;
    }}
    table {{
      border-collapse: collapse;
      margin: 20px 0;
      width: 100%;
    }}
    th,
    td {{
      border: 1px solid #d0d5dd;
      padding: 8px 10px;
      text-align: left;
      vertical-align: top;
    }}
    th {{
      background: #f1f4f9;
    }}
    code {{
      background: #f3f4f6;
      border-radius: 4px;
      font-family: Consolas, monospace;
      padding: 1px 4px;
    }}
  </style>
</head>
<body>
  {body_html}
</body>
</html>
"""

    return html.encode("utf-8")


def export_content(
    markdown: str,
    title: str,
    extension: str,
) -> bytes:
    if extension == "docx":
        return export_docx(
            markdown,
            title,
        )

    if extension == "pdf":
        return export_pdf(
            markdown,
            title,
        )

    if extension == "xlsx":
        return export_xlsx(
            markdown,
            title,
        )

    if extension == "pptx":
        return export_pptx(
            markdown,
            title,
        )

    if extension == "csv":
        return export_csv_from_first_table(
            markdown
        )

    if extension == "html":
        return export_html(
            markdown,
            title,
        )

    if extension == "txt":
        return markdown_to_plain_text(
            markdown
        ).encode("utf-8")

    return (markdown or "").encode("utf-8")


def export_filename(
    title: str,
    extension: str,
) -> str:
    return (
        f"{sanitize_filename(title)}."
        f"{extension}"
    )
