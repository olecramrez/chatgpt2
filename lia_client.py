import json
import os
import re
import time

import requests

from config import load_chat_cgene_env

# =====================================================
# CONFIG DE AMBIENTE (CARREGADA EM TEMPO DE USO)
# =====================================================

DEFAULT_API_VERSION = "2024-10-21"
DEFAULT_BASE_URL = "https://lia-api.cgu.gov.br/api/resources/DiretoGpt"
DEFAULT_CHAT_BASE_URL = "https://lia-api.cgu.gov.br/api/resources/Individual/cgu"
DEFAULT_LLM_MODEL = "deepseek-ai/DeepSeek-V4-Flash"
DISABLED_LLM_MODELS = set()
DEFAULT_EMBED_MODEL = "text-embedding-3-small"
MIN_O3_API_VERSION = "2024-12-01-preview"
MIN_GPT5_API_VERSION = "2025-04-01-preview"
DEFAULT_CONNECT_TIMEOUT_SECONDS = 30
DEFAULT_LLM_TIMEOUT_SECONDS = 1200
DEFAULT_EMBED_TIMEOUT_SECONDS = 120


class LIAClientError(Exception):
    def __init__(self, message, status_code=None, response_text="", details=None):
        super().__init__(message)
        self.status_code = status_code
        self.response_text = response_text or ""
        self.details = details or {}


class ContentFilterError(LIAClientError):
    pass


def _load_runtime_config():

    load_chat_cgene_env()

    deepseek_api_key = (os.getenv("LIA_API_KEY") or "").strip()
    gpt_api_key = (
        os.getenv("LIA_GPT_API_KEY")
        or os.getenv("OPENAI_API_KEY")
        or ""
    ).strip()

    if not deepseek_api_key and not gpt_api_key:
        raise ValueError("LIA_API_KEY nao definida no .env")

    return {
        "api_version": os.getenv("LIA_API_VERSION", DEFAULT_API_VERSION),
        "gpt_api_version": os.getenv("LIA_GPT_API_VERSION", MIN_GPT5_API_VERSION),
        "base_url": os.getenv("LIA_ENDPOINT", DEFAULT_BASE_URL),
        "chat_base_url": os.getenv("LIA_CHAT_ENDPOINT") or os.getenv("LIA_ENDPOINT") or DEFAULT_CHAT_BASE_URL,
        "gpt_base_url": os.getenv("LIA_GPT_ENDPOINT") or os.getenv("LIA_EMBED_ENDPOINT") or DEFAULT_BASE_URL,
        "embed_base_url": os.getenv("LIA_EMBED_ENDPOINT") or os.getenv("LIA_ENDPOINT") or DEFAULT_BASE_URL,
        "llm_model": os.getenv("LIA_LLM_MODEL", DEFAULT_LLM_MODEL),
        "embed_model": os.getenv("LIA_EMBED_MODEL", DEFAULT_EMBED_MODEL),
        "deepseek_api_key": deepseek_api_key,
        "gpt_api_key": gpt_api_key,
    }


def _normalize_openai_base_url(base_url):
    normalized = str(base_url or "").strip()
    if not normalized:
        return normalized
    normalized = normalized.split("?", 1)[0].rstrip("/")
    if normalized.endswith("/chat/completions"):
        normalized = normalized[: -len("/chat/completions")]
    return normalized


def _deployment_chat_url(base_url, model_name, api_version):

    return (
        f"{_normalize_openai_base_url(base_url)}"
        f"/openai/deployments/{model_name}"
        f"/chat/completions?api-version={api_version}"
    )


def _resource_chat_url(base_url, allow_only_entraid, api_version=None):

    url = (
        f"{_normalize_openai_base_url(base_url)}"
        f"/chat/completions?allow_only_entraid={allow_only_entraid}"
    )
    if api_version:
        url += f"&api-version={api_version}"
    return url


def _allow_only_entraid_value(allow_only_entraid=None):
    if allow_only_entraid is not None:
        return "true" if bool(allow_only_entraid) else "false"
    value = (
        os.getenv("LIA_ALLOW_ONLY_ENTRAID")
        or os.getenv("LIA_QUERY_GENERATION_ALLOW_ONLY_ENTRAID")
        or "false"
    )
    return str(value).strip().lower()


def resolve_llm_model(llm_model=None, disabled_models=None):
    cfg = _load_runtime_config()
    model_name = str(llm_model or cfg["llm_model"]).strip() or DEFAULT_LLM_MODEL
    disabled_models = set(disabled_models or DISABLED_LLM_MODELS)

    if model_name in disabled_models:
        return DEFAULT_LLM_MODEL

    return model_name


def _is_gpt_model(model_name):

    model = str(model_name or "").strip().lower()
    return model.startswith("gpt-") or model.startswith("o3")


def _resolve_api_key(cfg, model_name):

    if _is_gpt_model(model_name):
        api_key = cfg.get("gpt_api_key") or ""
        if api_key:
            return api_key
        raise ValueError("LIA_GPT_API_KEY ou OPENAI_API_KEY nao definida no .env")

    api_key = cfg.get("deepseek_api_key") or ""
    if api_key:
        return api_key
    raise ValueError("LIA_API_KEY nao definida no .env")


def _build_headers(cfg, model_name):

    return {
        "Authorization": f"Bearer {_resolve_api_key(cfg, model_name)}",
        "Content-Type": "application/json",
    }


def _get_request_timeout(timeout_env_name, default_read_timeout_seconds):

    raw_timeout = os.getenv(timeout_env_name, str(default_read_timeout_seconds))

    try:
        read_timeout_seconds = max(1, int(str(raw_timeout).strip()))
    except (TypeError, ValueError):
        read_timeout_seconds = default_read_timeout_seconds

    return (DEFAULT_CONNECT_TIMEOUT_SECONDS, read_timeout_seconds)


# =====================================================
# EMBEDDING EM BATCH
# =====================================================

def get_embedding_batch(texts, max_retries=5):

    cfg = _load_runtime_config()
    request_timeout = _get_request_timeout(
        "LIA_EMBED_TIMEOUT_SECONDS",
        DEFAULT_EMBED_TIMEOUT_SECONDS,
    )
    url = (
        f"{cfg['embed_base_url'].rstrip('/')}/openai/deployments/{cfg['embed_model']}"
        f"/embeddings?api-version={cfg['api_version']}"
    )

    body = {
        "input": [t.replace("\n", " ") for t in texts]
    }

    for attempt in range(max_retries):
        try:
            response = requests.post(
                url,
                headers=_build_headers(cfg, cfg["embed_model"]),
                json=body,
                timeout=request_timeout,
            )

            if response.status_code == 200:
                data = response.json()["data"]
                return [item["embedding"] for item in data]

            if response.status_code == 404:
                raise Exception(
                    "Endpoint nao encontrado (404).\n"
                    "Verifique LIA_ENDPOINT no .env.\n"
                    f"URL usada: {url}"
                )

            if response.status_code >= 500:
                wait = 2 ** attempt
                print(f"Erro {response.status_code}. Retry em {wait}s...")
                time.sleep(wait)
                continue

            raise Exception(
                f"Erro embedding batch: {response.status_code} - {response.text}"
            )

        except requests.exceptions.RequestException:
            wait = 2 ** attempt
            print(f"Erro de rede. Retry em {wait}s...")
            time.sleep(wait)

    raise Exception("Falha apos multiplas tentativas de embedding batch.")


# =====================================================
# CHAT COMPLETION
# =====================================================

def _supports_temperature(model_name):

    model = str(model_name or "").strip().lower()
    return not (model.startswith("o3") or model.startswith("gpt-"))


def _extract_version_date(version_text):

    raw = str(version_text or "").strip()

    if len(raw) >= 10:
        candidate = raw[:10]
        if (
            candidate[4:5] == "-"
            and candidate[7:8] == "-"
            and candidate.replace("-", "").isdigit()
        ):
            return candidate

    return ""


def _resolve_chat_api_version(model_name, configured_api_version):

    model = str(model_name or "").strip().lower()
    configured = str(configured_api_version or "").strip()

    if model.startswith("gpt-"):
        configured_date = _extract_version_date(configured)
        min_date = _extract_version_date(MIN_GPT5_API_VERSION)
        if configured_date and min_date and configured_date >= min_date:
            return configured
        return MIN_GPT5_API_VERSION

    if not model.startswith("o3"):
        return configured or DEFAULT_API_VERSION

    configured_date = _extract_version_date(configured)
    min_date = _extract_version_date(MIN_O3_API_VERSION)

    if configured_date and min_date and configured_date >= min_date:
        return configured

    return MIN_O3_API_VERSION


def _parse_error_payload(response):

    raw_text = str(getattr(response, "text", "") or "")

    try:
        payload = response.json()
    except Exception:
        try:
            payload = json.loads(raw_text)
        except Exception:
            payload = {}

    if not isinstance(payload, dict):
        payload = {}

    return payload, raw_text


def _is_content_filter_block(status_code, payload, raw_text):

    if int(status_code or 0) != 400:
        return False

    detail = str(payload.get("detail", "")).lower()
    error_obj = payload.get("error") if isinstance(payload.get("error"), dict) else {}
    error_code = str(error_obj.get("code", "")).lower()
    error_message = str(error_obj.get("message", "")).lower()
    full_text = str(raw_text or "").lower()

    signals = (
        "content management policy",
        "content filter",
        "filtered due to",
        "responsibleai",
        "content_filter",
    )

    combined = " | ".join([detail, error_code, error_message, full_text])
    return any(token in combined for token in signals)


REASONING_EFFORT_OPTIONS = ["low", "medium", "high", "xhigh"]
GPT_REASONING_MODELS = {
    "gpt-5.4",
    "gpt-5.6-luna",
    "gpt-5.6-sol",
    "gpt-5.6-terra",
    "gpt-6-astra",
    "gpt-6-luna",
    "gpt-6-sol",
    "gpt-6.1-sol",
    "gpt-6.1-terra",
    "gpt-6.2-astra",
    "gpt-6.2-sol",
}
CONTEXT_RETRY_SAFETY_TOKENS = 32


def _extract_context_length_retry_limit(raw_text, requested_output_tokens):

    text = str(raw_text or "")
    requested = int(requested_output_tokens or 0)
    if requested <= 0:
        return None

    window_match = re.search(r"maximum context length is\s+(\d+)\s+tokens", text, re.IGNORECASE)
    input_match = re.search(r"prompt contains at least\s+(\d+)\s+input tokens", text, re.IGNORECASE)

    if not window_match or not input_match:
        return None

    try:
        context_window = int(window_match.group(1))
        input_tokens = int(input_match.group(1))
    except (TypeError, ValueError):
        return None

    adjusted_limit = context_window - input_tokens - CONTEXT_RETRY_SAFETY_TOKENS
    adjusted_limit = min(requested - 1, adjusted_limit)
    if adjusted_limit <= 0:
        return 0
    return adjusted_limit


def chat_completion(
    messages,
    temperature=0.0,
    max_retries=5,
    llm_model=None,
    api_version=None,
    allow_only_entraid=None,
    reasoning_effort=None,
    max_output_tokens=None,
):

    cfg = _load_runtime_config()
    request_timeout = _get_request_timeout(
        "LIA_LLM_TIMEOUT_SECONDS",
        DEFAULT_LLM_TIMEOUT_SECONDS,
    )
    model_name = resolve_llm_model(llm_model)
    flag = _allow_only_entraid_value(allow_only_entraid)
    chat_api_version = _resolve_chat_api_version(
        model_name,
        api_version or (
            cfg["gpt_api_version"]
            if _is_gpt_model(model_name)
            else cfg["api_version"]
        ),
    )
    if _is_gpt_model(model_name):
        url = _deployment_chat_url(
            cfg["gpt_base_url"],
            model_name,
            chat_api_version,
        )
    else:
        url = _resource_chat_url(
            cfg["chat_base_url"],
            flag,
        )

    body = {
        "messages": messages,
    }

    if not _is_gpt_model(model_name):
        body["model"] = model_name

    if max_output_tokens is not None:
        limit = max(1, int(max_output_tokens))
        if _is_gpt_model(model_name):
            body["max_completion_tokens"] = limit
        else:
            body["max_tokens"] = limit

    if _supports_temperature(model_name):
        body["temperature"] = float(temperature)

    if _is_gpt_model(model_name) and model_name in GPT_REASONING_MODELS:
        if reasoning_effort and reasoning_effort in REASONING_EFFORT_OPTIONS:
            body["reasoning_effort"] = reasoning_effort

    should_retry_context_error = max_output_tokens is not None

    for attempt in range(max_retries):
        last_status_code = None
        last_response_text = ""

        try:
            response = requests.post(
                url,
                headers=_build_headers(cfg, model_name),
                json=body,
                timeout=request_timeout,
            )

            if response.status_code == 200:
                payload = response.json()
                choices = payload.get("choices") or []
                if not choices:
                    raise LIAClientError(
                        "Resposta LLM sem choices.",
                        status_code=response.status_code,
                        response_text=response.text,
                        details=payload,
                    )

                message = choices[0].get("message") or {}
                return message.get("content") or ""

            last_status_code = response.status_code
            last_response_text = response.text

            if response.status_code == 404:
                raise LIAClientError(
                    "Endpoint nao encontrado (404).\n"
                    "Verifique LIA_ENDPOINT no .env.\n"
                    f"URL usada: {url}",
                    status_code=404,
                    response_text=response.text,
                )

            if response.status_code >= 500:
                if attempt >= max_retries - 1:
                    raise LIAClientError(
                        f"Erro LLM: {response.status_code} - {response.text}",
                        status_code=response.status_code,
                        response_text=response.text,
                    )

                wait = 2 ** attempt
                print(f"Erro {response.status_code}. Retry em {wait}s...")
                time.sleep(wait)
                continue

            payload, raw_text = _parse_error_payload(response)

            if response.status_code == 400 and should_retry_context_error:
                current_requested_output = body.get("max_completion_tokens") or body.get("max_tokens")
                retry_limit = _extract_context_length_retry_limit(raw_text, current_requested_output)
                if retry_limit is not None:
                    if retry_limit <= 0:
                        raise LIAClientError(
                            "Erro LLM: o provedor informou que a entrada ja ocupa toda a janela de contexto disponivel para esta chamada.",
                            status_code=response.status_code,
                            response_text=raw_text,
                            details=payload,
                        )

                    if _is_gpt_model(model_name):
                        body["max_completion_tokens"] = retry_limit
                    else:
                        body["max_tokens"] = retry_limit

                    should_retry_context_error = False
                    continue

            if _is_content_filter_block(response.status_code, payload, raw_text):
                detail = str(payload.get("detail", "")).strip()
                message = (
                    "Erro LLM: chamada bloqueada pela politica de content filter do provedor."
                )
                if detail:
                    message += f" Detalhe: {detail}"

                raise ContentFilterError(
                    message,
                    status_code=response.status_code,
                    response_text=raw_text,
                    details=payload,
                )

            raise LIAClientError(
                f"Erro LLM: {response.status_code} - {raw_text}",
                status_code=response.status_code,
                response_text=raw_text,
                details=payload,
            )

        except requests.exceptions.ReadTimeout as exc:
            if attempt >= max_retries - 1:
                raise LIAClientError(
                    "Erro de rede na chamada LLM: tempo limite de leitura excedido "
                    f"apos {request_timeout[1]}s. Ajuste LIA_LLM_TIMEOUT_SECONDS no .env "
                    f"se o modelo costuma responder mais lentamente. Detalhe: {exc}",
                    status_code=last_status_code,
                    response_text=last_response_text,
                )

            wait = 2 ** attempt
            print(
                "Tempo limite de leitura na chamada LLM. "
                f"Retry em {wait}s..."
            )
            time.sleep(wait)

        except requests.exceptions.RequestException as exc:
            if attempt >= max_retries - 1:
                raise LIAClientError(
                    f"Erro de rede na chamada LLM: {exc}",
                    status_code=last_status_code,
                    response_text=last_response_text,
                )

            wait = 2 ** attempt
            print(f"Erro de rede. Retry em {wait}s...")
            time.sleep(wait)

    raise LIAClientError("Falha apos multiplas tentativas de chat.")


def get_runtime_llm_model(llm_model=None):

    return resolve_llm_model(llm_model)
