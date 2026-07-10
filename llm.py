from lia_client import chat_completion


def stream_response(messages, model, temperature=0.2):
    response = chat_completion(
        messages=messages,
        llm_model=model,
        temperature=temperature,
    )

    if response:
        yield response


def complete_response(messages, model, temperature=0.2):
    return chat_completion(
        messages=messages,
        llm_model=model,
        temperature=temperature,
    )
