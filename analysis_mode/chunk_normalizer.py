from __future__ import annotations

from typing import Any

from .models import NormalizedChunk, ValidationIssue


FIELD_ALIASES = {
    "chunk_id": ("chunk_id", "id"),
    "document_id": ("document_id", "doc_id"),
    "arquivo": ("arquivo", "filename", "source"),
    "pagina": ("pagina", "page"),
    "secao": ("secao", "section"),
    "ordem": ("ordem", "chunk_index"),
    "texto": ("texto", "text", "content"),
}


def _first_present(record: dict[str, Any], aliases: tuple[str, ...]) -> Any:
    for key in aliases:
        if key in record:
            return record.get(key)
    return None


def _safe_int(value: Any) -> int | None:
    if value is None or value == "":
        return None

    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def normalize_chunk(
    record: dict[str, Any],
    line_number: int,
) -> tuple[NormalizedChunk | None, list[ValidationIssue]]:
    """Normalize a JSONL record to the internal chunk model."""
    issues: list[ValidationIssue] = []

    texto = _first_present(record, FIELD_ALIASES["texto"])
    texto = "" if texto is None else str(texto)

    if not texto.strip():
        issues.append(
            ValidationIssue(
                line_number=line_number,
                level="error",
                code="empty_text",
                message="Chunk sem texto.",
            )
        )
        return None, issues

    ordem = _safe_int(_first_present(record, FIELD_ALIASES["ordem"]))
    pagina = _safe_int(_first_present(record, FIELD_ALIASES["pagina"]))

    if ordem is None:
        ordem = line_number
        issues.append(
            ValidationIssue(
                line_number=line_number,
                level="warning",
                code="missing_order",
                message="Ordem ausente; usando a posicao da linha.",
            )
        )

    chunk_id = _first_present(record, FIELD_ALIASES["chunk_id"])
    if not chunk_id:
        chunk_id = f"linha_{line_number:06d}"
        issues.append(
            ValidationIssue(
                line_number=line_number,
                level="warning",
                code="generated_chunk_id",
                message="ID ausente; chunk_id gerado automaticamente.",
                chunk_id=chunk_id,
            )
        )

    document_id = _first_present(record, FIELD_ALIASES["document_id"])
    arquivo = _first_present(record, FIELD_ALIASES["arquivo"])

    chunk = NormalizedChunk(
        chunk_id=str(chunk_id),
        document_id=str(document_id or arquivo or "documento_nao_informado"),
        arquivo=str(arquivo or "nao informado"),
        pagina=pagina,
        secao=(
            str(_first_present(record, FIELD_ALIASES["secao"]))
            if _first_present(record, FIELD_ALIASES["secao"]) is not None
            else None
        ),
        ordem=ordem,
        texto=texto,
        linha_original=line_number,
    )

    return chunk, issues

