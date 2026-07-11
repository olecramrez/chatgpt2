from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .chunk_normalizer import normalize_chunk
from .models import NormalizedChunk, ValidationIssue, ValidationResult


def load_jsonl_bytes(content: bytes) -> ValidationResult:
    """Load, validate, and normalize JSONL bytes."""
    source_sha256 = hashlib.sha256(content).hexdigest()

    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        text = content.decode("utf-8", errors="replace")

    chunks: list[NormalizedChunk] = []
    issues: list[ValidationIssue] = []
    seen_ids: set[str] = set()
    raw_lines = text.splitlines()

    for line_number, raw_line in enumerate(raw_lines, start=1):
        if not raw_line.strip():
            issues.append(
                ValidationIssue(
                    line_number=line_number,
                    level="warning",
                    code="blank_line",
                    message="Linha em branco ignorada.",
                )
            )
            continue

        try:
            record = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            issues.append(
                ValidationIssue(
                    line_number=line_number,
                    level="error",
                    code="invalid_json",
                    message=f"JSON invalido: {exc}",
                )
            )
            continue

        if not isinstance(record, dict):
            issues.append(
                ValidationIssue(
                    line_number=line_number,
                    level="error",
                    code="invalid_record",
                    message="A linha JSONL nao contem um objeto.",
                )
            )
            continue

        chunk, normalize_issues = normalize_chunk(record, line_number)
        issues.extend(normalize_issues)

        if chunk is None:
            continue

        if chunk.chunk_id in seen_ids:
            issues.append(
                ValidationIssue(
                    line_number=line_number,
                    level="error",
                    code="duplicate_chunk_id",
                    message="chunk_id duplicado.",
                    chunk_id=chunk.chunk_id,
                )
            )
            continue

        seen_ids.add(chunk.chunk_id)
        chunks.append(chunk)

    chunks.sort(
        key=lambda item: (
            item.document_id,
            item.ordem,
            item.pagina or 0,
            item.linha_original,
        )
    )

    return ValidationResult(
        chunks=chunks,
        issues=issues,
        raw_line_count=len(raw_lines),
        source_sha256=source_sha256,
    )


def load_jsonl_file(path: Path) -> ValidationResult:
    """Load a JSONL file from disk."""
    return load_jsonl_bytes(path.read_bytes())

