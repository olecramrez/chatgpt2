from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class NormalizedChunk:
    chunk_id: str
    document_id: str
    arquivo: str
    pagina: int | None
    secao: str | None
    ordem: int
    texto: str
    linha_original: int
    is_overlap: bool = False
    source_batch_id: int | None = None
    chunk_id_original: str | None = None
    parte: int | None = None
    total_partes: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class AnalysisBatch:
    batch_id: int
    chunks: list[NormalizedChunk]
    estimated_tokens: int
    first_chunk_id: str
    last_chunk_id: str
    documents: list[str]

    @property
    def chunk_ids(self) -> list[str]:
        return [chunk.chunk_id for chunk in self.chunks]

    def to_dict(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "chunks": [chunk.to_dict() for chunk in self.chunks],
            "chunk_ids": self.chunk_ids,
            "documentos": self.documents,
            "first_chunk_id": self.first_chunk_id,
            "last_chunk_id": self.last_chunk_id,
            "estimated_tokens": self.estimated_tokens,
        }


@dataclass
class AnalysisConfig:
    model: str
    model_context_limit: int = 500_000
    target_batch_tokens: int = 250_000
    max_output_tokens: int = 40_000
    safety_margin_tokens: int = 60_000
    max_batches: int = 10
    overlap_tokens: int = 2_000
    temperature: float | None = 0.2
    request_timeout_seconds: int = 1_800
    max_retries: int = 3
    retry_base_delay_seconds: int = 5

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ValidationIssue:
    line_number: int | None
    level: str
    code: str
    message: str
    chunk_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ValidationResult:
    chunks: list[NormalizedChunk] = field(default_factory=list)
    issues: list[ValidationIssue] = field(default_factory=list)
    raw_line_count: int = 0
    source_sha256: str = ""

    @property
    def invalid_count(self) -> int:
        return len([issue for issue in self.issues if issue.level == "error"])

    @property
    def empty_count(self) -> int:
        return len([issue for issue in self.issues if issue.code == "empty_text"])

    @property
    def duplicate_count(self) -> int:
        return len([issue for issue in self.issues if issue.code == "duplicate_chunk_id"])

