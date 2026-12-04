import json
import os
import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from conversation_manager import create_conversation, load_conversation, save_conversation
from document_manager import (
    ARCHIVE_EXTENSIONS,
    SUPPORTED_IN_ARCHIVE_EXTENSIONS,
    estimate_tokens,
    extract_archive,
    get_or_create_markdown,
    load_markdown_document,
    save_uploaded_file,
)
from export_manager import EXPORT_FORMATS
from llm import complete_response


SYSTEM_PROMPT = (
    "Você é um assistente útil, claro e objetivo. "
    "Responda sempre em português do Brasil. "
    "Quando documentos estiverem anexados, use-os como fonte "
    "para responder às perguntas quando forem relevantes. "
    "Não invente informações que não estejam disponíveis. "
    "Quando o usuário pedir um arquivo de saída, escreva o conteúdo final "
    "da forma mais limpa possível; o aplicativo cuidará da geração do arquivo."
)

MODEL_OPTIONS = [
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
    "deepseek-ai/DeepSeek-V4-Flash",
]

DOCUMENT_FILE_TYPES = [
    "pdf",
    "docx",
    "xlsx",
    "xls",
    "pptx",
    "zip",
    "7z",
    "rar",
    "txt",
    "md",
    "html",
    "htm",
    "py",
    "pyw",
    "jsonl",
    "csv",
    "json",
    "png",
    "jpg",
    "jpeg",
    "bmp",
    "tif",
    "tiff",
    "webp",
]

QUESTION_TIMESTAMP_FORMAT = "%d/%m/%Y %H:%M"
FILE_SPLIT_TOKEN_OPTIONS = {
    "100 mil tokens": 100_000,
    "150 mil tokens": 150_000,
    "200 mil tokens": 200_000,
    "250 mil tokens": 250_000,
    "300 mil tokens": 300_000,
}
DEFAULT_FILE_SPLIT_LABEL = "200 mil tokens"
CONTEXT_METER_MAX_TOKENS = 500_000
DEFAULT_AUTOMATIC_TOKEN_MANAGEMENT = False
OUTPUT_TOKEN_SAFETY_MARGIN = 1_024


def _env_int(name: str, default: int) -> int:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default

    try:
        return max(1, int(str(raw_value).strip()))
    except (TypeError, ValueError):
        return default


MODEL_TOKEN_LIMITS = {
    "gpt-5.4": {
        "max_input_tokens": _env_int("CHAT_CGENE_GPT_5_4_MAX_INPUT_TOKENS", 922_000),
        "context_window_tokens": _env_int("CHAT_CGENE_GPT_5_4_CONTEXT_WINDOW_TOKENS", 1_050_000),
        "max_output_tokens": _env_int("CHAT_CGENE_GPT_5_4_MAX_OUTPUT_TOKENS", 128_000),
    },
    "gpt-5.6-luna": {
        "max_input_tokens": _env_int("CHAT_CGENE_GPT_5_6_LUNA_MAX_INPUT_TOKENS", 922_000),
        "context_window_tokens": _env_int("CHAT_CGENE_GPT_5_6_LUNA_CONTEXT_WINDOW_TOKENS", 1_050_000),
        "max_output_tokens": _env_int("CHAT_CGENE_GPT_5_6_LUNA_MAX_OUTPUT_TOKENS", 128_000),
    },
    "gpt-5.6-sol": {
        "max_input_tokens": _env_int("CHAT_CGENE_GPT_5_6_SOL_MAX_INPUT_TOKENS", 922_000),
        "context_window_tokens": _env_int("CHAT_CGENE_GPT_5_6_SOL_CONTEXT_WINDOW_TOKENS", 1_050_000),
        "max_output_tokens": _env_int("CHAT_CGENE_GPT_5_6_SOL_MAX_OUTPUT_TOKENS", 128_000),
    },
    "gpt-5.6-terra": {
        "max_input_tokens": _env_int("CHAT_CGENE_GPT_5_6_TERRA_MAX_INPUT_TOKENS", 922_000),
        "context_window_tokens": _env_int("CHAT_CGENE_GPT_5_6_TERRA_CONTEXT_WINDOW_TOKENS", 1_050_000),
        "max_output_tokens": _env_int("CHAT_CGENE_GPT_5_6_TERRA_MAX_OUTPUT_TOKENS", 128_000),
    },
    "gpt-6-astra": {
        "max_input_tokens": _env_int("CHAT_CGENE_GPT_6_ASTRA_MAX_INPUT_TOKENS", 922_000),
        "context_window_tokens": _env_int("CHAT_CGENE_GPT_6_ASTRA_CONTEXT_WINDOW_TOKENS", 1_050_000),
        "max_output_tokens": _env_int("CHAT_CGENE_GPT_6_ASTRA_MAX_OUTPUT_TOKENS", 128_000),
    },
    "gpt-6-luna": {
        "max_input_tokens": _env_int("CHAT_CGENE_GPT_6_LUNA_MAX_INPUT_TOKENS", 922_000),
        "context_window_tokens": _env_int("CHAT_CGENE_GPT_6_LUNA_CONTEXT_WINDOW_TOKENS", 1_050_000),
        "max_output_tokens": _env_int("CHAT_CGENE_GPT_6_LUNA_MAX_OUTPUT_TOKENS", 128_000),
    },
    "gpt-6-sol": {
        "max_input_tokens": _env_int("CHAT_CGENE_GPT_6_SOL_MAX_INPUT_TOKENS", 922_000),
        "context_window_tokens": _env_int("CHAT_CGENE_GPT_6_SOL_CONTEXT_WINDOW_TOKENS", 1_050_000),
        "max_output_tokens": _env_int("CHAT_CGENE_GPT_6_SOL_MAX_OUTPUT_TOKENS", 128_000),
    },
    "gpt-6.1-sol": {
        "max_input_tokens": _env_int("CHAT_CGENE_GPT_6_1_SOL_MAX_INPUT_TOKENS", 922_000),
        "context_window_tokens": _env_int("CHAT_CGENE_GPT_6_1_SOL_CONTEXT_WINDOW_TOKENS", 1_050_000),
        "max_output_tokens": _env_int("CHAT_CGENE_GPT_6_1_SOL_MAX_OUTPUT_TOKENS", 128_000),
    },
    "gpt-6.1-terra": {
        "max_input_tokens": _env_int("CHAT_CGENE_GPT_6_1_TERRA_MAX_INPUT_TOKENS", 922_000),
        "context_window_tokens": _env_int("CHAT_CGENE_GPT_6_1_TERRA_CONTEXT_WINDOW_TOKENS", 1_050_000),
        "max_output_tokens": _env_int("CHAT_CGENE_GPT_6_1_TERRA_MAX_OUTPUT_TOKENS", 128_000),
    },
    "gpt-6.2-astra": {
        "max_input_tokens": _env_int("CHAT_CGENE_GPT_6_2_ASTRA_MAX_INPUT_TOKENS", 922_000),
        "context_window_tokens": _env_int("CHAT_CGENE_GPT_6_2_ASTRA_CONTEXT_WINDOW_TOKENS", 1_050_000),
        "max_output_tokens": _env_int("CHAT_CGENE_GPT_6_2_ASTRA_MAX_OUTPUT_TOKENS", 128_000),
    },
    "gpt-6.2-sol": {
        "max_input_tokens": _env_int("CHAT_CGENE_GPT_6_2_SOL_MAX_INPUT_TOKENS", 922_000),
        "context_window_tokens": _env_int("CHAT_CGENE_GPT_6_2_SOL_CONTEXT_WINDOW_TOKENS", 1_050_000),
        "max_output_tokens": _env_int("CHAT_CGENE_GPT_6_2_SOL_MAX_OUTPUT_TOKENS", 128_000),
    },
    "deepseek-ai/DeepSeek-V4-Flash": {
        "max_input_tokens": _env_int("CHAT_CGENE_DEEPSEEK_V4_FLASH_MAX_INPUT_TOKENS", 1_000_000),
        "context_window_tokens": _env_int("CHAT_CGENE_DEEPSEEK_V4_FLASH_CONTEXT_WINDOW_TOKENS", 1_000_000),
        "max_output_tokens": _env_int("CHAT_CGENE_DEEPSEEK_V4_FLASH_MAX_OUTPUT_TOKENS", 384_000),
    },
}
OCR_MODE_OPTIONS = {
    "Auto": "auto",
    "Sempre Mistral": "mistral",
    "Sempre local": "local",
}
OCR_BACKEND_LABELS = {
    "mistral": "Mistral",
    "fallback_local": "Fallback local",
    "tesseract": "Tesseract",
    "pymupdf_tesseract": "PyMuPDF/Tesseract",
    "nativo": "Nativo",
    "cache_legado": "Cache legado",
    "desconhecido": "Desconhecido",
}


def get_current_question_timestamp() -> str:
    return datetime.now().strftime(QUESTION_TIMESTAMP_FORMAT)


def get_current_vdi_user() -> str:
    username = (os.getenv("USERNAME") or os.getenv("USER") or "").strip()
    if username:
        return username

    user_profile = (os.getenv("USERPROFILE") or os.getenv("HOME") or "").strip()
    if user_profile:
        return Path(user_profile).name

    return ""


def format_message_metadata(message: dict) -> str:
    metadata_parts = [
        message.get("created_at", ""),
        f"usuario: {message.get('user') or get_current_vdi_user()}" if message.get("user") or get_current_vdi_user() else "",
        f"modelo: {message.get('model')}" if message.get("model") else "",
        f"raciocínio: {message.get('reasoning_effort')}" if message.get("reasoning_effort") else "",
    ]
    return " | ".join(part for part in metadata_parts if part)


def export_conversation_to_markdown(conversation: dict) -> str:
    title = conversation.get("title", "Conversa")
    parts = [f"# {title}\n"]

    documents = conversation.get("documents", [])
    if documents:
        parts.append("## Documentos anexados\n")
        for document in documents:
            status = "ativo" if is_document_enabled(document) else "desativado"
            parts.append(f"- {document.get('name', 'Documento')} ({status})")

    for message in conversation.get("messages", []):
        role = message.get("role")
        content = message.get("content", "")
        if role == "system":
            continue
        if role == "user":
            parts.append(f"## Você\n\n{content}\n")
        elif role == "assistant":
            parts.append(f"## Assistente\n\n{content}\n")

    return "\n\n".join(parts)


def ensure_conversation_structure(conversation: dict) -> dict:
    if "documents" not in conversation:
        conversation["documents"] = []
    for document in conversation["documents"]:
        if "enabled" not in document:
            document["enabled"] = True
    if "messages" not in conversation:
        conversation["messages"] = [{"role": "system", "content": SYSTEM_PROMPT}]
    if "system_prompt" not in conversation:
        conversation["system_prompt"] = SYSTEM_PROMPT
    if "file_split_result" not in conversation:
        conversation["file_split_result"] = None
    return conversation


def is_document_enabled(document: dict) -> bool:
    return document.get("enabled", True)


def conversation_has_content(conversation: dict) -> bool:
    return any(message.get("role") != "system" for message in conversation.get("messages", [])) or bool(conversation.get("documents"))


def fallback_conversation_title(conversation: dict) -> str:
    first_user_message = next(
        (
            message.get("content", "").strip()
            for message in conversation.get("messages", [])
            if message.get("role") == "user" and message.get("content", "").strip()
        ),
        "",
    )
    if not first_user_message:
        return "Nova conversa"

    title = re.sub(r"\s+", " ", first_user_message).strip()
    title = re.sub(r"^(ol[aá]|bom dia|boa tarde|boa noite|oi|ei)[,!.\s]*", "", title, flags=re.IGNORECASE).strip()
    return title[:50] or first_user_message[:50]


def generate_conversation_title(conversation: dict, model: str) -> str:
    visible_messages = [
        message
        for message in conversation.get("messages", [])
        if message.get("role") in {"user", "assistant"}
    ][-6:]
    if not visible_messages:
        return "Nova conversa"

    transcript = "\n".join(
        f"{message.get('role')}: {message.get('content', '')[:1200]}"
        for message in visible_messages
    )

    title_prompt = [
        {
            "role": "system",
            "content": (
                "Crie um título curto em português do Brasil para identificar o tema desta conversa. "
                "Use no máximo 6 palavras. Não use aspas, ponto final nem prefixos."
            ),
        },
        {"role": "user", "content": transcript},
    ]

    try:
        title = complete_response(messages=title_prompt, model=model, temperature=0.1)
    except Exception:
        title = fallback_conversation_title(conversation)

    title = re.sub(r"[\n\r]+", " ", title).strip()
    title = title.strip("\"'“”‘’. ")
    return title[:60] or fallback_conversation_title(conversation)


def ensure_conversation_title(conversation: dict, model: str | None = None, force: bool = False) -> None:
    current_title = conversation.get("title", "Nova conversa")
    if not force and current_title != "Nova conversa":
        return
    conversation["title"] = generate_conversation_title(conversation, model) if model else fallback_conversation_title(conversation)
    save_conversation(conversation)


def current_datetime_context() -> str:
    now = datetime.now(ZoneInfo("America/Sao_Paulo"))
    return f"Data e hora atuais: {now.strftime('%d/%m/%Y %H:%M')}, fuso America/Sao_Paulo."


def get_model_token_limits(model: str) -> dict[str, int]:
    configured_limits = MODEL_TOKEN_LIMITS.get(model, {})
    max_input_tokens = max(
        1,
        int(configured_limits.get("max_input_tokens", CONTEXT_METER_MAX_TOKENS)),
    )
    context_window_tokens = max(
        1,
        int(configured_limits.get("context_window_tokens", CONTEXT_METER_MAX_TOKENS)),
    )
    max_output_tokens = max(
        1,
        int(configured_limits.get("max_output_tokens", min(120_000, context_window_tokens))),
    )
    return {
        "max_input_tokens": min(max_input_tokens, context_window_tokens),
        "context_window_tokens": context_window_tokens,
        "max_output_tokens": min(max_output_tokens, context_window_tokens),
    }


def build_messages_for_llm(conversation: dict) -> list[dict]:
    messages = [{
        "role": "system",
        "content": f"{conversation.get('system_prompt', SYSTEM_PROMPT)}\n\n{current_datetime_context()}",
    }]

    enabled_documents = [document for document in conversation.get("documents", []) if is_document_enabled(document)]
    if enabled_documents:
        document_parts = [
            "A seguir estão os documentos anexados a esta conversa. Use-os como fonte quando forem relevantes para a pergunta do usuário."
        ]
        for index, document in enumerate(enabled_documents, start=1):
            document_name = document.get("name", f"Documento {index}")
            try:
                markdown = load_markdown_document(document.get("markdown_path", ""))
                document_parts.append(
                    f"\n\n===== INÍCIO DO DOCUMENTO {index}: {document_name} =====\n\n{markdown}\n\n===== FIM DO DOCUMENTO {index}: {document_name} ====="
                )
            except Exception as error:
                document_parts.append(f"\n\nNão foi possível carregar o documento {document_name}: {error}")
        messages.append({"role": "system", "content": "\n".join(document_parts)})

    for message in conversation.get("messages", []):
        role = message.get("role")
        if role == "system":
            continue
        messages.append({"role": role, "content": message.get("content", "")})
    return messages


def calculate_input_tokens(conversation: dict) -> int:
    total = estimate_tokens(
        f"{conversation.get('system_prompt', SYSTEM_PROMPT)}\n\n{current_datetime_context()}"
    )

    enabled_documents = [document for document in conversation.get("documents", []) if is_document_enabled(document)]
    if enabled_documents:
        total += estimate_tokens(
            "A seguir estão os documentos anexados a esta conversa. Use-os como fonte quando forem relevantes para a pergunta do usuário."
        )
        for index, document in enumerate(enabled_documents, start=1):
            document_name = document.get("name", f"Documento {index}")
            total += estimate_tokens(
                f"===== INÍCIO DO DOCUMENTO {index}: {document_name} ====="
            )
            total += int(document.get("tokens_estimated", 0) or 0)
            total += estimate_tokens(
                f"===== FIM DO DOCUMENTO {index}: {document_name} ====="
            )

    for message in conversation.get("messages", []):
        if message.get("role") != "system":
            total += estimate_tokens(message.get("content", ""))

    return total


def calculate_output_token_budget(conversation: dict, model: str, messages: list[dict] | None = None) -> dict[str, int | bool]:
    token_limits = get_model_token_limits(model)
    input_tokens = calculate_input_tokens(conversation)
    if messages is not None:
        serialized_messages = json.dumps(
            [
                {
                    "role": message.get("role", ""),
                    "content": message.get("content", ""),
                }
                for message in messages
                if message.get("role") in {"system", "user", "assistant"}
            ],
            ensure_ascii=False,
            separators=(",", ":"),
        )
        input_tokens = estimate_tokens(serialized_messages)
    remaining_input_tokens = max(token_limits["max_input_tokens"] - input_tokens, 0)
    remaining_window_tokens = max(token_limits["context_window_tokens"] - input_tokens, 0)
    safe_remaining_window_tokens = max(remaining_window_tokens - OUTPUT_TOKEN_SAFETY_MARGIN, 0)
    available_output_tokens = min(
        token_limits["max_output_tokens"],
        safe_remaining_window_tokens,
    )
    return {
        "input_tokens": input_tokens,
        "max_input_tokens": token_limits["max_input_tokens"],
        "remaining_input_tokens": remaining_input_tokens,
        "context_window_tokens": token_limits["context_window_tokens"],
        "remaining_window_tokens": remaining_window_tokens,
        "safe_remaining_window_tokens": safe_remaining_window_tokens,
        "model_max_output_tokens": token_limits["max_output_tokens"],
        "available_output_tokens": available_output_tokens,
        "output_reduced": available_output_tokens < token_limits["max_output_tokens"],
        "input_exceeds_window": input_tokens >= token_limits["max_input_tokens"],
    }


def calculate_context_tokens(conversation: dict) -> int:
    total = estimate_tokens(conversation.get("system_prompt", SYSTEM_PROMPT))
    for document in conversation.get("documents", []):
        if is_document_enabled(document):
            total += document.get("tokens_estimated", 0)
    for message in conversation.get("messages", []):
        if message.get("role") != "system":
            total += estimate_tokens(message.get("content", ""))
    return total


def format_token_number(number: int) -> str:
    return f"{number:,}".replace(",", ".")


def safe_split_filename(name: str) -> str:
    base = re.sub(r"[^A-Za-z0-9_.-]+", "_", name or "chunks")
    return base.strip("._") or "chunks"


def split_text_into_file_parts(*, source_name: str, text: str, extension: str, max_tokens_per_part: int) -> list[dict]:
    from config import UPLOADS_DIR

    split_root = UPLOADS_DIR / "file_parts"
    split_root.mkdir(parents=True, exist_ok=True)

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_stem = safe_split_filename(Path(source_name).stem)
    output_dir = split_root / f"{safe_stem}_{stamp}"
    output_dir.mkdir(parents=True, exist_ok=True)

    if extension and not extension.startswith("."):
        extension = f".{extension}"

    source_lines = text.splitlines(keepends=True)
    if not source_lines and text:
        source_lines = [text]

    source_units: list[tuple[str, int]] = []
    preserve_lines = extension.lower() == ".jsonl"
    max_tokens_per_unit = max_tokens_per_part if preserve_lines else max(1, max_tokens_per_part // 20)
    max_chars_per_unit = max_tokens_per_unit * 3

    for line in source_lines:
        line_tokens = estimate_tokens(line)
        if line_tokens <= max_tokens_per_unit:
            source_units.append((line, line_tokens))
            continue
        for start in range(0, len(line), max_chars_per_unit):
            chunk = line[start:start + max_chars_per_unit]
            source_units.append((chunk, estimate_tokens(chunk)))

    total_tokens = sum(unit_tokens for _, unit_tokens in source_units)
    if total_tokens <= 0:
        return []

    minimum_parts_by_total = max(1, (total_tokens + max_tokens_per_part - 1) // max_tokens_per_part)
    minimum_parts_by_order = 1
    ordered_part_tokens = 0

    for _, unit_tokens in source_units:
        if ordered_part_tokens and ordered_part_tokens + unit_tokens > max_tokens_per_part:
            minimum_parts_by_order += 1
            ordered_part_tokens = 0
        ordered_part_tokens += unit_tokens

    part_count = max(minimum_parts_by_total, minimum_parts_by_order)
    prefix_tokens = [0]
    for _, unit_tokens in source_units:
        prefix_tokens.append(prefix_tokens[-1] + unit_tokens)

    def tokens_between(start: int, end: int) -> int:
        return prefix_tokens[end] - prefix_tokens[start]

    parts: list[dict] = []
    start_index = 0
    unit_count = len(source_units)

    for part_number in range(1, part_count + 1):
        if part_number == part_count:
            end_index = unit_count
        else:
            remaining_parts = part_count - part_number
            minimum_end = start_index + 1
            maximum_end = unit_count - remaining_parts
            ideal_cumulative_tokens = round(total_tokens * part_number / part_count)

            candidate_indexes = [
                index
                for index in range(minimum_end, maximum_end + 1)
                if tokens_between(start_index, index) <= max_tokens_per_part
                and total_tokens - prefix_tokens[index] <= remaining_parts * max_tokens_per_part
            ]
            if not candidate_indexes:
                candidate_indexes = [
                    index
                    for index in range(minimum_end, maximum_end + 1)
                    if tokens_between(start_index, index) <= max_tokens_per_part
                ]
            if not candidate_indexes:
                candidate_indexes = [minimum_end]

            end_index = min(candidate_indexes, key=lambda index: abs(prefix_tokens[index] - ideal_cumulative_tokens))

        part_units = source_units[start_index:end_index]
        part_tokens = tokens_between(start_index, end_index)
        filename = f"{safe_stem}_parte_{part_number:03d}{extension}"
        part_path = output_dir / filename
        content = "".join(unit_text for unit_text, _ in part_units)
        part_path.write_text(content, encoding="utf-8")
        parts.append({
            "name": filename,
            "path": str(part_path),
            "tokens": part_tokens,
            "units": len(part_units),
            "size": part_path.stat().st_size,
        })
        start_index = end_index

    return parts


def should_split_file_text(text: str, max_tokens_per_part: int) -> bool:
    return estimate_tokens(text) > max_tokens_per_part


def remember_file_split(conversation: dict, source_name: str, parts: list[dict], total_tokens: int, max_tokens_per_part: int) -> None:
    conversation["file_split_result"] = {
        "source_name": source_name,
        "parts": parts,
        "total_tokens": total_tokens,
        "max_tokens_per_part": max_tokens_per_part,
        "created_at": get_current_question_timestamp(),
    }
    save_conversation(conversation)


def first_string_value(data, key_paths: list[tuple[str, ...]]) -> str:
    for key_path in key_paths:
        current = data
        for key in key_path:
            if not isinstance(current, dict):
                current = None
                break
            current = current.get(key)
        if isinstance(current, str) and current.strip():
            return current.strip()
    return ""


def document_name_from_jsonl_record(record: dict) -> str:
    key_paths = [
        ("document",),
        ("document_name",),
        ("doc_name",),
        ("doc_title",),
        ("title",),
        ("filename",),
        ("file_name",),
        ("file",),
        ("source",),
        ("path",),
        ("url",),
        ("metadata", "document"),
        ("metadata", "document_name"),
        ("metadata", "doc_name"),
        ("metadata", "doc_title"),
        ("metadata", "title"),
        ("metadata", "filename"),
        ("metadata", "file_name"),
        ("metadata", "file"),
        ("metadata", "source"),
        ("metadata", "path"),
        ("metadata", "url"),
    ]
    value = first_string_value(record, key_paths)
    if not value:
        return ""
    value = value.replace("\\", "/")
    return Path(value).name or value


def documents_by_jsonl_part(parts: list[dict]) -> list[list[str]]:
    mapped_documents: list[list[str]] = []
    for part in parts:
        part_path = Path(part.get("path", ""))
        part_documents: list[str] = []
        if not part_path.exists():
            mapped_documents.append([])
            continue
        with part_path.open("r", encoding="utf-8", errors="ignore") as file:
            for line in file:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(record, dict):
                    continue
                document_name = document_name_from_jsonl_record(record)
                if document_name and document_name not in part_documents:
                    part_documents.append(document_name)
        mapped_documents.append(part_documents)
    return mapped_documents


def documents_by_split_part(parts: list[dict]) -> list[list[str]]:
    document_marker = re.compile(
        r"=====\s*(IN[^=]*CIO|FIM) DO DOCUMENTO\s+\d+:\s*(.*?)\s*=====",
        flags=re.IGNORECASE,
    )
    current_document = ""
    mapped_documents: list[list[str]] = []

    for part in parts:
        part_path = Path(part.get("path", ""))
        part_documents: list[str] = []
        if not part_path.exists():
            mapped_documents.append([])
            continue
        text = part_path.read_text(encoding="utf-8", errors="ignore")
        if current_document:
            part_documents.append(current_document)
        for marker in document_marker.finditer(text):
            marker_type = marker.group(1).upper()
            document_name = marker.group(2).strip()
            if marker_type.startswith("IN"):
                current_document = document_name
                if document_name not in part_documents:
                    part_documents.append(document_name)
            elif marker_type == "FIM":
                if document_name and document_name not in part_documents:
                    part_documents.append(document_name)
                current_document = ""
        mapped_documents.append(part_documents)
    return mapped_documents


def create_split_index_file(*, source_name: str, parts: list[dict], total_tokens: int, max_tokens_per_part: int) -> Path | None:
    if not parts:
        return None

    first_part_path = Path(parts[0].get("path", ""))
    output_dir = first_part_path.parent
    if not output_dir.exists():
        return None

    safe_stem = safe_split_filename(Path(source_name).stem)
    index_path = output_dir / f"{safe_stem}_indice.md"
    is_jsonl_split = all(Path(part.get("path", "")).suffix.lower() == ".jsonl" for part in parts)
    mapped_documents = documents_by_jsonl_part(parts) if is_jsonl_split else documents_by_split_part(parts)

    lines = [
        f"# Indice do arquivo dividido: {source_name}",
        "",
        f"- Arquivo original: `{source_name}`",
        f"- Total estimado: {format_token_number(total_tokens)} tokens",
        f"- Limite por parte: {format_token_number(max_tokens_per_part)} tokens",
        f"- Partes criadas: {len(parts)}",
        f"- Criado em: {get_current_question_timestamp()}",
        "",
        "## Partes",
        "",
        "| Parte | Arquivo | Tokens | Documentos detectados |",
        "| --- | --- | ---: | --- |",
    ]

    for index, part in enumerate(parts, start=1):
        document_names = mapped_documents[index - 1]
        document_summary = "<br>".join(name.replace("|", "\\|") for name in document_names) if document_names else "Nao detectado"
        lines.append(
            f"| {index} | `{part.get('name', '')}` | {format_token_number(part.get('tokens', 0))} | {document_summary} |"
        )

    unique_documents = []
    for document_names in mapped_documents:
        for document_name in document_names:
            if document_name not in unique_documents:
                unique_documents.append(document_name)

    if unique_documents:
        lines.extend(["", "## Documentos por parte", ""])
        for document_name in unique_documents:
            part_numbers = [
                str(index)
                for index, document_names in enumerate(mapped_documents, start=1)
                if document_name in document_names
            ]
            lines.append(f"- {document_name}: parte {', '.join(part_numbers)}")

    index_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return index_path


def attach_existing_file_to_conversation(path: Path, display_name: str, conversation: dict, enabled: bool = True) -> bool:
    already_exists = any(document.get("name") == display_name for document in conversation.get("documents", []))
    if already_exists:
        return False

    markdown, markdown_path, _, extraction_metadata = get_or_create_markdown(path)
    tokens = estimate_tokens(markdown)
    conversation["documents"].append(
        {
            "name": display_name,
            "original_path": str(path),
            "markdown_path": str(markdown_path),
            "tokens_estimated": tokens,
            "extraction_backend": extraction_metadata.get("backend", ""),
            "extraction_note": extraction_metadata.get("note", ""),
            "enabled": enabled,
        }
    )
    save_conversation(conversation)
    return True


def attach_archive_contents_to_conversation(archive_path: Path, archive_display_name: str, conversation: dict) -> int:
    extract_dir = extract_archive(archive_path)
    extracted_files = [item for item in sorted(extract_dir.rglob("*")) if item.is_file()]
    supported_files = [item for item in extracted_files if item.suffix.lower() in SUPPORTED_IN_ARCHIVE_EXTENSIONS]

    attached_count = 0
    for internal_file in supported_files:
        relative_name = internal_file.relative_to(extract_dir)
        display_name = f"{archive_display_name} / {relative_name}"
        if attach_existing_file_to_conversation(internal_file, display_name, conversation):
            attached_count += 1
    return attached_count


def process_uploaded_files(*, uploaded_files: list, conversation: dict, split_large_file: bool, split_limit: int) -> bool:
    files_added = False

    for uploaded_file in uploaded_files:
        extension = Path(uploaded_file.name).suffix.lower().lstrip(".")
        if extension not in DOCUMENT_FILE_TYPES:
            continue

        already_exists = any(document.get("name") == uploaded_file.name for document in conversation.get("documents", []))
        if already_exists:
            continue

        saved_path = save_uploaded_file(uploaded_file)
        if saved_path.suffix.lower() in ARCHIVE_EXTENSIONS:
            attached_count = attach_archive_contents_to_conversation(saved_path, uploaded_file.name, conversation)
            files_added = files_added or attached_count > 0
            continue

        markdown, markdown_path, _, extraction_metadata = get_or_create_markdown(saved_path)
        tokens = estimate_tokens(markdown)

        if split_large_file and should_split_file_text(markdown, split_limit):
            split_text = uploaded_file.read().decode("utf-8", errors="ignore") if saved_path.suffix.lower() == ".jsonl" else markdown
            if hasattr(uploaded_file, "seek"):
                try:
                    uploaded_file.seek(0)
                except Exception:
                    pass
            split_extension = ".jsonl" if saved_path.suffix.lower() == ".jsonl" else ".md"
            total_tokens = estimate_tokens(split_text)
            parts = split_text_into_file_parts(
                source_name=uploaded_file.name,
                text=split_text,
                extension=split_extension,
                max_tokens_per_part=split_limit,
            )
            remember_file_split(conversation, uploaded_file.name, parts, total_tokens, split_limit)
            index_path = create_split_index_file(
                source_name=uploaded_file.name,
                parts=parts,
                total_tokens=total_tokens,
                max_tokens_per_part=split_limit,
            )
            if index_path:
                attach_existing_file_to_conversation(index_path, f"Indice do chunk - {index_path.parent.name}.md", conversation)
            for part in parts:
                part_path = Path(part.get("path", ""))
                if part_path.exists():
                    attach_existing_file_to_conversation(part_path, part.get("name", part_path.name), conversation, enabled=False)
            files_added = True
            continue

        conversation["documents"].append(
            {
                "name": uploaded_file.name,
                "original_path": str(saved_path),
                "markdown_path": str(markdown_path),
                "tokens_estimated": tokens,
                "extraction_backend": extraction_metadata.get("backend", ""),
                "extraction_note": extraction_metadata.get("note", ""),
                "enabled": True,
            }
        )
        save_conversation(conversation)
        files_added = True

    return files_added


def set_document_enabled(conversation: dict, document_index: int, enabled: bool) -> None:
    documents = conversation.get("documents", [])
    if 0 <= document_index < len(documents):
        documents[document_index]["enabled"] = enabled
        conversation["documents"] = documents
        save_conversation(conversation)


def set_all_documents_enabled(conversation: dict, enabled: bool) -> None:
    documents = conversation.get("documents", [])
    for document in documents:
        document["enabled"] = enabled
    conversation["documents"] = documents
    save_conversation(conversation)


def remove_document(conversation: dict, document_index: int) -> None:
    documents = conversation.get("documents", [])
    if 0 <= document_index < len(documents):
        documents.pop(document_index)
    conversation["documents"] = documents
    save_conversation(conversation)


def clear_all_documents(conversation: dict) -> None:
    conversation["documents"] = []
    save_conversation(conversation)


def delete_last_question_and_answer(conversation: dict) -> bool:
    messages = conversation.get("messages", [])
    assistant_index = None
    for index in range(len(messages) - 1, -1, -1):
        if messages[index].get("role") == "assistant":
            assistant_index = index
            break
    if assistant_index is None:
        return False

    user_index = None
    for index in range(assistant_index - 1, -1, -1):
        if messages[index].get("role") == "user":
            user_index = index
            break
    if user_index is None:
        return False

    conversation["messages"] = [
        message
        for index, message in enumerate(messages)
        if index not in {user_index, assistant_index}
    ]
    if not any(message.get("role") != "system" for message in conversation["messages"]):
        conversation["title"] = "Nova conversa"
    save_conversation(conversation)
    return True


def requested_export_extension(text: str) -> str:
    text = (text or "").lower()
    aliases = {
        "docx": ["docx", "word"],
        "pdf": ["pdf"],
        "xlsx": ["xlsx", "excel", "planilha"],
        "pptx": ["pptx", "powerpoint", "apresentação", "apresentacao"],
        "md": ["markdown", ".md"],
        "html": ["html", ".html"],
        "txt": ["txt", "texto"],
        "csv": ["csv"],
    }
    for extension, terms in aliases.items():
        if any(term in text for term in terms):
            return extension
    return "docx"


def explicitly_requested_export_extension(text: str) -> str | None:
    text = (text or "").lower()
    aliases = {
        "docx": ["docx", "word"],
        "pdf": ["pdf"],
        "xlsx": ["xlsx", "excel", "planilha"],
        "pptx": ["pptx", "powerpoint", "apresentação", "apresentacao"],
        "md": ["markdown", ".md"],
        "html": ["html", ".html"],
        "txt": ["txt", "texto"],
        "csv": ["csv"],
    }
    for extension, terms in aliases.items():
        if any(term in text for term in terms):
            return extension
    return None


def previous_user_message(messages: list[dict], message_index: int) -> str:
    for index in range(message_index - 1, -1, -1):
        message = messages[index]
        if message.get("role") == "user":
            return message.get("content", "")
    return ""


def last_user_message(messages: list[dict]) -> tuple[int, str] | None:
    for index in range(len(messages) - 1, -1, -1):
        message = messages[index]
        if message.get("role") == "user":
            return index, message.get("content", "")
    return None


def requested_conversation_export_extension(messages: list[dict]) -> tuple[str, str] | None:
    latest_user = last_user_message(messages)
    if not latest_user:
        return None
    message_index, text = latest_user
    normalized_text = (text or "").lower()
    if not any(term in normalized_text for term in ["conversa", "chat", "historico", "histórico"]):
        return None
    extension = explicitly_requested_export_extension(text)
    if not extension:
        return None
    return extension, f"{message_index}:{extension}"


def last_assistant_message(conversation: dict) -> tuple[int, str] | None:
    messages = conversation.get("messages", [])
    for index in range(len(messages) - 1, -1, -1):
        message = messages[index]
        if message.get("role") == "assistant":
            return index, message.get("content", "")
    return None


def conversation_index_filename(indexed_conversation: dict) -> str:
    title = indexed_conversation.get("title", "conversa")
    safe_title = safe_split_filename(title)
    conversation_id = indexed_conversation.get("id", "sem_id")
    return f"conversa_{conversation_id}_{safe_title}.md"


def create_conversation_index_file(indexed_conversation: dict) -> Path:
    from config import UPLOADS_DIR

    index_dir = UPLOADS_DIR / "conversation_indexes"
    index_dir.mkdir(parents=True, exist_ok=True)
    filename = conversation_index_filename(indexed_conversation)
    index_path = index_dir / filename
    index_path.write_text(export_conversation_to_markdown(indexed_conversation), encoding="utf-8")
    return index_path


def attach_conversation_indexes(selected_conversation_ids: list[str], conversation: dict) -> bool:
    attached_any = False
    for selected_id in selected_conversation_ids:
        if selected_id == conversation.get("id"):
            continue
        try:
            indexed_conversation = ensure_conversation_structure(load_conversation(selected_id))
            index_path = create_conversation_index_file(indexed_conversation)
            display_name = f"Conversa indexada - {indexed_conversation.get('title', selected_id)}.md"
            if attach_existing_file_to_conversation(index_path, display_name, conversation):
                attached_any = True
        except Exception:
            continue
    return attached_any