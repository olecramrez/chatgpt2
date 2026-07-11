from __future__ import annotations

import math

ESTIMATED_CHARS_PER_TOKEN = 3.2


def count_tokens(text: str, model: str | None = None) -> int:
    """Count tokens with tiktoken when possible, otherwise estimate conservatively."""
    if not text:
        return 0

    try:
        import tiktoken

        try:
            encoding = tiktoken.encoding_for_model(model or "")
        except Exception:
            encoding = tiktoken.get_encoding("cl100k_base")

        return len(encoding.encode(text))
    except Exception:
        return max(1, math.ceil(len(text) / ESTIMATED_CHARS_PER_TOKEN))


def calculate_effective_batch_limit(
    model_context_limit: int,
    target_batch_tokens: int,
    max_output_tokens: int,
    safety_margin_tokens: int,
    estimated_prompt_tokens: int,
) -> int:
    """Return the usable input budget for each batch."""
    available_input_tokens = (
        int(model_context_limit)
        - int(max_output_tokens)
        - int(safety_margin_tokens)
        - int(estimated_prompt_tokens)
    )

    return min(int(target_batch_tokens), available_input_tokens)

