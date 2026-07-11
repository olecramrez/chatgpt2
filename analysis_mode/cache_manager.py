from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path
from typing import Any

from .manifest_manager import now_iso
from .models import AnalysisBatch, ValidationIssue


def ensure_analysis_dirs(analysis_dir: Path) -> None:
    for relative in [
        "input",
        "batches",
        "partial_results",
        "partial_results/versions",
        "logs",
        "consolidations",
        "chat",
        "extra_documents",
        "extra_documents/files",
        "extra_documents/markdown",
    ]:
        (analysis_dir / relative).mkdir(parents=True, exist_ok=True)


def atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(content, encoding="utf-8")
    tmp_path.replace(path)


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    content = "\n".join(json.dumps(row, ensure_ascii=False) for row in rows)
    if content:
        content += "\n"
    atomic_write_text(path, content)


def save_validation_errors(path: Path, issues: list[ValidationIssue]) -> None:
    write_jsonl(path, [issue.to_dict() for issue in issues])


def save_batches(analysis_dir: Path, batches: list[AnalysisBatch]) -> None:
    batches_dir = analysis_dir / "batches"
    batches_dir.mkdir(parents=True, exist_ok=True)

    for batch in batches:
        path = batches_dir / f"batch_{batch.batch_id:04d}.json"
        atomic_write_text(
            path,
            json.dumps(batch.to_dict(), ensure_ascii=False, indent=2),
        )


def markdown_front_matter(data: dict[str, Any]) -> str:
    lines = ["---"]
    for key, value in data.items():
        if isinstance(value, list):
            lines.append(f"{key}:")
            for item in value:
                lines.append(f'  - "{str(item)}"')
        elif isinstance(value, str):
            lines.append(f'{key}: "{value}"')
        else:
            lines.append(f"{key}: {value}")
    lines.append("---")
    return "\n".join(lines)


def save_partial_result(
    analysis_dir: Path,
    batch: AnalysisBatch,
    content: str,
    metadata: dict[str, Any],
) -> Path:
    path = analysis_dir / "partial_results" / f"lote_{batch.batch_id:04d}.md"
    front_matter = markdown_front_matter(metadata)
    atomic_write_text(path, f"{front_matter}\n\n{content}")
    return path


def archive_existing_partial(analysis_dir: Path, batch_id: int) -> None:
    current = analysis_dir / "partial_results" / f"lote_{batch_id:04d}.md"
    if not current.exists():
        return

    versions_dir = analysis_dir / "partial_results" / "versions"
    versions_dir.mkdir(parents=True, exist_ok=True)
    stamp = now_iso().replace(":", "").replace("-", "").replace("T", "_")
    target = versions_dir / f"lote_{batch_id:04d}_{stamp}.md"
    shutil.move(str(current), str(target))


def read_partial_results(analysis_dir: Path, total_batches: int) -> list[str]:
    partials: list[str] = []
    for batch_id in range(1, total_batches + 1):
        path = analysis_dir / "partial_results" / f"lote_{batch_id:04d}.md"
        if not path.exists():
            raise FileNotFoundError(f"Analise parcial ausente: {path}")
        partials.append(path.read_text(encoding="utf-8"))
    return partials


def append_log(analysis_dir: Path, message: str) -> None:
    log_path = analysis_dir / "logs" / "execution.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as file:
        file.write(f"{now_iso()} | INFO | {message}\n")


def make_zip(source_dir: Path, output_path: Path) -> Path:
    if output_path.exists():
        output_path.unlink()

    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in source_dir.rglob("*"):
            if path == output_path or path.is_dir():
                continue
            archive.write(path, path.relative_to(source_dir))

    return output_path
