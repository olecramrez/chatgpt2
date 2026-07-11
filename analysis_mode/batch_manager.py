from __future__ import annotations

import math
from dataclasses import replace

from .models import AnalysisBatch, NormalizedChunk
from .prompt_builder import format_chunk_markdown
from .token_manager import count_tokens


def _chunk_tokens(chunk: NormalizedChunk) -> int:
    return count_tokens(format_chunk_markdown(chunk))


def split_large_chunk(
    chunk: NormalizedChunk,
    max_tokens_per_batch: int,
) -> list[NormalizedChunk]:
    """Split a single oversized chunk while preserving metadata."""
    text = chunk.texto
    text_tokens = count_tokens(text)

    if text_tokens <= max_tokens_per_batch:
        return [chunk]

    parts_count = max(2, math.ceil(text_tokens / max_tokens_per_batch))
    chars_per_part = max(1, math.ceil(len(text) / parts_count))
    parts: list[NormalizedChunk] = []

    for index in range(parts_count):
        part_text = text[index * chars_per_part : (index + 1) * chars_per_part]
        if not part_text:
            continue

        parts.append(
            replace(
                chunk,
                chunk_id=f"{chunk.chunk_id}_parte_{index + 1:02d}",
                texto=part_text,
                chunk_id_original=chunk.chunk_id,
                parte=index + 1,
                total_partes=parts_count,
            )
        )

    return parts


def _build_batch(batch_id: int, chunks: list[NormalizedChunk]) -> AnalysisBatch:
    documents = sorted({chunk.arquivo for chunk in chunks})
    estimated_tokens = sum(_chunk_tokens(chunk) for chunk in chunks)

    return AnalysisBatch(
        batch_id=batch_id,
        chunks=chunks,
        estimated_tokens=estimated_tokens,
        first_chunk_id=chunks[0].chunk_id,
        last_chunk_id=chunks[-1].chunk_id,
        documents=documents,
    )


def _overlap_chunks(
    previous_batch: AnalysisBatch,
    overlap_tokens: int,
    next_batch_id: int,
) -> list[NormalizedChunk]:
    if overlap_tokens <= 0:
        return []

    selected: list[NormalizedChunk] = []
    total_tokens = 0

    for chunk in reversed(previous_batch.chunks):
        token_count = _chunk_tokens(chunk)
        if selected and total_tokens + token_count > overlap_tokens:
            break

        selected.append(
            replace(
                chunk,
                is_overlap=True,
                source_batch_id=previous_batch.batch_id,
            )
        )
        total_tokens += token_count

        if total_tokens >= overlap_tokens:
            break

    return list(reversed(selected))


def build_batches(
    chunks: list[NormalizedChunk],
    max_tokens_per_batch: int,
    max_batches: int = 10,
    overlap_tokens: int = 0,
) -> list[AnalysisBatch]:
    """Build ordered token-limited batches without dropping valid chunks."""
    if max_tokens_per_batch <= 0:
        raise ValueError("max_tokens_per_batch deve ser positivo.")

    expanded_chunks: list[NormalizedChunk] = []
    for chunk in chunks:
        expanded_chunks.extend(split_large_chunk(chunk, max_tokens_per_batch))

    batches: list[AnalysisBatch] = []
    current: list[NormalizedChunk] = []
    current_tokens = 0

    for chunk in expanded_chunks:
        token_count = _chunk_tokens(chunk)
        should_close = current and current_tokens + token_count > max_tokens_per_batch

        if should_close:
            batches.append(_build_batch(len(batches) + 1, current))
            current = []
            current_tokens = 0

        current.append(chunk)
        current_tokens += token_count

    if current:
        batches.append(_build_batch(len(batches) + 1, current))

    if len(batches) > max_batches:
        raise ValueError(
            f"O arquivo exige {len(batches)} lotes, acima do limite configurado "
            f"de {max_batches}. Aumente o limite ou reduza o arquivo."
        )

    if overlap_tokens > 0 and len(batches) > 1:
        overlapped: list[AnalysisBatch] = [batches[0]]

        for batch in batches[1:]:
            overlap = _overlap_chunks(overlapped[-1], overlap_tokens, batch.batch_id)
            merged_chunks = overlap + batch.chunks
            overlapped.append(_build_batch(batch.batch_id, merged_chunks))

        return overlapped

    return batches

