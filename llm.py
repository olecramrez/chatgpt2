from lia_client import chat_completion


DEEPSEEK_MODELS = {
    "deepseek-ai/DeepSeek-V4-Flash",
}


def is_disabled_model(model):
    return False


def is_deepseek_model(model):
    return str(model or "").strip() in DEEPSEEK_MODELS


def stream_response(messages, model, temperature=0.2, reasoning_effort=None, max_output_tokens=None):
    if is_disabled_model(model):
        raise ValueError("Modelos GPT estao desabilitados neste aplicativo.")

    response = chat_completion(
        messages=messages,
        llm_model=model,
        temperature=temperature,
        reasoning_effort=reasoning_effort,
        max_output_tokens=max_output_tokens,
    )

    if response:
        yield response


def complete_response(messages, model, temperature=0.2, reasoning_effort=None, max_output_tokens=None):
    if is_disabled_model(model):
        raise ValueError("Modelos GPT estao desabilitados neste aplicativo.")

    return chat_completion(
        messages=messages,
        llm_model=model,
        temperature=temperature,
        reasoning_effort=reasoning_effort,
        max_output_tokens=max_output_tokens,
    )
