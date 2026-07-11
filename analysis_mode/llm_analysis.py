from __future__ import annotations

import time

from llm import complete_response

from .models import AnalysisBatch, AnalysisConfig
from .prompt_builder import build_batch_prompt, build_consolidation_prompt


def _messages(prompt: str) -> list[dict[str, str]]:
    return [
        {
            "role": "system",
            "content": (
                "Voce e um analista documental rigoroso. "
                "Responda em portugues do Brasil e preserve evidencias."
            ),
        },
        {"role": "user", "content": prompt},
    ]


def _call_with_retry(
    messages: list[dict[str, str]],
    config: AnalysisConfig,
) -> str:
    last_error: Exception | None = None

    for attempt in range(config.max_retries):
        try:
            response = complete_response(
                messages=messages,
                model=config.model,
                temperature=(
                    config.temperature
                    if config.temperature is not None
                    else 0.2
                ),
                timeout=config.request_timeout_seconds,
                max_retries=1,
            )
            if not str(response or "").strip():
                raise RuntimeError("Resposta vazia do modelo.")
            return response
        except Exception as exc:
            last_error = exc
            if attempt >= config.max_retries - 1:
                break
            time.sleep(config.retry_base_delay_seconds * (2**attempt))

    raise RuntimeError(f"Falha na chamada ao LLM: {last_error}")


def analyze_batch(
    batch: AnalysisBatch,
    user_instruction: str,
    total_batches: int,
    config: AnalysisConfig,
) -> str:
    prompt = build_batch_prompt(batch, user_instruction, total_batches)
    return _call_with_retry(_messages(prompt), config)


def consolidate_analyses(
    partial_analyses: list[str],
    user_instruction: str,
    config: AnalysisConfig,
) -> str:
    prompt = build_consolidation_prompt(partial_analyses, user_instruction)
    return _call_with_retry(_messages(prompt), config)
