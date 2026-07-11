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
from .llm_analysis import _call_with_retry
from .jsonl_loader import load_jsonl_bytes
from .llm_analysis import analyze_batch, consolidate_analyses
from .manifest_manager import atomic_write_json, now_iso, read_manifest, update_manifest
from .models import AnalysisBatch, AnalysisConfig, NormalizedChunk, ValidationResult
from .prompt_builder import (
    PROMPT_VERSION,
    build_consolidation_prompt,
    estimate_batch_prompt_tokens,
    format_batch_content,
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


def _messages(prompt: str) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "Voce e um analista documental rigoroso. "
                "Use apenas o contexto fornecido e preserve referencias."
            ),
        },
        {"role": "user", "content": prompt},
    ]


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
        progress_callback=None,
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

            if progress_callback:
                progress_callback(
                    "batch_started",
                    batch.batch_id,
                    len(batches),
                    f"Lote {batch.batch_id} de {len(batches)} iniciado.",
                )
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
                if progress_callback:
                    progress_callback(
                        "batch_completed",
                        batch.batch_id,
                        len(batches),
                        f"Lote {batch.batch_id} de {len(batches)} concluido.",
                    )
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

    def run_analysis_with_progress(
        self,
        analysis_dir: Path,
        config: AnalysisConfig,
        progress_callback=None,
    ) -> dict:
        manifest = self.run_pending_batches(
            analysis_dir,
            config,
            progress_callback=progress_callback,
        )
        if manifest.get("pending_batches"):
            return manifest
        if progress_callback:
            progress_callback(
                "consolidation_started",
                0,
                int(manifest.get("total_batches", 0)),
                "Consolidacao final iniciada.",
            )
        result = self.consolidate(analysis_dir, config)
        if progress_callback:
            progress_callback(
                "consolidation_completed",
                0,
                int(result.get("total_batches", 0)),
                "Consolidacao final concluida.",
            )
        return result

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

    def load_chat_messages(self, analysis_dir: Path) -> list[dict]:
        path = analysis_dir / "chat" / "messages.json"
        if not path.exists():
            return []
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict):
            return list(payload.get("messages", []))
        return list(payload or [])

    def save_chat_messages(self, analysis_dir: Path, messages: list[dict]) -> None:
        atomic_write_json(analysis_dir / "chat" / "messages.json", {"messages": messages})

    def ask_analysis_chat(
        self,
        analysis_dir: Path,
        question: str,
        config: AnalysisConfig,
        focus_text: str = "",
        include_extra_documents: bool = True,
    ) -> str:
        manifest = read_manifest(analysis_dir / "manifest.json")
        final_path = analysis_dir / "resposta_final.md"
        final_text = (
            final_path.read_text(encoding="utf-8", errors="ignore")
            if final_path.exists()
            else ""
        )
        partials = []
        for path in sorted((analysis_dir / "partial_results").glob("lote_*.md")):
            partials.append(path.read_text(encoding="utf-8", errors="ignore"))

        extra_docs = []
        if include_extra_documents:
            for path in sorted((analysis_dir / "extra_documents" / "markdown").glob("*.md")):
                extra_docs.append(path.read_text(encoding="utf-8", errors="ignore"))

        context_parts = [
            "# Manifesto da analise",
            json.dumps(
                {
                    "analysis_id": manifest.get("analysis_id"),
                    "source_file": manifest.get("source_file"),
                    "user_instruction": manifest.get("user_instruction"),
                    "status": manifest.get("status"),
                    "total_batches": manifest.get("total_batches"),
                },
                ensure_ascii=False,
                indent=2,
            ),
            "# Resposta final",
            final_text,
            "# Analises parciais",
            "\n\n".join(partials),
        ]
        if focus_text.strip():
            context_parts.extend(["# Foco selecionado pelo usuario", focus_text])
        if extra_docs:
            context_parts.extend(["# Documentos adicionais", "\n\n".join(extra_docs)])

        context = "\n\n".join(context_parts)
        budget = (
            config.model_context_limit
            - config.max_output_tokens
            - config.safety_margin_tokens
        )
        while count_tokens(context, config.model) > budget and partials:
            partials.pop(0)
            context_parts = [
                "# Manifesto da analise",
                json.dumps(
                    {
                        "analysis_id": manifest.get("analysis_id"),
                        "source_file": manifest.get("source_file"),
                        "user_instruction": manifest.get("user_instruction"),
                        "status": manifest.get("status"),
                        "total_batches": manifest.get("total_batches"),
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                "# Resposta final",
                final_text,
                "# Analises parciais disponiveis no contexto",
                "\n\n".join(partials),
            ]
            if focus_text.strip():
                context_parts.extend(["# Foco selecionado pelo usuario", focus_text])
            if extra_docs:
                context_parts.extend(["# Documentos adicionais", "\n\n".join(extra_docs)])
            context = "\n\n".join(context_parts)

        prompt = f"""Voce esta em um chat vinculado a uma analise integral por lotes do ChatDie.

Responda a pergunta do usuario usando apenas a analise, os chunks selecionados e os documentos adicionais fornecidos no contexto. Preserve referencias a documento, pagina, lote e chunk quando existirem. Se a pergunta pedir uma analise focada, priorize o foco selecionado. Se a informacao nao estiver no contexto, diga isso claramente.

Pergunta do usuario:

{question}

Contexto disponivel:

{context}
"""
        response = _call_with_retry(
            [
                {
                    "role": "system",
                    "content": "Voce e um analista documental rigoroso em um chat de acompanhamento.",
                },
                {"role": "user", "content": prompt},
            ],
            config,
        )
        messages = self.load_chat_messages(analysis_dir)
        messages.append({"role": "user", "content": question, "created_at": now_iso()})
        messages.append({"role": "assistant", "content": response, "created_at": now_iso()})
        self.save_chat_messages(analysis_dir, messages)
        append_log(analysis_dir, "Pergunta respondida no chat da analise")
        return response

    def _extra_documents_text(self, analysis_dir: Path) -> str:
        documents: list[str] = []
        markdown_dir = analysis_dir / "extra_documents" / "markdown"
        for path in sorted(markdown_dir.glob("*.md")):
            documents.append(
                f"# Documento adicional: {path.name}\n\n"
                f"{path.read_text(encoding='utf-8', errors='ignore')}"
            )
        return "\n\n".join(documents)

    def _run_question_on_text(
        self,
        question: str,
        context_text: str,
        config: AnalysisConfig,
        scope_label: str,
    ) -> str:
        prompt = f"""Responda a pergunta do usuario usando somente o contexto abaixo.

Escopo da pergunta: {scope_label}

Regras:
1. Nao use informacoes externas.
2. Preserve referencias documentais, paginas e chunks quando existirem.
3. Se a resposta nao estiver no contexto, informe isso claramente.
4. Diferencie fato documental de interpretacao.

Pergunta:

{question}

Contexto:

{context_text}
"""
        return _call_with_retry(_messages(prompt), config)

    def _split_text_for_question(
        self,
        text: str,
        config: AnalysisConfig,
    ) -> list[str]:
        budget = (
            config.model_context_limit
            - config.max_output_tokens
            - config.safety_margin_tokens
            - 5_000
        )
        if count_tokens(text, config.model) <= budget:
            return [text]

        parts: list[str] = []
        current: list[str] = []
        current_tokens = 0

        for paragraph in text.split("\n\n"):
            paragraph = paragraph.strip()
            if not paragraph:
                continue
            paragraph_tokens = count_tokens(paragraph, config.model)
            if current and current_tokens + paragraph_tokens > budget:
                parts.append("\n\n".join(current))
                current = []
                current_tokens = 0
            current.append(paragraph)
            current_tokens += paragraph_tokens

        if current:
            parts.append("\n\n".join(current))

        return parts or [text]

    def _run_question_on_material(
        self,
        question: str,
        context_text: str,
        config: AnalysisConfig,
        scope_label: str,
        output_dir: Path,
    ) -> str:
        parts = self._split_text_for_question(context_text, config)
        if len(parts) == 1:
            return self._run_question_on_text(
                question=question,
                context_text=parts[0],
                config=config,
                scope_label=scope_label,
            )

        partial_answers: list[str] = []
        for index, part in enumerate(parts, start=1):
            answer = self._run_question_on_text(
                question=question,
                context_text=part,
                config=config,
                scope_label=f"{scope_label} - parte {index} de {len(parts)}",
            )
            partial = f"# Resposta parcial - parte {index}\n\n{answer}"
            partial_answers.append(partial)
            atomic_write_text(output_dir / f"parte_{index:04d}.md", partial)

        return self._run_question_on_text(
            question=(
                "Consolide as respostas parciais abaixo em uma resposta unica "
                f"para a pergunta original: {question}"
            ),
            context_text="\n\n".join(partial_answers),
            config=config,
            scope_label=f"Consolidacao de {scope_label}",
        )

    def ask_scoped_batch_question(
        self,
        analysis_dir: Path,
        question: str,
        config: AnalysisConfig,
        scope: str,
        focus_text: str = "",
    ) -> str:
        """Answer a sequential question against the requested material scope."""
        ensure_analysis_dirs(analysis_dir)
        question_id = _analysis_stamp()
        question_dir = analysis_dir / "chat" / "batch_questions" / question_id
        question_dir.mkdir(parents=True, exist_ok=True)

        scope = scope or "all_batches"
        partial_answers: list[str] = []

        if scope == "all_batches":
            batches = self.load_batches(analysis_dir)
            for batch in batches:
                context_text = format_batch_content(batch)
                answer = self._run_question_on_text(
                    question=question,
                    context_text=context_text,
                    config=config,
                    scope_label=f"Lote {batch.batch_id} de {len(batches)}",
                )
                partial_answers.append(
                    f"# Resposta parcial - lote {batch.batch_id}\n\n{answer}"
                )
                atomic_write_text(
                    question_dir / f"lote_{batch.batch_id:04d}.md",
                    partial_answers[-1],
                )

            consolidation_context = "\n\n".join(partial_answers)
            final_answer = self._run_question_on_text(
                question=(
                    "Consolide as respostas parciais abaixo em uma resposta unica "
                    f"para a pergunta original: {question}"
                ),
                context_text=consolidation_context,
                config=config,
                scope_label="Consolidacao de pergunta sequencial em lotes",
            )

        elif scope == "focus":
            if not focus_text.strip():
                raise ValueError("Nenhum trecho/chunk foi selecionado como foco.")
            final_answer = self._run_question_on_material(
                question=question,
                context_text=focus_text,
                config=config,
                scope_label="Somente trecho/chunk selecionado",
                output_dir=question_dir,
            )

        elif scope == "extra_documents":
            extra_text = self._extra_documents_text(analysis_dir)
            if not extra_text.strip():
                raise ValueError("Nenhum documento adicional foi vinculado a analise.")
            final_answer = self._run_question_on_material(
                question=question,
                context_text=extra_text,
                config=config,
                scope_label="Somente documentos adicionais",
                output_dir=question_dir,
            )

        elif scope == "focus_and_extra":
            extra_text = self._extra_documents_text(analysis_dir)
            context_parts = []
            if focus_text.strip():
                context_parts.append("# Trecho/chunk selecionado\n\n" + focus_text)
            if extra_text.strip():
                context_parts.append("# Documentos adicionais\n\n" + extra_text)
            if not context_parts:
                raise ValueError(
                    "Selecione um foco ou adicione documentos antes de usar este escopo."
                )
            final_answer = self._run_question_on_material(
                question=question,
                context_text="\n\n".join(context_parts),
                config=config,
                scope_label="Trecho/chunk selecionado e documentos adicionais",
                output_dir=question_dir,
            )

        else:
            raise ValueError(f"Escopo desconhecido: {scope}")

        atomic_write_text(question_dir / "resposta_final.md", final_answer)
        atomic_write_json(
            question_dir / "manifest.json",
            {
                "question_id": question_id,
                "question": question,
                "scope": scope,
                "created_at": now_iso(),
                "model": config.model,
            },
        )

        messages = self.load_chat_messages(analysis_dir)
        messages.append(
            {
                "role": "user",
                "content": question,
                "created_at": now_iso(),
                "scope": scope,
            }
        )
        messages.append(
            {
                "role": "assistant",
                "content": final_answer,
                "created_at": now_iso(),
                "scope": scope,
                "question_id": question_id,
            }
        )
        self.save_chat_messages(analysis_dir, messages)
        append_log(analysis_dir, f"Pergunta sequencial respondida no escopo: {scope}")
        return final_answer

    def save_extra_document(
        self,
        analysis_dir: Path,
        filename: str,
        content: bytes,
        markdown: str,
    ) -> dict:
        ensure_analysis_dirs(analysis_dir)
        safe_name = "".join(
            "_" if char in '<>:"/\\|?*' else char for char in filename
        ).strip() or "documento"
        file_path = analysis_dir / "extra_documents" / "files" / safe_name
        file_path.write_bytes(content)
        markdown_path = analysis_dir / "extra_documents" / "markdown" / f"{Path(safe_name).stem}.md"
        atomic_write_text(markdown_path, markdown)

        manifest_path = analysis_dir / "manifest.json"
        manifest = read_manifest(manifest_path)
        docs = list(manifest.get("extra_documents", []))
        record = {
            "filename": safe_name,
            "file_path": str(file_path.relative_to(analysis_dir)),
            "markdown_path": str(markdown_path.relative_to(analysis_dir)),
            "tokens_estimated": count_tokens(markdown),
            "created_at": now_iso(),
        }
        docs.append(record)
        update_manifest(manifest_path, extra_documents=docs)
        append_log(analysis_dir, f"Documento adicional salvo: {safe_name}")
        return record
