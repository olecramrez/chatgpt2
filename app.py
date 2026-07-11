import re
from datetime import datetime
from html import escape
from pathlib import Path

import streamlit as st

from analysis_mode.analysis_service import BatchAnalysisService
from analysis_mode.models import AnalysisConfig
from config import (
    DEFAULT_MODEL,
    MAX_CONTEXT_TOKENS,
)
from llm import complete_response, stream_response
from conversation_manager import (
    create_conversation,
    save_conversation,
    load_conversation,
    list_conversations,
    delete_conversation,
    rename_conversation,
)
from document_manager import (
    save_uploaded_file,
    get_or_create_markdown,
    load_markdown_document,
    estimate_tokens,
)
from export_manager import (
    EXPORT_FORMATS,
    export_content,
    export_filename,
)


SYSTEM_PROMPT = (
    "Você é um assistente útil, claro e objetivo. "
    "Responda sempre em português do Brasil. "
    "Quando documentos estiverem anexados, use-os como fonte "
    "para responder às perguntas. "
    "Não invente informações que não estejam nos documentos. "
    "Quando uma informação não estiver disponível, diga isso claramente. "
    "Quando o usuário pedir um arquivo de saída, escreva o conteúdo final "
    "da forma mais limpa possível; o aplicativo cuidará da geração do arquivo."
)

MODEL_OPTIONS = [
    "gpt-4.1",
    "gpt-5.3-chat",
    "gpt-5.4",
    "deepseek-ai/DeepSeek-V4-Flash",
]

DOCUMENT_FILE_TYPES = [
    "pdf",
    "docx",
    "xlsx",
    "xls",
    "pptx",
    "txt",
    "md",
    "py",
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

st.set_page_config(
    page_title="Chatdie-Marcelo",
    page_icon="💬",
    layout="wide",
)


def apply_modern_theme() -> None:
    st.markdown(
        """
        <style>
            :root {
                --chatdie-bg: #f7f8fb;
                --chatdie-panel: #ffffff;
                --chatdie-border: #dfe3ea;
                --chatdie-text: #17202a;
                --chatdie-muted: #667085;
                --chatdie-accent: #155eef;
            }

            .stApp {
                background: #ffffff;
                color: var(--chatdie-text);
            }

            [data-testid="stSidebar"] {
                background: #ffffff;
                border-right: 1px solid var(--chatdie-border);
            }

            [data-testid="stSidebar"] h1 {
                font-size: 1.25rem;
                letter-spacing: 0;
            }

            [data-testid="stSidebar"] button {
                border-radius: 8px;
                border: 1px solid var(--chatdie-border);
                background: #ffffff;
            }

            [data-testid="stSidebar"] button .material-symbols-rounded {
                font-size: 1.05rem;
            }

            [data-testid="stSidebar"] button:hover {
                border-color: var(--chatdie-accent);
                color: var(--chatdie-accent);
            }

            [data-testid="stSidebar"] a {
                color: #344054;
                display: block;
                font-size: 0.9rem;
                line-height: 1.25;
                padding: 0.38rem 0.15rem;
                text-decoration: none;
            }

            [data-testid="stSidebar"] a:hover {
                color: var(--chatdie-accent);
                text-decoration: underline;
            }

            [data-testid="stSidebar"] button[kind="tertiary"] {
                background: transparent !important;
                border-color: transparent !important;
                color: #344054 !important;
                justify-content: flex-start;
                min-height: 1.35rem;
                padding: 0.02rem 0.15rem !important;
                text-align: left;
            }

            [data-testid="stSidebar"] button[kind="tertiary"]:hover {
                color: var(--chatdie-accent) !important;
                text-decoration: underline;
            }

            [data-testid="stSidebar"] [data-testid="stElementContainer"]:has(button[kind="tertiary"]) {
                margin-bottom: 0;
            }

            [data-testid="stSidebar"] details {
                border: 0;
                padding: 0;
            }

            [data-testid="stSidebar"] summary {
                font-size: 0.95rem;
                font-weight: 600;
                padding: 0.25rem 0;
            }

            .chatdie-current-link {
                display: block;
                color: var(--chatdie-accent);
                font-weight: 650;
                font-size: 0.9rem;
                line-height: 1.25;
                padding: 0.08rem 0.15rem;
            }

            [data-testid="stSidebar"] div[data-testid="column"]:last-child button {
                min-height: 2rem;
                padding: 0.1rem 0.35rem;
                color: #d92d20;
                border-color: transparent;
                background: transparent;
            }

            [data-testid="stSidebar"] div[data-testid="column"]:last-child button:hover {
                color: #b42318;
                border-color: #fecdca;
                background: #fff1f0;
            }

            .block-container {
                max-width: none;
                width: 100%;
                padding: 1.25rem 2rem 8rem;
            }

            .stMarkdown,
            .stText,
            [data-testid="stChatMessageContent"] {
                font-size: 0.94rem;
                line-height: 1.5;
            }

            p, li {
                font-size: 0.94rem;
                line-height: 1.5;
            }

            [data-testid="stMarkdownContainer"] {
                overflow-x: auto;
                max-width: 100%;
            }

            [data-testid="stMarkdownContainer"] table {
                display: table;
                width: 100%;
                max-width: 100%;
                min-width: 0;
                font-size: 0.82rem;
                line-height: 1.35;
                border-collapse: collapse;
                table-layout: auto;
            }

            [data-testid="stMarkdownContainer"] th,
            [data-testid="stMarkdownContainer"] td {
                padding: 0.35rem 0.5rem;
                max-width: 22rem;
                white-space: normal;
                overflow-wrap: anywhere;
                word-break: normal;
                border-color: var(--chatdie-border);
                vertical-align: top;
            }

            [data-testid="stMarkdownContainer"] th {
                background: #f1f4f9;
                position: sticky;
                top: 0;
            }

            [data-testid="stMarkdownContainer"] pre,
            [data-testid="stMarkdownContainer"] code {
                font-size: 0.82rem;
            }

            .main .block-container {
                padding-bottom: 9rem;
            }

            h1 {
                font-size: 1.35rem;
                letter-spacing: 0;
                margin-bottom: 0.2rem;
            }

            .chatdie-subtitle {
                color: var(--chatdie-muted);
                font-size: 0.86rem;
                margin: -0.1rem 0 0.9rem;
            }

            [data-testid="stChatMessage"] {
                background: transparent;
                border: 0;
                border-radius: 0;
                padding: 0.25rem 0;
                box-shadow: none;
                margin: 0.2rem 0 0.85rem;
            }

            [data-testid="stChatMessage"] [data-testid="chatAvatarIcon-user"],
            [data-testid="stChatMessage"] [data-testid="chatAvatarIcon-assistant"] {
                transform: scale(0.78);
            }

            [data-testid="stChatMessage"] [data-testid="stChatMessageAvatarUser"],
            [data-testid="stChatMessage"] [data-testid="stChatMessageAvatarAssistant"] {
                border-radius: 8px;
            }

            [data-testid="stChatMessageContent"] {
                max-width: none;
            }

            [data-testid="stChatInput"] {
                border-top: 1px solid var(--chatdie-border);
                background: rgba(255, 255, 255, 0.96);
                backdrop-filter: blur(12px);
            }

            [data-testid="stChatInput"] textarea {
                border-radius: 12px;
                border: 1px solid var(--chatdie-border);
                box-shadow: 0 8px 30px rgba(16, 24, 40, 0.08);
            }

            [data-testid="stFileUploader"] {
                border-radius: 10px;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


apply_modern_theme()


def get_current_question_timestamp() -> str:
    return datetime.now().strftime(
        QUESTION_TIMESTAMP_FORMAT
    )


def render_question_metadata(
    message: dict,
) -> None:
    timestamp = message.get("created_at")
    model = message.get("model")

    metadata_parts = [
        part
        for part in [
            timestamp,
            f"modelo: {model}" if model else "",
        ]
        if part
    ]

    if metadata_parts:
        st.caption(
            f"({' | '.join(metadata_parts)})"
        )


def export_conversation_to_markdown(
    conversation: dict,
) -> str:
    title = conversation.get(
        "title",
        "Conversa",
    )

    parts = [f"# {title}\n"]

    documents = conversation.get(
        "documents",
        [],
    )

    if documents:
        parts.append("## Documentos anexados\n")

        for document in documents:
            parts.append(
                f"- {document.get('name', 'Documento')}"
            )

    for message in conversation.get(
        "messages",
        [],
    ):
        role = message.get("role")
        content = message.get("content", "")

        if role == "system":
            continue

        if role == "user":
            parts.append(
                f"## Você\n\n{content}\n"
            )

        elif role == "assistant":
            parts.append(
                f"## Assistente\n\n{content}\n"
            )

    return "\n\n".join(parts)


def sanitize_export_filename(
    title: str,
) -> str:
    title = re.sub(
        r'[<>:"/\\|?*]',
        "_",
        title,
    )

    title = title.strip()

    return title or "conversa"


def start_new_conversation() -> None:
    conversation = create_conversation(
        SYSTEM_PROMPT
    )

    conversation["documents"] = []

    save_conversation(conversation)

    st.session_state.conversation = (
        conversation
    )


def ensure_conversation_structure(
    conversation: dict,
) -> dict:
    if "documents" not in conversation:
        conversation["documents"] = []

    if "messages" not in conversation:
        conversation["messages"] = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            }
        ]

    if "system_prompt" not in conversation:
        conversation["system_prompt"] = (
            SYSTEM_PROMPT
        )

    return conversation


def reset_file_uploader() -> None:
    st.session_state.uploader_version += 1


def remove_document(
    conversation: dict,
    document_index: int,
) -> None:
    documents = conversation.get(
        "documents",
        [],
    )

    if 0 <= document_index < len(documents):
        documents.pop(document_index)

    conversation["documents"] = documents

    save_conversation(conversation)

    st.session_state.conversation = (
        conversation
    )

    reset_file_uploader()


def clear_all_documents(
    conversation: dict,
) -> None:
    conversation["documents"] = []

    save_conversation(conversation)

    st.session_state.conversation = (
        conversation
    )

    reset_file_uploader()


def conversation_has_content(
    conversation: dict,
) -> bool:
    return any(
        message.get("role") != "system"
        for message in conversation.get(
            "messages",
            [],
        )
    ) or bool(
        conversation.get("documents")
    )


def fallback_conversation_title(
    conversation: dict,
) -> str:
    first_user_message = next(
        (
            message.get(
                "content",
                "",
            ).strip()
            for message
            in conversation.get(
                "messages",
                [],
            )
            if message.get("role")
            == "user"
            and message.get(
                "content",
                "",
            ).strip()
        ),
        "",
    )

    if not first_user_message:
        return "Nova conversa"

    title = re.sub(
        r"\s+",
        " ",
        first_user_message,
    ).strip()

    title = re.sub(
        r"^(ol[aá]|bom dia|boa tarde|boa noite|oi|ei)[,!.\s]*",
        "",
        title,
        flags=re.IGNORECASE,
    ).strip()

    return title[:50] or first_user_message[:50]


def generate_conversation_title(
    conversation: dict,
    model: str,
) -> str:
    visible_messages = [
        message
        for message
        in conversation.get(
            "messages",
            [],
        )
        if message.get("role")
        in {
            "user",
            "assistant",
        }
    ][-6:]

    if not visible_messages:
        return "Nova conversa"

    transcript = "\n".join(
        (
            f"{message.get('role')}: "
            f"{message.get('content', '')[:1200]}"
        )
        for message in visible_messages
    )

    title_prompt = [
        {
            "role": "system",
            "content": (
                "Crie um título curto em português do Brasil "
                "para identificar o tema desta conversa. "
                "Use no máximo 6 palavras. "
                "Não use aspas, ponto final nem prefixos."
            ),
        },
        {
            "role": "user",
            "content": transcript,
        },
    ]

    try:
        title = complete_response(
            messages=title_prompt,
            model=model,
            temperature=0.1,
        )
    except Exception:
        title = fallback_conversation_title(
            conversation
        )

    title = re.sub(
        r"[\n\r]+",
        " ",
        title,
    ).strip()

    title = title.strip("\"'“”‘’. ")

    return title[:60] or fallback_conversation_title(
        conversation
    )


def ensure_conversation_title(
    conversation: dict,
    model: str | None = None,
    force: bool = False,
) -> None:
    current_title = conversation.get(
        "title",
        "Nova conversa",
    )

    if (
        not force
        and current_title != "Nova conversa"
    ):
        return

    if model:
        conversation["title"] = (
            generate_conversation_title(
                conversation,
                model,
            )
        )
    else:
        conversation["title"] = (
            fallback_conversation_title(
                conversation
            )
        )

    save_conversation(conversation)


def reset_system_prompt(
    conversation: dict,
) -> None:
    conversation["system_prompt"] = SYSTEM_PROMPT

    for message in conversation.get(
        "messages",
        [],
    ):
        if message.get("role") == "system":
            message["content"] = SYSTEM_PROMPT
            break
    else:
        conversation.setdefault(
            "messages",
            [],
        ).insert(
            0,
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            },
        )

    save_conversation(conversation)


def update_system_prompt(
    conversation: dict,
    system_prompt: str,
) -> None:
    clean_prompt = system_prompt.strip()

    if not clean_prompt:
        clean_prompt = SYSTEM_PROMPT

    conversation["system_prompt"] = clean_prompt

    for message in conversation.get(
        "messages",
        [],
    ):
        if message.get("role") == "system":
            message["content"] = clean_prompt
            break
    else:
        conversation.setdefault(
            "messages",
            [],
        ).insert(
            0,
            {
                "role": "system",
                "content": clean_prompt,
            },
        )

    save_conversation(conversation)


def build_messages_for_llm(
    conversation: dict,
) -> list[dict]:
    messages = []

    system_prompt = conversation.get(
        "system_prompt",
        SYSTEM_PROMPT,
    )

    messages.append(
        {
            "role": "system",
            "content": system_prompt,
        }
    )

    documents = conversation.get(
        "documents",
        [],
    )

    if documents:
        document_parts = [
            (
                "A seguir estão os documentos anexados "
                "a esta conversa. Use-os como fonte quando "
                "forem relevantes para a pergunta do usuário."
            )
        ]

        for index, document in enumerate(
            documents,
            start=1,
        ):
            document_name = document.get(
                "name",
                f"Documento {index}",
            )

            markdown_path = document.get(
                "markdown_path",
                "",
            )

            try:
                markdown = load_markdown_document(
                    markdown_path
                )

                document_parts.append(
                    f"\n\n"
                    f"===== INÍCIO DO DOCUMENTO {index}: "
                    f"{document_name} =====\n\n"
                    f"{markdown}\n\n"
                    f"===== FIM DO DOCUMENTO {index}: "
                    f"{document_name} ====="
                )

            except Exception as error:
                document_parts.append(
                    f"\n\n"
                    f"Não foi possível carregar o documento "
                    f"{document_name}: {error}"
                )

        messages.append(
            {
                "role": "system",
                "content": "\n".join(
                    document_parts
                ),
            }
        )

    for message in conversation.get(
        "messages",
        [],
    ):
        role = message.get("role")

        if role == "system":
            continue

        messages.append(
            {
                "role": role,
                "content": message.get(
                    "content",
                    "",
                ),
            }
        )

    return messages


def calculate_context_tokens(
    conversation: dict,
) -> int:
    total = 0

    total += estimate_tokens(
        conversation.get(
            "system_prompt",
            SYSTEM_PROMPT,
        )
    )

    for document in conversation.get(
        "documents",
        [],
    ):
        total += document.get(
            "tokens_estimated",
            0,
        )

    for message in conversation.get(
        "messages",
        [],
    ):
        if message.get("role") == "system":
            continue

        total += estimate_tokens(
            message.get(
                "content",
                "",
            )
        )

    return total


def format_token_number(
    number: int,
) -> str:
    return f"{number:,}".replace(
        ",",
        ".",
    )


def render_conversation_link(
    item: dict,
    current_id: str,
) -> None:
    title = item.get(
        "title",
        "Sem título",
    )

    conversation_id = item["id"]

    if conversation_id == current_id:
        st.markdown(
            (
                "<span class='chatdie-current-link'>"
                f"{escape(title)}"
                "</span>"
            ),
            unsafe_allow_html=True,
        )
        return

    if st.button(
        title,
        key=f"open_{conversation_id}",
        type="tertiary",
        use_container_width=True,
    ):
        loaded_conversation = load_conversation(
            conversation_id
        )

        st.session_state.conversation = (
            ensure_conversation_structure(
                loaded_conversation
            )
        )

        reset_file_uploader()
        st.rerun()


def save_title_from_state(
    conversation_id: str,
    title_key: str,
) -> None:
    loaded_conversation = ensure_conversation_structure(
        load_conversation(conversation_id)
    )

    rename_conversation(
        loaded_conversation,
        st.session_state.get(
            title_key,
            "",
        ),
    )

    if (
        st.session_state.conversation.get("id")
        == conversation_id
    ):
        st.session_state.conversation = (
            loaded_conversation
        )


def extract_chat_submission(
    submission,
) -> tuple[str, list]:
    if not submission:
        return "", []

    if isinstance(submission, str):
        return submission, []

    text = getattr(submission, "text", "")
    files = getattr(submission, "files", [])

    if isinstance(submission, dict):
        text = submission.get("text", text)
        files = submission.get("files", files)

    return text or "", list(files or [])


def process_uploaded_files(
    uploaded_files: list,
    conversation: dict,
) -> bool:
    files_added = False

    for uploaded_file in uploaded_files:
        already_exists = any(
            document.get("name")
            == uploaded_file.name
            for document
            in conversation.get(
                "documents",
                [],
            )
        )

        if already_exists:
            st.info(
                f"O arquivo {uploaded_file.name} "
                f"já está anexado a esta conversa."
            )

            continue

        status = st.status(
            f"Processando {uploaded_file.name}...",
            expanded=True,
        )

        try:
            saved_path = save_uploaded_file(
                uploaded_file
            )

            (
                markdown,
                markdown_path,
                from_cache,
            ) = get_or_create_markdown(
                saved_path
            )

            tokens = estimate_tokens(
                markdown
            )

            conversation["documents"].append(
                {
                    "name": uploaded_file.name,
                    "original_path": str(
                        saved_path
                    ),
                    "markdown_path": str(
                        markdown_path
                    ),
                    "tokens_estimated": tokens,
                }
            )

            save_conversation(
                conversation
            )

            files_added = True

            source = (
                "cache existente"
                if from_cache
                else "nova conversão"
            )

            status.write(
                f"Origem: {source}."
            )

            status.write(
                f"Tokens estimados: "
                f"{format_token_number(tokens)}"
            )

            status.update(
                label=(
                    f"{uploaded_file.name} "
                    f"carregado"
                ),
                state="complete",
                expanded=False,
            )

        except Exception as error:
            status.update(
                label=(
                    f"Erro ao processar "
                    f"{uploaded_file.name}"
                ),
                state="error",
                expanded=True,
            )

            status.write(
                str(error)
            )

    if files_added:
        st.session_state.conversation = (
            conversation
        )

        reset_file_uploader()

    return files_added


def requested_export_extension(
    text: str,
) -> str:
    text = (text or "").lower()

    aliases = {
        "docx": ["docx", "word"],
        "pdf": ["pdf"],
        "xlsx": ["xlsx", "excel", "planilha"],
        "pptx": ["pptx", "powerpoint", "apresentação"],
        "md": ["markdown", ".md"],
        "txt": ["txt", "texto"],
        "csv": ["csv"],
    }

    for extension, terms in aliases.items():
        if any(term in text for term in terms):
            return extension

    return "docx"


def should_offer_export(
    text: str,
) -> bool:
    text = (text or "").lower()

    export_terms = [
        "arquivo",
        "baixar",
        "download",
        "docx",
        "pdf",
        "xlsx",
        "excel",
        "planilha",
        "pptx",
        "powerpoint",
        "csv",
        "markdown",
        ".md",
        "txt",
        "retorne em",
        "gere em",
        "salve em",
        "em formato",
    ]

    return any(
        term in text
        for term in export_terms
    )


def previous_user_message(
    messages: list[dict],
    message_index: int,
) -> str:
    for index in range(
        message_index - 1,
        -1,
        -1,
    ):
        message = messages[index]

        if message.get("role") == "user":
            return message.get(
                "content",
                "",
            )

    return ""


def render_export_controls(
    content: str,
    title: str,
    key_prefix: str,
    requested_extension: str,
    compact: bool = False,
) -> None:
    format_options = [
        format_item["extension"]
        for format_item in EXPORT_FORMATS
    ]

    default_index = (
        format_options.index(requested_extension)
        if requested_extension in format_options
        else 0
    )

    columns = st.columns(
        [1, 1],
        vertical_alignment="bottom",
    )

    with columns[0]:
        selected_extension = st.selectbox(
            "Formato",
            options=format_options,
            index=default_index,
            key=f"{key_prefix}_format",
            label_visibility="collapsed",
        )

    format_item = next(
        item
        for item in EXPORT_FORMATS
        if item["extension"] == selected_extension
    )

    with columns[1]:
        st.download_button(
            "Baixar",
            data=export_content(
                content,
                title,
                selected_extension,
            ),
            file_name=export_filename(
                title,
                selected_extension,
            ),
            mime=format_item["mime"],
            key=f"{key_prefix}_download",
            icon=":material/download:",
            use_container_width=True,
        )


def last_assistant_message(
    conversation: dict,
) -> tuple[int, str] | None:
    messages = conversation.get(
        "messages",
        [],
    )

    for index in range(
        len(messages) - 1,
        -1,
        -1,
    ):
        message = messages[index]

        if message.get("role") == "assistant":
            return (
                index,
                message.get(
                    "content",
                    "",
                ),
            )

    return None


def format_analysis_status(status: str) -> str:
    labels = {
        "pending": "pendente",
        "running": "em execucao",
        "partial": "parcial",
        "completed": "concluida",
        "failed": "falhou",
        "cancelled": "cancelada",
    }
    return labels.get(status, status or "pendente")


def analysis_config_from_manifest(manifest: dict) -> AnalysisConfig:
    return AnalysisConfig(
        model=manifest.get("model", st.session_state.model),
        model_context_limit=int(manifest.get("model_context_limit", 500_000)),
        target_batch_tokens=int(manifest.get("target_batch_tokens", 250_000)),
        max_output_tokens=int(manifest.get("max_output_tokens", 40_000)),
        safety_margin_tokens=int(manifest.get("safety_margin_tokens", 60_000)),
        max_batches=int(manifest.get("total_batches", manifest.get("max_batches", 10))),
        overlap_tokens=int(manifest.get("overlap_tokens", 2_000)),
        temperature=manifest.get("temperature", st.session_state.temperature),
    )


def render_analysis_downloads(analysis_dir: Path, manifest: dict) -> None:
    final_path = analysis_dir / "resposta_final.md"
    manifest_path = analysis_dir / "manifest.json"
    log_path = analysis_dir / "logs" / "execution.log"

    if final_path.exists():
        final_text = final_path.read_text(encoding="utf-8")
        st.markdown(final_text)
        st.download_button(
            "Baixar resposta final",
            data=final_text,
            file_name="resposta_final.md",
            mime="text/markdown",
            icon=":material/download:",
            use_container_width=True,
        )

    if manifest_path.exists():
        st.download_button(
            "Baixar manifest.json",
            data=manifest_path.read_text(encoding="utf-8"),
            file_name="manifest.json",
            mime="application/json",
            icon=":material/download:",
            use_container_width=True,
        )

    if log_path.exists():
        st.download_button(
            "Baixar logs",
            data=log_path.read_text(encoding="utf-8"),
            file_name="execution.log",
            mime="text/plain",
            icon=":material/download:",
            use_container_width=True,
        )

    service = BatchAnalysisService()
    package_path = service.package_analysis(analysis_dir)
    st.download_button(
        "Baixar pacote completo",
        data=package_path.read_bytes(),
        file_name=f"{manifest.get('analysis_id', 'analise')}.zip",
        mime="application/zip",
        icon=":material/archive:",
        use_container_width=True,
    )


def chunk_label(chunk) -> str:
    page = chunk.pagina if chunk.pagina is not None else "s/pag."
    return f"{chunk.chunk_id} | {chunk.arquivo} | pag. {page}"


def render_analysis_chat(
    service: BatchAnalysisService,
    analysis_dir: Path,
    config: AnalysisConfig,
) -> None:
    st.subheader("Perguntas sequenciais")
    st.caption(
        "Cada pergunta pode rodar novamente em lotes sobre todos os chunks, "
        "ou ficar restrita ao trecho/chunk selecionado e aos documentos adicionais."
    )

    messages = service.load_chat_messages(analysis_dir)
    for message in messages:
        with st.chat_message(
            message.get("role", "assistant"),
            avatar=(
                ":material/person:"
                if message.get("role") == "user"
                else ":material/smart_toy:"
            ),
        ):
            st.markdown(message.get("content", ""))

    focus_text = st.session_state.get("analysis_focus_text", "")
    if focus_text:
        with st.expander("Foco selecionado para a proxima pergunta", expanded=False):
            st.text_area(
                "Trecho/chunk em foco",
                value=focus_text,
                height=220,
                key="analysis_focus_preview",
            )
            if st.button(
                "Limpar foco",
                icon=":material/backspace:",
                use_container_width=True,
            ):
                st.session_state.analysis_focus_text = ""
                st.rerun()

    scope_options = {
        "Todos os lotes do chunks.jsonl": "all_batches",
        "Somente trecho/chunk selecionado": "focus",
        "Somente documentos adicionais": "extra_documents",
        "Trecho/chunk selecionado + documentos adicionais": "focus_and_extra",
    }
    default_scope = (
        "Somente trecho/chunk selecionado"
        if focus_text
        else "Todos os lotes do chunks.jsonl"
    )
    scope_label = st.radio(
        "Escopo da proxima pergunta",
        options=list(scope_options.keys()),
        index=list(scope_options.keys()).index(default_scope),
        horizontal=False,
    )

    question = st.chat_input(
        "Digite a pergunta sequencial...",
        key=f"analysis_chat_{analysis_dir.name}",
    )

    if question and question.strip():
        with st.chat_message("user", avatar=":material/person:"):
            st.markdown(question)

        with st.chat_message("assistant", avatar=":material/smart_toy:"):
            placeholder = st.empty()
            placeholder.markdown("_Executando pergunta no escopo selecionado..._")
            try:
                response = service.ask_scoped_batch_question(
                    analysis_dir=analysis_dir,
                    question=question.strip(),
                    config=config,
                    scope=scope_options[scope_label],
                    focus_text=focus_text,
                )
                placeholder.markdown(response)
            except Exception as error:
                placeholder.error(f"Erro na pergunta sequencial: {error}")

        st.rerun()


def render_chunk_browser(
    service: BatchAnalysisService,
    analysis_dir: Path,
) -> None:
    st.subheader("Navegador de lotes e chunks")

    batches = service.load_batches(analysis_dir)
    if not batches:
        st.info("Nenhum lote encontrado para esta analise.")
        return

    batch_options = {
        f"Lote {batch.batch_id} - {len(batch.chunks)} chunks": batch
        for batch in batches
    }
    selected_batch_label = st.selectbox(
        "Lote",
        options=list(batch_options.keys()),
    )
    batch = batch_options[selected_batch_label]

    search_text = st.text_input(
        "Filtrar chunks",
        placeholder="Busque por chunk, documento, pagina ou texto...",
    ).strip().lower()

    chunks = batch.chunks
    if search_text:
        chunks = [
            chunk
            for chunk in chunks
            if search_text in chunk.chunk_id.lower()
            or search_text in chunk.arquivo.lower()
            or search_text in str(chunk.pagina or "").lower()
            or search_text in chunk.texto.lower()
        ]

    if not chunks:
        st.warning("Nenhum chunk encontrado com esse filtro.")
        return

    chunk_options = {chunk_label(chunk): chunk for chunk in chunks}
    selected_chunk_label = st.selectbox(
        "Chunk",
        options=list(chunk_options.keys()),
    )
    chunk = chunk_options[selected_chunk_label]

    metadata_cols = st.columns(5)
    metadata_cols[0].metric("Lote", batch.batch_id)
    metadata_cols[1].metric("Ordem", chunk.ordem)
    metadata_cols[2].metric(
        "Pagina",
        chunk.pagina if chunk.pagina is not None else "n/i",
    )
    metadata_cols[3].metric("Documento", chunk.document_id[:24])
    metadata_cols[4].metric("Tokens", estimate_tokens(chunk.texto))

    selected_text = st.text_area(
        "Texto do chunk ou trecho editado para foco",
        value=chunk.texto,
        height=360,
    )

    focus_markdown = (
        f"## Foco selecionado\n\n"
        f"**Lote:** {batch.batch_id}\n\n"
        f"**Chunk:** {chunk.chunk_id}\n\n"
        f"**Documento:** {chunk.arquivo}\n\n"
        f"**Documento ID:** {chunk.document_id}\n\n"
        f"**Pagina:** {chunk.pagina if chunk.pagina is not None else 'nao informada'}\n\n"
        f"**Ordem:** {chunk.ordem}\n\n"
        f"### Trecho\n\n{selected_text}"
    )

    action_cols = st.columns(3)
    with action_cols[0]:
        if st.button(
            "Usar como foco no chat",
            icon=":material/center_focus_strong:",
            use_container_width=True,
        ):
            st.session_state.analysis_focus_text = focus_markdown
            st.success("Foco definido para a proxima pergunta.")

    with action_cols[1]:
        st.download_button(
            "Baixar trecho",
            data=focus_markdown,
            file_name=f"{chunk.chunk_id}.md",
            mime="text/markdown",
            icon=":material/download:",
            use_container_width=True,
        )

    with action_cols[2]:
        if st.button(
            "Limpar foco atual",
            icon=":material/backspace:",
            use_container_width=True,
        ):
            st.session_state.analysis_focus_text = ""
            st.rerun()


def render_extra_documents(
    service: BatchAnalysisService,
    analysis_dir: Path,
    manifest: dict,
) -> None:
    st.subheader("Documentos adicionais")
    st.caption(
        "Os documentos adicionados aqui ficam vinculados a esta analise e podem "
        "ser usados nas perguntas posteriores do chat."
    )

    extra_files = st.file_uploader(
        "Adicionar documentos",
        type=DOCUMENT_FILE_TYPES,
        accept_multiple_files=True,
        key=f"extra_docs_{analysis_dir.name}",
    )

    if extra_files:
        if st.button(
            "Processar documentos adicionais",
            icon=":material/upload_file:",
            use_container_width=True,
        ):
            with st.status("Convertendo documentos adicionais...", expanded=True):
                for uploaded in extra_files:
                    try:
                        saved_path = save_uploaded_file(uploaded)
                        markdown, _, _ = get_or_create_markdown(saved_path)
                        service.save_extra_document(
                            analysis_dir=analysis_dir,
                            filename=uploaded.name,
                            content=uploaded.getvalue(),
                            markdown=markdown,
                        )
                        st.write(f"Documento processado: {uploaded.name}")
                    except Exception as error:
                        st.error(f"Erro em {uploaded.name}: {error}")
            st.rerun()

    current_manifest = service.list_analyses()
    current = next(
        (
            item
            for item in current_manifest
            if item.get("_path") == str(analysis_dir)
        ),
        manifest,
    )
    docs = current.get("extra_documents", [])
    if not docs:
        st.info("Nenhum documento adicional vinculado.")
        return

    for doc in docs:
        with st.expander(doc.get("filename", "Documento")):
            st.caption(
                f"Tokens estimados: {format_token_number(doc.get('tokens_estimated', 0))}\n\n"
                f"Adicionado em: {doc.get('created_at', '')}"
            )
            markdown_path = analysis_dir / doc.get("markdown_path", "")
            if markdown_path.exists():
                markdown = markdown_path.read_text(encoding="utf-8", errors="ignore")
                st.download_button(
                    "Baixar Markdown convertido",
                    data=markdown,
                    file_name=f"{Path(doc.get('filename', 'documento')).stem}.md",
                    mime="text/markdown",
                    icon=":material/download:",
                    use_container_width=True,
                    key=f"download_extra_{doc.get('filename')}_{doc.get('created_at')}",
                )
                with st.expander("Previa do conteudo"):
                    st.markdown(markdown[:20_000])


def render_analysis_history(service: BatchAnalysisService) -> None:
    st.subheader("Analises anteriores")
    analyses = service.list_analyses()

    if not analyses:
        st.caption("Nenhuma analise anterior encontrada.")
        return

    for item in analyses[:12]:
        title = item.get("source_file", "chunks.jsonl")
        status = format_analysis_status(item.get("status", "pending"))
        created_at = item.get("created_at", "")
        completed = len(item.get("completed_batches", []))
        total = item.get("total_batches", 0)

        with st.expander(f"{created_at} - {title} - {status}"):
            st.caption(
                f"Modelo: {item.get('model', '')}\n\n"
                f"Lotes: {completed}/{total}\n\n"
                f"Tarefa: {str(item.get('user_instruction', ''))[:240]}"
            )
            if st.button(
                "Abrir / continuar",
                key=f"open_analysis_{item.get('analysis_id')}",
                icon=":material/folder_open:",
                use_container_width=True,
            ):
                st.session_state.selected_analysis_dir = item["_path"]
                st.rerun()


def render_batch_analysis_page() -> None:
    service = BatchAnalysisService()

    st.title("Analise integral por lotes")
    st.markdown(
        "Processa todos os chunks validos, salva resultados parciais em Markdown "
        "e consolida uma resposta final rastreavel."
    )

    with st.sidebar:
        st.divider()
        render_analysis_history(service)

    selected_dir = st.session_state.get("selected_analysis_dir")
    if selected_dir:
        analysis_dir = Path(selected_dir)
        manifest_path = analysis_dir / "manifest.json"

        if manifest_path.exists():
            manifest = service.list_analyses()
            current = next(
                (
                    item
                    for item in manifest
                    if item.get("_path") == str(analysis_dir)
                ),
                {},
            )
            st.subheader("Analise selecionada")
            st.write(f"Arquivo: {current.get('source_file', '')}")
            st.write(
                f"Status: {format_analysis_status(current.get('status', 'pending'))}"
            )
            st.write(
                f"Lotes concluidos: {len(current.get('completed_batches', []))} "
                f"de {current.get('total_batches', 0)}"
            )

            columns = st.columns(3)
            config = analysis_config_from_manifest(current)

            with columns[0]:
                if st.button(
                    "Continuar analise",
                    icon=":material/play_arrow:",
                    use_container_width=True,
                    disabled=current.get("status") == "completed",
                ):
                    with st.status("Executando lotes pendentes...", expanded=True):
                        progress_bar = st.progress(0)
                        try:
                            def update_progress(event, batch_id, total_batches, message):
                                st.write(message)
                                if total_batches and event.startswith("batch_"):
                                    progress_bar.progress(
                                        min(batch_id / total_batches, 1.0)
                                    )

                            updated = service.run_analysis_with_progress(
                                analysis_dir,
                                config,
                                progress_callback=update_progress,
                            )
                            st.session_state.selected_analysis_dir = str(analysis_dir)
                            st.success(
                                "Analise atualizada: "
                                f"{format_analysis_status(updated.get('status', ''))}"
                            )
                        except Exception as error:
                            st.error(f"Erro na analise: {error}")
                    st.rerun()

            with columns[1]:
                if st.button(
                    "Reprocessar consolidacao",
                    icon=":material/refresh:",
                    use_container_width=True,
                    disabled=bool(current.get("pending_batches")),
                ):
                    with st.status("Consolidando novamente...", expanded=True):
                        try:
                            service.consolidate(analysis_dir, config)
                            st.success("Consolidacao concluida.")
                        except Exception as error:
                            st.error(f"Erro na consolidacao: {error}")
                    st.rerun()

            with columns[2]:
                if st.button(
                    "Fechar analise",
                    icon=":material/close:",
                    use_container_width=True,
                ):
                    st.session_state.selected_analysis_dir = None
                    st.rerun()

            result_tab, chat_tab, chunks_tab, docs_tab = st.tabs(
                [
                    "Resultado",
                    "Chat",
                    "Chunks",
                    "Documentos adicionais",
                ]
            )

            with result_tab:
                render_analysis_downloads(analysis_dir, current)

            with chat_tab:
                render_analysis_chat(service, analysis_dir, config)

            with chunks_tab:
                render_chunk_browser(service, analysis_dir)

            with docs_tab:
                render_extra_documents(service, analysis_dir, current)

            st.divider()

    uploaded_file = st.file_uploader(
        "Arquivo principal chunks.jsonl",
        type=["jsonl"],
        accept_multiple_files=False,
    )

    user_instruction = st.text_area(
        "O que voce deseja analisar?",
        height=160,
        placeholder=(
            "Ex.: Analise integralmente o processo e identifique riscos, "
            "inconsistencias, lacunas documentais e possiveis descumprimentos."
        ),
    )

    with st.expander("Exemplos de instrucao"):
        st.markdown(
            "- Analise integralmente o processo e identifique fragilidades na instrucao processual.\n"
            "- Identifique riscos, inconsistencias, lacunas documentais e possiveis descumprimentos normativos.\n"
            "- Elabore uma analise tecnica do processo, preservando as referencias documentais."
        )

    st.subheader("Configuracao")

    basic_cols = st.columns(4)
    with basic_cols[0]:
        model = st.selectbox(
            "Modelo",
            options=MODEL_OPTIONS,
            index=(
                MODEL_OPTIONS.index(st.session_state.model)
                if st.session_state.model in MODEL_OPTIONS
                else 0
            ),
        )
    with basic_cols[1]:
        target_batch_tokens = st.number_input(
            "Tokens por lote",
            min_value=50_000,
            max_value=400_000,
            value=250_000,
            step=25_000,
        )
    with basic_cols[2]:
        max_batches = st.number_input(
            "Maximo de lotes",
            min_value=1,
            max_value=120,
            value=100,
            step=1,
            help=(
                "Use 5 a 10 para arquivos menores. Para arquivos grandes, "
                "aumente este teto para permitir a analise integral sem descartar chunks."
            ),
        )
    with basic_cols[3]:
        use_overlap = st.checkbox("Sobreposicao", value=True)

    advanced = st.checkbox("Usar configuracao avancada", value=False)
    if advanced:
        adv_cols = st.columns(4)
        with adv_cols[0]:
            model_context_limit = st.number_input(
                "Limite de contexto",
                min_value=100_000,
                max_value=1_000_000,
                value=500_000,
                step=25_000,
            )
        with adv_cols[1]:
            max_output_tokens = st.number_input(
                "Max. saida",
                min_value=4_000,
                max_value=100_000,
                value=40_000,
                step=4_000,
            )
        with adv_cols[2]:
            safety_margin_tokens = st.number_input(
                "Margem seguranca",
                min_value=10_000,
                max_value=150_000,
                value=60_000,
                step=10_000,
            )
        with adv_cols[3]:
            temperature = st.number_input(
                "Temperatura",
                min_value=0.0,
                max_value=1.0,
                value=float(st.session_state.temperature),
                step=0.1,
            )
    else:
        model_context_limit = 500_000
        max_output_tokens = 40_000
        safety_margin_tokens = 60_000
        temperature = st.session_state.temperature

    overlap_tokens = (
        st.number_input(
            "Tokens de sobreposicao",
            min_value=0,
            max_value=20_000,
            value=2_000 if use_overlap else 0,
            step=500,
            disabled=not use_overlap,
        )
        if use_overlap
        else 0
    )

    config = AnalysisConfig(
        model=model,
        model_context_limit=int(model_context_limit),
        target_batch_tokens=int(target_batch_tokens),
        max_output_tokens=int(max_output_tokens),
        safety_margin_tokens=int(safety_margin_tokens),
        max_batches=int(max_batches),
        overlap_tokens=int(overlap_tokens),
        temperature=float(temperature) if temperature is not None else None,
    )

    if not uploaded_file:
        st.info("Carregue um arquivo chunks.jsonl para pre-visualizar os lotes.")
        return

    content = uploaded_file.getvalue()

    try:
        with st.status("Preparando arquivo para analise...", expanded=True) as status:
            st.write("Lendo arquivo enviado...")
            st.write("Validando JSONL e normalizando chunks...")
            validation = service.validate_input(content)
            st.write(
                f"Chunks validos encontrados: {len(validation.chunks)}. "
                "Calculando lotes por tokens..."
            )
            batches, prompt_tokens, effective_limit = service.prepare_batches(
                validation.chunks,
                config,
                user_instruction or "Analise integralmente o conteudo documental.",
            )
            st.write(f"Preview pronto: {len(batches)} lotes.")
            status.update(
                label="Arquivo preparado para analise.",
                state="complete",
                expanded=False,
            )
    except Exception as error:
        st.error(f"Nao foi possivel preparar a analise: {error}")
        st.info(
            "Isso normalmente significa que o arquivo e grande demais para o "
            "teto de lotes escolhido. Aumente o campo 'Maximo de lotes' para "
            "o numero informado na mensagem, ou aumente 'Tokens por lote' se "
            "o modelo realmente suportar mais contexto. Nenhum chunk e "
            "selecionado por relevancia ou descartado automaticamente."
        )
        return

    total_chars = sum(len(chunk.texto) for chunk in validation.chunks)
    total_tokens = sum(count for count in [sum(batch.estimated_tokens for batch in batches)])

    metric_cols = st.columns(6)
    metric_cols[0].metric("Linhas", validation.raw_line_count)
    metric_cols[1].metric("Chunks validos", len(validation.chunks))
    metric_cols[2].metric("Documentos", len({chunk.document_id for chunk in validation.chunks}))
    metric_cols[3].metric("Caracteres", f"{total_chars:,}".replace(",", "."))
    metric_cols[4].metric("Tokens estimados", f"{total_tokens:,}".replace(",", "."))
    metric_cols[5].metric("Lotes", len(batches))

    if validation.issues:
        with st.expander(
            f"Problemas de validacao ({len(validation.issues)})",
            expanded=validation.invalid_count > 0,
        ):
            for issue in validation.issues[:100]:
                st.caption(
                    f"Linha {issue.line_number}: {issue.level} | "
                    f"{issue.code} | {issue.message}"
                )
            if len(validation.issues) > 100:
                st.caption("Exibindo os primeiros 100 problemas.")

    st.subheader("Pre-visualizacao dos lotes")
    st.caption(
        f"Tokens do prompt fixo: {format_token_number(prompt_tokens)} | "
        f"Limite efetivo por lote: {format_token_number(effective_limit)}"
    )

    for batch in batches:
        with st.expander(
            f"Lote {batch.batch_id}: "
            f"{format_token_number(batch.estimated_tokens)} tokens, "
            f"{len(batch.chunks)} chunks"
        ):
            st.write(f"Primeiro chunk: {batch.first_chunk_id}")
            st.write(f"Ultimo chunk: {batch.last_chunk_id}")
            st.write("Documentos: " + ", ".join(batch.documents[:20]))

    can_start = bool(user_instruction.strip()) and validation.chunks
    if st.button(
        "Iniciar analise integral",
        icon=":material/play_arrow:",
        type="primary",
        use_container_width=True,
        disabled=not can_start,
    ):
        with st.status("Criando analise e executando lotes...", expanded=True):
            progress_bar = st.progress(0)
            try:
                analysis_dir, manifest = service.create_analysis(
                    content=content,
                    filename=uploaded_file.name,
                    user_instruction=user_instruction.strip(),
                    config=config,
                    reuse_compatible=True,
                )
                st.write(f"Analise: {manifest.get('analysis_id')}")

                def update_progress(event, batch_id, total_batches, message):
                    st.write(message)
                    if total_batches and event.startswith("batch_"):
                        progress_bar.progress(min(batch_id / total_batches, 1.0))

                updated = service.run_analysis_with_progress(
                    analysis_dir,
                    config,
                    progress_callback=update_progress,
                )
                st.session_state.selected_analysis_dir = str(analysis_dir)
                st.success(
                    "Analise finalizada: "
                    f"{format_analysis_status(updated.get('status', ''))}"
                )
            except Exception as error:
                st.error(f"Erro na execucao: {error}")
        st.rerun()


if "conversation" not in st.session_state:
    start_new_conversation()

if "model" not in st.session_state:
    st.session_state.model = (
        DEFAULT_MODEL
    )

if "temperature" not in st.session_state:
    st.session_state.temperature = 0.2

if "uploader_version" not in st.session_state:
    st.session_state.uploader_version = 0

conversation = ensure_conversation_structure(
    st.session_state.conversation
)

st.session_state.conversation = (
    conversation
)

if "app_mode" not in st.session_state:
    st.session_state.app_mode = "Conversa"

with st.sidebar:
    st.session_state.app_mode = st.radio(
        "Modo",
        options=[
            "Conversa",
            "Analise integral por lotes",
        ],
        index=(
            1
            if st.session_state.app_mode == "Analise integral por lotes"
            else 0
        ),
    )

if st.session_state.app_mode == "Analise integral por lotes":
    render_batch_analysis_page()
    st.stop()


with st.sidebar:
    top_model_options = list(MODEL_OPTIONS)

    if st.session_state.model not in top_model_options:
        top_model_options.append(st.session_state.model)

    st.session_state.model = st.selectbox(
        "Modelo",
        options=top_model_options,
        index=top_model_options.index(st.session_state.model),
    )

    if st.session_state.model in {"deepseek-ai/DeepSeek-V4-Flash"}:
        st.info(
            "O modelo roda em GPU no ambiente autorizado. "
            "Por isso, o Chat tem bandeira verde para uso com dados sensiveis."
        )

    st.divider()

    if st.button(
        "Nova conversa",
        icon=":material/add:",
        use_container_width=True,
    ):
        if conversation_has_content(
            conversation
        ):
            ensure_conversation_title(
                conversation,
                model=st.session_state.model,
            )
            start_new_conversation()

        reset_file_uploader()
        st.rerun()

    with st.expander(
        "Conversas",
        expanded=True,
    ):
        conversations = [
            item
            for item in list_conversations()
            if item.get(
                "message_count",
                0,
            )
            > 0
        ]

        for item in conversations:
            render_conversation_link(
                item,
                conversation["id"],
            )

    st.subheader("Conversa atual")

    title_key = f"title_{conversation['id']}"

    new_title = st.text_input(
        "Título",
        value=conversation.get(
            "title",
            "Nova conversa",
        ),
        key=title_key,
        on_change=save_title_from_state,
        args=(
            conversation["id"],
            title_key,
        ),
    )

    if st.button(
        "Excluir conversa",
        icon=":material/delete:",
        use_container_width=True,
    ):
        delete_conversation(
            conversation["id"]
        )

        start_new_conversation()
        reset_file_uploader()

        st.rerun()

    st.subheader("Downloads")

    latest_assistant = last_assistant_message(
        conversation
    )

    if latest_assistant:
        latest_index, latest_content = latest_assistant

        st.caption("Última resposta")

        prompt_for_format = previous_user_message(
            conversation.get(
                "messages",
                [],
            ),
            latest_index,
        )

        render_export_controls(
            content=latest_content,
            title=(
                f"ultima_resposta_"
                f"{conversation['id']}"
            ),
            key_prefix=(
                f"sidebar_last_"
                f"{conversation['id']}_"
                f"{latest_index}"
            ),
            requested_extension=(
                requested_export_extension(
                    prompt_for_format
                )
            ),
        )
    else:
        st.caption(
            "A última resposta aparecerá aqui."
        )

    export_markdown = (
        export_conversation_to_markdown(
            conversation
        )
    )

    export_name = sanitize_export_filename(
        conversation.get(
            "title",
            "conversa",
        )
    )

    st.caption("Conversa inteira")

    st.download_button(
        "Baixar conversa",
        data=export_markdown,
        file_name=f"{export_name}.md",
        mime="text/markdown",
        icon=":material/download:",
        use_container_width=True,
    )

    st.divider()

    st.subheader("Documentos")

    documents = conversation.get(
        "documents",
        [],
    )

    if documents:
        for index, document in enumerate(
            documents
        ):
            document_name = document.get(
                "name",
                "Documento",
            )

            document_tokens = document.get(
                "tokens_estimated",
                0,
            )

            column_info, column_remove = (
                st.columns(
                    [5, 1],
                    vertical_alignment="center",
                )
            )

            with column_info:
                st.caption(
                    f"**{document_name}**\n\n"
                    f"{format_token_number(document_tokens)} "
                    f"tokens estimados"
                )

            with column_remove:
                if st.button(
                    "X",
                    key=(
                        f"remove_document_"
                        f"{conversation['id']}_"
                        f"{index}"
                    ),
                    help=(
                        f"Remover {document_name}"
                    ),
                ):
                    remove_document(
                        conversation,
                        index,
                    )

                    st.rerun()

        if st.button(
            "Remover todos os documentos",
            icon=":material/delete_sweep:",
            use_container_width=True,
            type="secondary",
        ):
            clear_all_documents(
                conversation
            )

            st.rerun()

    else:
        st.caption(
            "Nenhum documento anexado."
        )

    context_tokens = (
        calculate_context_tokens(
            conversation
        )
    )

    context_percentage = min(
        context_tokens
        / MAX_CONTEXT_TOKENS,
        1.0,
    )

    st.progress(
        context_percentage
    )

    st.caption(
        f"Contexto estimado: "
        f"{format_token_number(context_tokens)} / "
        f"{format_token_number(MAX_CONTEXT_TOKENS)} tokens"
    )

    if context_percentage >= 0.9:
        st.warning(
            "O contexto está próximo do limite "
            "máximo do modelo."
        )

    elif context_percentage >= 0.75:
        st.info(
            "O contexto já utiliza mais de 75% "
            "do limite disponível."
        )

    st.divider()

    st.subheader("Configurações")

    st.session_state.temperature = st.slider(
        "Temperatura",
        min_value=0.0,
        max_value=1.0,
        value=st.session_state.temperature,
        step=0.1,
    )

    st.subheader("Prompt")

    prompt_key = f"system_prompt_{conversation['id']}"

    edited_system_prompt = st.text_area(
        "Prompt do sistema",
        value=conversation.get(
            "system_prompt",
            SYSTEM_PROMPT,
        ),
        key=prompt_key,
        height=180,
    )

    prompt_columns = st.columns(2)

    with prompt_columns[0]:
        if st.button(
            "Salvar prompt",
            icon=":material/save:",
            use_container_width=True,
        ):
            update_system_prompt(
                conversation,
                edited_system_prompt,
            )

            st.session_state.conversation = (
                conversation
            )

            st.rerun()

    with prompt_columns[1]:
        if st.button(
            "Restaurar",
            icon=":material/refresh:",
            use_container_width=True,
        ):
            reset_system_prompt(
                conversation
            )

            st.session_state.conversation = (
                conversation
            )

            st.rerun()


st.title(
    conversation.get(
        "title",
        "Chatdie-Marcelo",
    )
)

st.markdown(
    (
        "<div class='chatdie-subtitle'>"
        "Converse normalmente ou anexe documentos pela caixa de mensagem."
        "</div>"
    ),
    unsafe_allow_html=True,
)


conversation_messages = conversation.get(
    "messages",
    [],
)

for message_index, message in enumerate(
    conversation_messages
):
    if message.get("role") == "system":
        continue

    role = message.get(
        "role",
        "assistant",
    )

    avatar = (
        ":material/person:"
        if role == "user"
        else ":material/smart_toy:"
    )

    with st.chat_message(
        role,
        avatar=avatar,
    ):
        st.markdown(
            message.get(
                "content",
                "",
            )
        )

        if role == "user":
            render_question_metadata(
                message
            )


chat_submission = st.chat_input(
    "Digite sua mensagem...",
    accept_file="multiple",
    file_type=DOCUMENT_FILE_TYPES,
    key=(
        f"chat_input_"
        f"{conversation['id']}_"
        f"{st.session_state.uploader_version}"
    ),
)

prompt, uploaded_files = extract_chat_submission(
    chat_submission
)

if uploaded_files:
    files_added = process_uploaded_files(
        uploaded_files,
        conversation,
    )

    if files_added and not prompt.strip():
        st.rerun()


if prompt.strip():
    prompt = prompt.strip()
    question_timestamp = (
        get_current_question_timestamp()
    )
    question_model = st.session_state.model

    conversation["messages"].append(
        {
            "role": "user",
            "content": prompt,
            "created_at": question_timestamp,
            "model": question_model,
        }
    )

    save_conversation(
        conversation
    )

    with st.chat_message(
        "user",
        avatar=":material/person:",
    ):
        st.markdown(prompt)
        st.caption(
            f"({question_timestamp} | modelo: {question_model})"
        )

    messages_for_llm = (
        build_messages_for_llm(
            conversation
        )
    )

    with st.chat_message(
        "assistant",
        avatar=":material/smart_toy:",
    ):
        placeholder = st.empty()
        response_text = ""
        placeholder.markdown(
            "_Processando pergunta..._"
        )

        try:
            for delta in stream_response(
                messages=messages_for_llm,
                model=(
                    st.session_state.model
                ),
                temperature=(
                    st.session_state.temperature
                ),
            ):
                response_text += delta

                placeholder.markdown(
                    response_text + "|"
                )

            placeholder.markdown(
                response_text
            )

        except Exception as error:
            response_text = (
                "Erro ao chamar o modelo: "
                f"{error}"
            )

            placeholder.error(
                response_text
            )

    conversation["messages"].append(
        {
            "role": "assistant",
            "content": response_text,
        }
    )

    ensure_conversation_title(
        conversation,
        model=st.session_state.model,
    )

    save_conversation(
        conversation
    )

    st.session_state.conversation = (
        conversation
    )

    st.rerun()
