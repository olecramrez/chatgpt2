from openai import OpenAI

from config import API_KEY, BASE_URL
from lia_client import chat_completion


DEEPSEEK_MODELS = {
    "deepseek-ai/DeepSeek-V4-Flash",
}


def is_deepseek_model(model):
    return str(model or "").strip() in DEEPSEEK_MODELS


def get_openai_compatible_client():
    return OpenAI(
        api_key=API_KEY,
        base_url=BASE_URL,
    )


def stream_response(messages, model, temperature=0.2, timeout=None):
    if is_deepseek_model(model):
        client = get_openai_compatible_client()

        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            stream=True,
            timeout=timeout,
        )

        for chunk in response:
            delta = chunk.choices[0].delta.content
            if delta:
                yield delta

        return

    response = chat_completion(
        messages=messages,
        llm_model=model,
        temperature=temperature,
    )

    if response:
        yield response


def complete_response(
    messages,
    model,
    temperature=0.2,
    timeout=None,
    max_retries=None,
):
    if is_deepseek_model(model):
        client = get_openai_compatible_client()

        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            stream=False,
            timeout=timeout,
        )

        return response.choices[0].message.content or ""

    kwargs = {}
    if timeout is not None:
        kwargs["timeout_seconds"] = timeout
    if max_retries is not None:
        kwargs["max_retries"] = max_retries

    return chat_completion(
        messages=messages,
        llm_model=model,
        temperature=temperature,
        **kwargs,
    )
