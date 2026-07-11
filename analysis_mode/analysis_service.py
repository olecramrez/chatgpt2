from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from config import ROOT_DIR

from .batch_manager import build_batches
from .cache_manager import (
    append_log,
    archive_existing_partial,
    atomic_write_text,
    ensure_analysis_dirs,
    make_zip,
    read_partial_results,
    save_batches,
    save_partial_result,
    save_validation_errors,
)
from .jsonl_loader import load_jsonl_bytes
from .llm_analysis import analyze_batch, consolidate_analyses
from .manifest_manager import atomic_write_json, now_iso, read_manifest, update_manifest
from .models import AnalysisBatch, AnalysisConfig, NormalizedChunk, ValidationResult
from .prompt_builder import (
    PROMPT_VERSION,
    build_consolidation_prompt,
    estimate_batch_prompt_tokens,
)
from .token_manager import calculate_effective_batch_limit, count_tokens


ANALYSES_ROOT = ROOT_DIR / "data" / "analyses"


def _analysis_stamp() -> str:
    return datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%Y%m%d_%H%M%S")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _config_hash(config: AnalysisConfig, user_instruction: str, source_sha256: str) -> str:
    payload = {
        "source_sha256": source_sha256,
        "instruction_sha256": _sha256_text(user_instruction),
        "model": config.model,
        "prompt_version": PROMPT_VERSION,
        "config": config.to_dict(),
    }
    return _sha256_text(json.dumps(payload, sort_keys=True, ensure_ascii=False))


def _chunk_from_dict(data: dict) -> NormalizedChunk:
    return NormalizedChunk(**data)


def _batch_from_dict(data: dict) -> AnalysisBatch:
    chunks = [_chunk_from_dict(item) for item in data.get("chunks", [])]
    return AnalysisBatch(
        batch_id=int(data["batch_id"]),
        chunks=chunks,
        estimated_tokens=int(data.get("estimated_tokens", 0)),
        first_chunk_id=str(data.get("first_chunk_id", "")),
        last_chunk_id=str(data.get("last_chunk_id", "")),
        documents=list(data.get("documentos") or data.get("documents") or []),
    )


class BatchAnalysisService:
    """Coordinate integral document analysis by token-limited batches."""

    def __init__(self, analyses_root: Path = ANALYSES_ROOT):
        self.analyses_root = analyses_root
        self.analyses_root.mkdir(parents=True, exist_ok=True)

    def validate_input(self, content: bytes) -> ValidationResult:
        return load_jsonl_bytes(content)

    def prepare_batches(
        self,
        chunks: list[NormalizedChunk],
        config: AnalysisConfig,
        user_instruction: str,
    ) -> tuple[list[AnalysisBatch], int, int]:
        prompt_tokens = estimate_batch_prompt_tokens(
            user_instruction=user_instruction,
            model=config.model,
        )
        effective_limit = calculate_effective_batch_limit(
            model_context_limit=config.model_context_limit,
            target_batch_tokens=config.target_batch_tokens,
            max_output_tokens=config.max_output_tokens,
            safety_margin_tokens=config.safety_margin_tokens,
            estimated_prompt_tokens=prompt_tokens,
        )

        if effective_limit <= 0:
            raise ValueError(
                "Configuracao incompatovel: nao ha tokens disponiveis para entrada."
            )

        content_batch_limit = effective_limit
        if config.overlap_tokens > 0:
            content_batch_limit = effective_limit - config.overlap_tokens

        if content_batch_limit <= 0:
            raise ValueError(
                "Configuracao incompatovel: a sobreposicao consome todo o limite do lote."
            )

        batches = build_batches(
            chunks=chunks,
            max_tokens_per_batch=content_batch_limit,
            max_batches=config.max_batches,
            overlap_tokens=config.overlap_tokens,
        )
        return batches, prompt_tokens, effective_limit

    def find_compatible_analysis(self, config_hash: str) -> Path | None:
        for manifest_path in self.analyses_root.glob("*/manifest.json"):
            manifest = read_manifest(manifest_path)
            if manifest.get("config_hash") == config_hash:
                return manifest_path.parent
        return None

    def create_analysis(
        self,
        content: bytes,
        filename: str,
        user_instruction: str,
        config: AnalysisConfig,
        reuse_compatible: bool = True,
    ) -> tuple[Path, dict]:
        validation = self.validate_input(content)
        config_hash = _config_hash(config, user_instruction, validation.source_sha256)

        if reuse_compatible:
            existing = self.find_compatible_analysis(config_hash)
            if existing:
                return existing, read_manifest(existing / "manifest.json")

        batches, prompt_tokens, effective_limit = self.prepare_batches(
            validation.chunks,
            config,
            user_instruction,
        )

        analysis_id = f"{_analysis_stamp()}_{validation.source_sha256[:8]}"
        analysis_dir = self.analyses_root / analysis_id
        ensure_analysis_dirs(analysis_dir)

        (analysis_dir / "input" / filename).write_bytes(content)
        save_validation_errors(
            analysis_dir / "logs" / "validation_errors.jsonl",
            validation.issues,
        )
        save_batches(analysis_dir, batches)

        total_tokens = sum(count_tokens(chunk.texto, config.model) for chunk in validation.chunks)
        manifest = {
            "analysis_id": analysis_id,
            "status": "pending",
            "created_at": now_iso(),
            "updated_at": now_iso(),
            "source_file": filename,
            "source_sha256": validation.source_sha256,
            "user_instruction": user_instruction,
            "instruction_sha256": _sha256_text(user_instruction),
            "config_hash": config_hash,
            "model": config.model,
            "prompt_version": PROMPT_VERSION,
            "model_context_limit": config.model_context_limit,
            "target_batch_tokens": config.target_batch_tokens,
            "max_output_tokens": config.max_output_tokens,
            "safety_margin_tokens": config.safety_margin_tokens,
            "effective_batch_limit": effective_limit,
            "estimated_prompt_tokens": prompt_tokens,
            "overlap_tokens": config.overlap_tokens,
            "temperature": config.temperature,
            "total_lines": validation.raw_line_count,
            "total_chunks": len(validation.chunks),
            "total_documents": len({chunk.document_id for chunk in validation.chunks}),
            "estimated_total_tokens": total_tokens,
            "total_batches": len(batches),
            "completed_batches": [],
            "failed_batches": [],
            "pending_batches": [batch.batch_id for batch in batches],
            "consolidation_status": "pending",
            "validation_errors": validation.invalid_count,
            "validation_warnings": len(
                [issue for issue in validation.issues if issue.level == "warning"]
            ),
        }
        atomic_write_json(analysis_dir / "manifest.json", manifest)
        append_log(analysis_dir, f"Analise criada: {analysis_id}")
        append_log(analysis_dir, f"Lotes criados: {len(batches)}")

        return analysis_dir, manifest

    def load_batches(self, analysis_dir: Path) -> list[AnalysisBatch]:
        batches: list[AnalysisBatch] = []
        for path in sorted((analysis_dir / "batches").glob("batch_*.json")):
            batches.append(_batch_from_dict(json.loads(path.read_text(encoding="utf-8"))))
        return batches

    def run_pending_batches(
        self,
        analysis_dir: Path,
        config: AnalysisConfig,
        reprocess_batch_id: int | None = None,
    ) -> dict:
        manifest_path = analysis_dir / "manifest.json"
        manifest = read_manifest(manifest_path)
        batches = self.load_batches(analysis_dir)
        completed = set(manifest.get("completed_batches", []))
        failed = set(manifest.get("failed_batches", []))

        update_manifest(
            manifest_path,
            status="running",
            failed_batches=sorted(failed),
        )

        for batch in batches:
            if reprocess_batch_id and batch.batch_id != reprocess_batch_id:
                continue
            if not reprocess_batch_id and batch.batch_id in completed:
                continue

            if reprocess_batch_id:
                archive_existing_partial(analysis_dir, batch.batch_id)
                completed.discard(batch.batch_id)

            append_log(analysis_dir, f"Lote {batch.batch_id} iniciado")
            try:
                result = analyze_batch(
                    batch=batch,
                    user_instruction=manifest["user_instruction"],
                    total_batches=int(manifest["total_batches"]),
                    config=config,
                )
                metadata = {
                    "analysis_id": manifest["analysis_id"],
                    "batch_id": batch.batch_id,
                    "total_batches": manifest["total_batches"],
                    "status": "completed",
                    "model": config.model,
                    "prompt_version": PROMPT_VERSION,
                    "estimated_input_tokens": batch.estimated_tokens,
                    "output_tokens_estimated": count_tokens(result, config.model),
                    "created_at": now_iso(),
                    "first_chunk_id": batch.first_chunk_id,
                    "last_chunk_id": batch.last_chunk_id,
                    "documents": batch.documents,
                }
                save_partial_result(analysis_dir, batch, result, metadata)
                completed.add(batch.batch_id)
                failed.discard(batch.batch_id)
                append_log(analysis_dir, f"Lote {batch.batch_id} concluido")
            except Exception as exc:
                failed.add(batch.batch_id)
                append_log(analysis_dir, f"Lote {batch.batch_id} falhou: {exc}")
                update_manifest(
                    manifest_path,
                    status="partial",
                    completed_batches=sorted(completed),
                    failed_batches=sorted(failed),
                    pending_batches=[
                        item.batch_id for item in batches if item.batch_id not in completed
                    ],
                )
                raise

            update_manifest(
                manifest_path,
                status=(
                    "running"
                    if len(completed) < len(batches)
                    else "partial"
                ),
                completed_batches=sorted(completed),
                failed_batches=sorted(failed),
                pending_batches=[
                    item.batch_id for item in batches if item.batch_id not in completed
                ],
            )

        return read_manifest(manifest_path)

    def consolidate(self, analysis_dir: Path, config: AnalysisConfig) -> dict:
        manifest_path = analysis_dir / "manifest.json"
        manifest = read_manifest(manifest_path)
        total_batches = int(manifest["total_batches"])
        partials = read_partial_results(analysis_dir, total_batches)
        prompt = build_consolidation_prompt(partials, manifest["user_instruction"])
        prompt_tokens = count_tokens(prompt, config.model)
        available = (
            config.model_context_limit
            - config.max_output_tokens
            - config.safety_margin_tokens
        )

        update_manifest(
            manifest_path,
            consolidation_status="running",
        )
        append_log(analysis_dir, "Consolidacao iniciada")

        if prompt_tokens <= available:
            final = consolidate_analyses(partials, manifest["user_instruction"], config)
        else:
            midpoint = max(1, len(partials) // 2)
            groups = [partials[:midpoint], partials[midpoint:]]
            intermediate_results: list[str] = []

            for index, group in enumerate(groups, start=1):
                if not group:
                    continue
                content = consolidate_analyses(group, manifest["user_instruction"], config)
                path = analysis_dir / "consolidations" / f"consolidacao_grupo_{index:04d}.md"
                atomic_write_text(path, content)
                intermediate_results.append(content)

            final = consolidate_analyses(
                intermediate_results,
                manifest["user_instruction"],
                config,
            )

        final_path = analysis_dir / "resposta_final.md"
        atomic_write_text(final_path, final)
        atomic_write_text(analysis_dir / "consolidations" / "consolidacao_final.md", final)
        append_log(analysis_dir, "Consolidacao concluida")

        return update_manifest(
            manifest_path,
            status="completed",
            consolidation_status="completed",
            final_response="resposta_final.md",
        )

    def run_analysis(self, analysis_dir: Path, config: AnalysisConfig) -> dict:
        manifest = self.run_pending_batches(analysis_dir, config)
        if manifest.get("pending_batches"):
            return manifest
        return self.consolidate(analysis_dir, config)

    def list_analyses(self) -> list[dict]:
        items: list[dict] = []
        for manifest_path in sorted(
            self.analyses_root.glob("*/manifest.json"),
            reverse=True,
        ):
            manifest = read_manifest(manifest_path)
            manifest["_path"] = str(manifest_path.parent)
            items.append(manifest)
        return items

    def package_analysis(self, analysis_dir: Path) -> Path:
        return make_zip(analysis_dir, analysis_dir / "pacote_analise.zip")
