from openai import OpenAI
from config import BASE_URL, API_KEY


def get_client():
    return OpenAI(
        api_key=API_KEY,
        base_url=BASE_URL,
    )


def stream_response(messages, model, temperature=0.2):
    client = get_client()

    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
        stream=True,
    )

    for chunk in response:
        delta = chunk.choices[0].delta.content
        if delta:
            yield delta


def complete_response(messages, model, temperature=0.2):
    client = get_client()

    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
        stream=False,
    )

    return response.choices[0].message.content or ""
