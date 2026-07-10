import json
import re
import uuid
from datetime import datetime
from pathlib import Path

from config import CONVERSATIONS_DIR


CONVERSATIONS_DIR.mkdir(
    exist_ok=True
)


def _conversation_path(
    conversation_id: str,
) -> Path:
    return (
        CONVERSATIONS_DIR
        / f"{conversation_id}.json"
    )


def create_conversation(
    system_prompt: str,
) -> dict:
    now = datetime.now().isoformat(
        timespec="seconds"
    )

    conversation = {
        "id": uuid.uuid4().hex[:8],
        "title": "Nova conversa",
        "created_at": now,
        "updated_at": now,
        "system_prompt": system_prompt,
        "documents": [],
        "messages": [
            {
                "role": "system",
                "content": system_prompt,
            }
        ],
    }

    save_conversation(
        conversation
    )

    return conversation


def save_conversation(
    conversation: dict,
) -> None:
    conversation["updated_at"] = (
        datetime.now().isoformat(
            timespec="seconds"
        )
    )

    path = _conversation_path(
        conversation["id"]
    )

    with open(
        path,
        "w",
        encoding="utf-8",
    ) as file:
        json.dump(
            conversation,
            file,
            ensure_ascii=False,
            indent=4,
        )


def load_conversation(
    conversation_id: str,
) -> dict:
    path = _conversation_path(
        conversation_id
    )

    if not path.exists():
        raise FileNotFoundError(
            f"Conversa não encontrada: "
            f"{conversation_id}"
        )

    with open(
        path,
        "r",
        encoding="utf-8",
    ) as file:
        return json.load(file)


def list_conversations() -> list[dict]:
    conversations = []

    for file in (
        CONVERSATIONS_DIR.glob(
            "*.json"
        )
    ):
        try:
            with open(
                file,
                "r",
                encoding="utf-8",
            ) as json_file:
                data = json.load(
                    json_file
                )

            visible_messages = [
                message
                for message in data.get(
                    "messages",
                    [],
                )
                if message.get("role")
                != "system"
            ]

            title = data.get(
                "title",
                "Sem título",
            )

            if (
                title == "Nova conversa"
                and visible_messages
            ):
                first_user_message = next(
                    (
                        message.get(
                            "content",
                            "",
                        )
                        for message
                        in visible_messages
                        if message.get("role")
                        == "user"
                    ),
                    "",
                ).strip()

                if first_user_message:
                    title = re.sub(
                        r"\s+",
                        " ",
                        first_user_message,
                    ).strip()

                    title = re.sub(
                        (
                            r"^(ol[aá]|bom dia|boa tarde|"
                            r"boa noite|oi|ei)[,!.\s]*"
                        ),
                        "",
                        title,
                        flags=re.IGNORECASE,
                    ).strip()

                    title = (
                        title
                        or first_user_message
                    )[:50]

            conversations.append(
                {
                    "id": data["id"],
                    "title": title,
                    "updated_at": data.get(
                        "updated_at",
                        "",
                    ),
                    "message_count": len(visible_messages),
                }
            )

        except (
            OSError,
            json.JSONDecodeError,
            KeyError,
        ):
            continue

    conversations.sort(
        key=lambda item: item.get(
            "updated_at",
            "",
        ),
        reverse=True,
    )

    return conversations


def delete_conversation(
    conversation_id: str,
) -> None:
    path = _conversation_path(
        conversation_id
    )

    if path.exists():
        path.unlink()


def rename_conversation(
    conversation: dict,
    title: str,
) -> None:
    clean_title = title.strip()

    conversation["title"] = (
        clean_title
        or "Nova conversa"
    )

    save_conversation(
        conversation
    )
