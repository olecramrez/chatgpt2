from pathlib import Path

from django.contrib import messages
from django.contrib.messages import get_messages
from django.http import FileResponse, Http404, HttpRequest, HttpResponse, HttpResponseRedirect, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods

from conversation_manager import (
	create_conversation,
	delete_conversation,
	list_conversations,
	load_conversation,
	rename_conversation,
	save_conversation,
)
from document_manager import load_markdown_metadata, save_uploaded_file, set_mistral_ocr_mode
from export_manager import EXPORT_FORMATS, export_content, export_filename
from lia_client import GPT_REASONING_MODELS, REASONING_EFFORT_OPTIONS
from config import get_api_key_status, save_project_api_keys

from .services import (
	CONTEXT_METER_MAX_TOKENS,
	DEFAULT_AUTOMATIC_TOKEN_MANAGEMENT,
	DEFAULT_FILE_SPLIT_LABEL,
	DOCUMENT_FILE_TYPES,
	FILE_SPLIT_TOKEN_OPTIONS,
	MODEL_OPTIONS,
	OCR_BACKEND_LABELS,
	OCR_MODE_OPTIONS,
	SYSTEM_PROMPT,
	attach_conversation_indexes,
	build_messages_for_llm,
	calculate_output_token_budget,
	clear_all_documents,
	conversation_has_content,
	delete_last_question_and_answer,
	ensure_conversation_structure,
	ensure_conversation_title,
	export_conversation_to_markdown,
	format_message_metadata,
	format_token_number,
	get_current_question_timestamp,
	get_current_vdi_user,
	last_assistant_message,
	previous_user_message,
	process_uploaded_files,
	remove_document,
	requested_conversation_export_extension,
	requested_export_extension,
	set_all_documents_enabled,
	set_document_enabled,
)
from llm import complete_response

from .templatetags.webchat_extras import render_markdown


def _get_active_conversation_id(request: HttpRequest) -> str | None:
	return request.session.get("active_conversation_id")


def _set_active_conversation_id(request: HttpRequest, conversation_id: str) -> None:
	request.session["active_conversation_id"] = conversation_id


def _get_current_conversation(request: HttpRequest, conversation_id: str | None = None) -> dict:
	selected_id = conversation_id or _get_active_conversation_id(request)

	if selected_id:
		try:
			conversation = ensure_conversation_structure(load_conversation(selected_id))
			save_conversation(conversation)
			_set_active_conversation_id(request, conversation["id"])
			return conversation
		except FileNotFoundError:
			pass

	conversation = create_conversation(SYSTEM_PROMPT)
	conversation = ensure_conversation_structure(conversation)
	save_conversation(conversation)
	_set_active_conversation_id(request, conversation["id"])
	return conversation


def _bool_from_post(request: HttpRequest, key: str) -> bool:
	value = request.POST.get(key, "")
	return str(value).lower() in {"1", "true", "on", "yes"}


def _get_sidebar_state(request: HttpRequest) -> dict:
	model = request.session.get("model")
	if model not in MODEL_OPTIONS:
		model = MODEL_OPTIONS[0]

	reasoning_effort = request.session.get("reasoning_effort", "low")
	if reasoning_effort not in REASONING_EFFORT_OPTIONS:
		reasoning_effort = "low"

	ocr_mode = request.session.get("document_ocr_mode", "mistral")
	if ocr_mode not in OCR_MODE_OPTIONS.values():
		ocr_mode = "mistral"

	temperature = request.session.get("temperature", 0.2)
	try:
		temperature = float(temperature)
	except (TypeError, ValueError):
		temperature = 0.2

	split_large_file = _bool_from_post(request, "split_large_file") if request.method == "POST" and "split_large_file" in request.POST else bool(request.session.get("split_large_file", False))
	index_previous_conversations = _bool_from_post(request, "index_previous_conversations") if request.method == "POST" and "index_previous_conversations" in request.POST else bool(request.session.get("index_previous_conversations", False))
	automatic_token_management = _bool_from_post(request, "automatic_token_management") if request.method == "POST" and "automatic_token_management" in request.POST else bool(request.session.get("automatic_token_management", DEFAULT_AUTOMATIC_TOKEN_MANAGEMENT))
	file_split_max_tokens = request.session.get(
		"file_split_max_tokens",
		FILE_SPLIT_TOKEN_OPTIONS[DEFAULT_FILE_SPLIT_LABEL],
	)

	if file_split_max_tokens not in FILE_SPLIT_TOKEN_OPTIONS.values():
		file_split_max_tokens = FILE_SPLIT_TOKEN_OPTIONS[DEFAULT_FILE_SPLIT_LABEL]

	request.session["model"] = model
	request.session["reasoning_effort"] = reasoning_effort
	request.session["document_ocr_mode"] = ocr_mode
	request.session["temperature"] = temperature
	request.session["split_large_file"] = split_large_file
	request.session["index_previous_conversations"] = index_previous_conversations
	request.session["automatic_token_management"] = automatic_token_management
	request.session["file_split_max_tokens"] = file_split_max_tokens
	set_mistral_ocr_mode(ocr_mode)

	return {
		"model": model,
		"reasoning_effort": reasoning_effort,
		"document_ocr_mode": ocr_mode,
		"temperature": temperature,
		"split_large_file": split_large_file,
		"index_previous_conversations": index_previous_conversations,
		"automatic_token_management": automatic_token_management,
		"file_split_max_tokens": file_split_max_tokens,
	}


def _update_sidebar_preferences(request: HttpRequest) -> None:
	if "model" in request.POST:
		selected_model = request.POST.get("model")
		if selected_model in MODEL_OPTIONS:
			request.session["model"] = selected_model

	if "document_ocr_mode" in request.POST:
		selected_ocr_mode = request.POST.get("document_ocr_mode")
		if selected_ocr_mode in OCR_MODE_OPTIONS.values():
			request.session["document_ocr_mode"] = selected_ocr_mode
			set_mistral_ocr_mode(selected_ocr_mode)

	if "reasoning_effort" in request.POST:
		selected_reasoning = request.POST.get("reasoning_effort")
		if selected_reasoning in REASONING_EFFORT_OPTIONS:
			request.session["reasoning_effort"] = selected_reasoning

	if "temperature" in request.POST:
		raw_temperature = request.POST.get("temperature")
		try:
			temperature = float(raw_temperature)
		except (TypeError, ValueError):
			temperature = 0.2
		request.session["temperature"] = min(max(temperature, 0.0), 1.0)

	if "split_large_file" in request.POST or "file_split_max_tokens" in request.POST:
		request.session["split_large_file"] = _bool_from_post(request, "split_large_file")

	if "index_previous_conversations" in request.POST:
		request.session["index_previous_conversations"] = _bool_from_post(request, "index_previous_conversations")

	if "automatic_token_management" in request.POST:
		request.session["automatic_token_management"] = _bool_from_post(request, "automatic_token_management")

	if "file_split_max_tokens" in request.POST:
		selected_split_label = request.POST.get("file_split_max_tokens")
		if selected_split_label in FILE_SPLIT_TOKEN_OPTIONS:
			request.session["file_split_max_tokens"] = FILE_SPLIT_TOKEN_OPTIONS[selected_split_label]


def _resolve_output_limit(conversation: dict, sidebar_state: dict, messages_for_llm: list[dict]) -> tuple[int | None, dict[str, int | bool]]:
	token_budget = calculate_output_token_budget(conversation, sidebar_state["model"], messages=messages_for_llm)
	if not sidebar_state["automatic_token_management"]:
		return None, token_budget
	if token_budget["available_output_tokens"] <= 0:
		raise ValueError(
			"O contexto de entrada ocupa toda a janela disponivel do modelo selecionado. Remova parte do historico ou dos documentos antes de enviar."
		)
	return int(token_budget["available_output_tokens"]), token_budget


def _save_api_keys_from_request(request: HttpRequest) -> list[str]:
	lia_api_key = (request.POST.get("lia_api_key") or "").strip()
	lia_gpt_api_key = (request.POST.get("lia_gpt_api_key") or "").strip()
	return save_project_api_keys(
		lia_api_key=lia_api_key,
		lia_gpt_api_key=lia_gpt_api_key,
	)


def _conversation_url(conversation_id: str) -> str:
	return reverse("webchat:conversation", args=[conversation_id])


def _download_url(kind: str, conversation_id: str, payload: str) -> str:
	return reverse("webchat:download", args=[kind, conversation_id, payload])


def _redirect_current(conversation: dict) -> HttpResponseRedirect:
	return redirect("webchat:conversation", conversation["id"])


def _serialize_flash_messages(request: HttpRequest) -> list[dict[str, str]]:
	return [
		{
			"tags": message.tags or "info",
			"text": str(message),
		}
		for message in get_messages(request)
	]


def _resolve_download_extension(raw_extension: str | None, fallback: str) -> str:
	valid_extensions = {item["extension"] for item in EXPORT_FORMATS}
	if raw_extension in valid_extensions:
		return str(raw_extension)
	return fallback


def _handle_chat_action(request: HttpRequest, conversation: dict) -> HttpResponseRedirect:
	attachment_only_mode = _bool_from_post(request, "attachment_only_mode")
	prompt = (request.POST.get("prompt") or request.POST.get("prompt_snapshot") or "").strip()
	uploaded_files = list(request.FILES.getlist("documents"))

	if attachment_only_mode:
		prompt = ""

	sidebar_state = _get_sidebar_state(request)

	if uploaded_files:
		try:
			files_added = process_uploaded_files(
				uploaded_files=uploaded_files,
				conversation=conversation,
				split_large_file=sidebar_state["split_large_file"],
				split_limit=sidebar_state["file_split_max_tokens"],
			)
		except Exception as error:
			messages.error(request, str(error))
			return _redirect_current(conversation)

		if files_added and not prompt:
			messages.success(request, "Arquivos anexados com sucesso.")

	if not prompt:
		return _redirect_current(conversation)

	question_model = sidebar_state["model"]
	question_reasoning = sidebar_state["reasoning_effort"] if question_model in GPT_REASONING_MODELS else None

	conversation["messages"].append(
		{
			"role": "user",
			"content": prompt,
			"created_at": get_current_question_timestamp(),
			"user": get_current_vdi_user(),
			"model": question_model,
			"reasoning_effort": question_reasoning,
		}
	)
	save_conversation(conversation)

	try:
		messages_for_llm = build_messages_for_llm(conversation)
		max_output_tokens, token_budget = _resolve_output_limit(conversation, sidebar_state, messages_for_llm)
		response_text = complete_response(
			messages=messages_for_llm,
			model=question_model,
			temperature=sidebar_state["temperature"],
			reasoning_effort=question_reasoning,
			max_output_tokens=max_output_tokens,
		)
	except Exception as error:
		response_text = f"Erro ao chamar o modelo: {error}"
		messages.error(request, response_text)

	conversation["messages"].append(
		{
			"role": "assistant",
			"content": response_text,
		}
	)
	ensure_conversation_title(conversation, model=question_model)
	save_conversation(conversation)
	return _redirect_current(conversation)


def _handle_chat_action_json(request: HttpRequest, conversation: dict) -> JsonResponse:
	attachment_only_mode = _bool_from_post(request, "attachment_only_mode")
	prompt = (request.POST.get("prompt") or request.POST.get("prompt_snapshot") or "").strip()
	uploaded_files = list(request.FILES.getlist("documents"))

	if attachment_only_mode:
		prompt = ""

	sidebar_state = _get_sidebar_state(request)
	files_added = False

	if uploaded_files:
		try:
			files_added = process_uploaded_files(
				uploaded_files=uploaded_files,
				conversation=conversation,
				split_large_file=sidebar_state["split_large_file"],
				split_limit=sidebar_state["file_split_max_tokens"],
			)
		except Exception as error:
			messages.error(request, str(error))
			context = _build_context(request, conversation)
			return JsonResponse(
				{
					"ok": False,
					"conversationId": conversation["id"],
					"flashMessages": _serialize_flash_messages(request),
					"bootstrap": context["frontend_bootstrap"],
				}
			)

		if files_added and not prompt:
			messages.success(request, "Arquivos anexados com sucesso.")

	if prompt:
		question_model = sidebar_state["model"]
		question_reasoning = sidebar_state["reasoning_effort"] if question_model in GPT_REASONING_MODELS else None

		conversation["messages"].append(
			{
				"role": "user",
				"content": prompt,
				"created_at": get_current_question_timestamp(),
				"user": get_current_vdi_user(),
				"model": question_model,
				"reasoning_effort": question_reasoning,
			}
		)
		save_conversation(conversation)

		try:
			messages_for_llm = build_messages_for_llm(conversation)
			max_output_tokens, token_budget = _resolve_output_limit(conversation, sidebar_state, messages_for_llm)
			response_text = complete_response(
				messages=messages_for_llm,
				model=question_model,
				temperature=sidebar_state["temperature"],
				reasoning_effort=question_reasoning,
				max_output_tokens=max_output_tokens,
			)
		except Exception as error:
			response_text = f"Erro ao chamar o modelo: {error}"
			messages.error(request, response_text)

		conversation["messages"].append(
			{
				"role": "assistant",
				"content": response_text,
			}
		)
		ensure_conversation_title(conversation, model=question_model)
		save_conversation(conversation)

	context = _build_context(request, conversation)
	return JsonResponse(
		{
			"ok": True,
			"conversationId": conversation["id"],
			"filesAdded": files_added,
			"flashMessages": _serialize_flash_messages(request),
			"bootstrap": context["frontend_bootstrap"],
		}
	)


def _handle_sidebar_update_json(request: HttpRequest, conversation: dict) -> JsonResponse:
	_update_sidebar_preferences(request)
	context = _build_context(request, conversation)
	return JsonResponse(
		{
			"ok": True,
			"conversationId": conversation["id"],
			"flashMessages": _serialize_flash_messages(request),
			"bootstrap": context["frontend_bootstrap"],
		}
	)


def _handle_document_action_json(request: HttpRequest, conversation: dict) -> JsonResponse:
	action = request.POST.get("action", "")

	if action == "toggle_document":
		try:
			document_index = int(request.POST.get("document_index", "-1"))
		except ValueError:
			document_index = -1
		set_document_enabled(conversation, document_index, _bool_from_post(request, "enabled"))

	elif action == "set_all_documents_enabled":
		set_all_documents_enabled(conversation, _bool_from_post(request, "enabled"))

	elif action == "remove_document":
		try:
			document_index = int(request.POST.get("document_index", "-1"))
		except ValueError:
			document_index = -1
		remove_document(conversation, document_index)

	elif action == "clear_documents":
		clear_all_documents(conversation)

	else:
		return JsonResponse({"ok": False, "error": "Acao de documento invalida."}, status=400)

	context = _build_context(request, conversation)
	return JsonResponse(
		{
			"ok": True,
			"conversationId": conversation["id"],
			"flashMessages": _serialize_flash_messages(request),
			"bootstrap": context["frontend_bootstrap"],
		}
	)


def _handle_conversation_action_json(request: HttpRequest, conversation: dict) -> JsonResponse:
	action = request.POST.get("action", "")

	if action == "new_conversation":
		if conversation_has_content(conversation):
			ensure_conversation_title(conversation, model=request.session.get("model"))
		conversation = create_conversation(SYSTEM_PROMPT)
		_set_active_conversation_id(request, conversation["id"])

	elif action == "rename_conversation":
		rename_conversation(conversation, request.POST.get("title", ""))

	elif action == "delete_conversation":
		delete_conversation(conversation["id"])
		conversation = create_conversation(SYSTEM_PROMPT)
		_set_active_conversation_id(request, conversation["id"])

	elif action == "delete_last_exchange":
		if delete_last_question_and_answer(conversation):
			messages.success(request, "Última pergunta e resposta removidas.")

	elif action == "index_conversations":
		selected_ids = request.POST.getlist("indexed_conversation_ids")
		attached_any = attach_conversation_indexes(selected_ids, conversation)
		if attached_any:
			messages.success(request, "Conversas indexadas e anexadas.")

	elif action == "save_api_keys":
		try:
			saved_keys = _save_api_keys_from_request(request)
		except ValueError as error:
			messages.error(request, str(error))
		except OSError as error:
			messages.error(request, f"Nao foi possivel salvar o .env: {error}")
		else:
			messages.success(request, f"Chaves salvas no .env: {', '.join(saved_keys)}")

	else:
		return JsonResponse({"ok": False, "error": "Acao de conversa invalida."}, status=400)

	context = _build_context(request, conversation)
	return JsonResponse(
		{
			"ok": True,
			"conversationId": conversation["id"],
			"flashMessages": _serialize_flash_messages(request),
			"bootstrap": context["frontend_bootstrap"],
		}
	)


def _handle_action(request: HttpRequest, conversation: dict) -> HttpResponseRedirect:
	action = request.POST.get("action", "")

	if action == "update_sidebar":
		_update_sidebar_preferences(request)
		return _redirect_current(conversation)

	if action == "new_conversation":
		if conversation_has_content(conversation):
			ensure_conversation_title(conversation, model=request.session.get("model"))
		new_conversation = create_conversation(SYSTEM_PROMPT)
		_set_active_conversation_id(request, new_conversation["id"])
		return _redirect_current(new_conversation)

	if action == "rename_conversation":
		rename_conversation(conversation, request.POST.get("title", ""))
		return _redirect_current(conversation)

	if action == "delete_conversation":
		delete_conversation(conversation["id"])
		replacement = create_conversation(SYSTEM_PROMPT)
		_set_active_conversation_id(request, replacement["id"])
		return _redirect_current(replacement)

	if action == "delete_last_exchange":
		if delete_last_question_and_answer(conversation):
			messages.success(request, "Última pergunta e resposta removidas.")
		return _redirect_current(conversation)

	if action == "save_api_keys":
		try:
			saved_keys = _save_api_keys_from_request(request)
		except ValueError as error:
			messages.error(request, str(error))
		except OSError as error:
			messages.error(request, f"Nao foi possivel salvar o .env: {error}")
		else:
			messages.success(request, f"Chaves salvas no .env: {', '.join(saved_keys)}")
		return _redirect_current(conversation)

	if action == "toggle_document":
		try:
			document_index = int(request.POST.get("document_index", "-1"))
		except ValueError:
			document_index = -1
		set_document_enabled(conversation, document_index, _bool_from_post(request, "enabled"))
		return _redirect_current(conversation)

	if action == "set_all_documents_enabled":
		set_all_documents_enabled(conversation, _bool_from_post(request, "enabled"))
		return _redirect_current(conversation)

	if action == "remove_document":
		try:
			document_index = int(request.POST.get("document_index", "-1"))
		except ValueError:
			document_index = -1
		remove_document(conversation, document_index)
		return _redirect_current(conversation)

	if action == "clear_documents":
		clear_all_documents(conversation)
		return _redirect_current(conversation)

	if action == "index_conversations":
		selected_ids = request.POST.getlist("indexed_conversation_ids")
		attached_any = attach_conversation_indexes(selected_ids, conversation)
		if attached_any:
			messages.success(request, "Conversas indexadas e anexadas.")
		return _redirect_current(conversation)

	if action == "chat_submit":
		return _handle_chat_action(request, conversation)

	return _redirect_current(conversation)


def _build_conversation_list() -> list[dict]:
	return [
		item
		for item in list_conversations()
		if item.get("message_count", 0) > 0
	]


def _build_downloads_context(conversation: dict) -> dict:
	latest_assistant = last_assistant_message(conversation)
	conversation_markdown = export_conversation_to_markdown(conversation)
	conversation_export_request = requested_conversation_export_extension(conversation.get("messages", []))
	conversation_extension = conversation_export_request[0] if conversation_export_request else "md"

	latest_download = None
	if latest_assistant:
		latest_index, latest_content = latest_assistant
		latest_extension = requested_export_extension(
			previous_user_message(conversation.get("messages", []), latest_index)
		)
		latest_download = {
			"content": latest_content,
			"extension": latest_extension,
			"url": _download_url("answer", conversation["id"], str(latest_index)),
		}

	return {
		"latest": latest_download,
		"conversation": {
			"extension": conversation_extension,
			"url": _download_url("conversation", conversation["id"], conversation_extension),
			"content": conversation_markdown,
		},
	}


def _conversation_messages_for_template(conversation: dict) -> list[dict]:
	items = []
	for index, message in enumerate(conversation.get("messages", [])):
		if message.get("role") == "system":
			continue
		content = message.get("content", "")
		items.append(
			{
				"index": index,
				"role": message.get("role", "assistant"),
				"content": content,
				"rendered_html": str(render_markdown(content)),
				"metadata": format_message_metadata(message),
			}
		)
	return items


def _document_display_data(conversation: dict) -> list[dict]:
	documents = []
	for index, document in enumerate(conversation.get("documents", [])):
		document_backend = document.get("extraction_backend", "")
		document_note = document.get("extraction_note", "")
		markdown_path = document.get("markdown_path", "")
		if markdown_path and not document_backend:
			metadata = load_markdown_metadata(Path(markdown_path))
			document_backend = metadata.get("backend", "")
			document_note = metadata.get("note", "")
			document["extraction_backend"] = document_backend
			document["extraction_note"] = document_note
			save_conversation(conversation)

		documents.append(
			{
				"index": index,
				"name": document.get("name", "Documento"),
				"enabled": bool(document.get("enabled", True)),
				"tokens_estimated": format_token_number(document.get("tokens_estimated", 0)),
				"backend_label": OCR_BACKEND_LABELS.get(document_backend, document_backend or "Sem info"),
				"note": document_note,
			}
		)
	return documents


def _build_frontend_bootstrap(
	request: HttpRequest,
	conversation: dict,
	*,
	conversation_messages: list[dict],
	conversations: list[dict],
	indexable_conversations: list[dict],
	document_items: list[dict],
	downloads_context: dict,
	sidebar_state: dict,
	token_budget: dict,
	context_percentage: float,
) -> dict:
	latest_download = downloads_context.get("latest")
	conversation_download = downloads_context.get("conversation", {})
	flash_messages = [
		{
			"tags": message.tags or "info",
			"text": str(message),
		}
		for message in get_messages(request)
	]

	return {
		"csrfToken": get_token(request),
		"flashMessages": flash_messages,
		"api": {
			"chatSubmitUrl": reverse("webchat:chat_submit_json", args=[conversation.get("id", "")]),
			"sidebarUpdateUrl": reverse("webchat:sidebar_update_json", args=[conversation.get("id", "")]),
			"documentActionUrl": reverse("webchat:document_action_json", args=[conversation.get("id", "")]),
			"conversationActionUrl": reverse("webchat:conversation_action_json", args=[conversation.get("id", "")]),
			"conversationBootstrapUrl": reverse("webchat:conversation_bootstrap_json", args=[conversation.get("id", "")]),
		},
		"conversation": {
			"id": conversation.get("id", ""),
			"title": conversation.get("title", "Chat CGENE"),
			"url": _conversation_url(conversation.get("id", "")),
		},
		"messages": conversation_messages,
		"conversations": [
			{
				**item,
				"url": _conversation_url(item.get("id", "")),
			}
			for item in conversations
		],
		"indexableConversations": indexable_conversations,
		"documents": document_items,
		"downloads": {
			"latest": {
				"extension": latest_download.get("extension"),
				"url": latest_download.get("url"),
			} if latest_download else None,
			"conversation": {
				"extension": conversation_download.get("extension"),
				"url": conversation_download.get("url"),
			},
		},
		"sidebar": {
			"apiKeys": get_api_key_status(),
			"model": sidebar_state["model"],
			"reasoningEffort": sidebar_state["reasoning_effort"],
			"documentOcrMode": sidebar_state["document_ocr_mode"],
			"temperature": sidebar_state["temperature"],
			"automaticTokenManagement": sidebar_state["automatic_token_management"],
			"showReasoning": sidebar_state["model"] in GPT_REASONING_MODELS,
			"splitLargeFile": sidebar_state["split_large_file"],
			"indexPreviousConversations": sidebar_state["index_previous_conversations"],
			"fileSplitMaxTokens": sidebar_state["file_split_max_tokens"],
			"selectedSplitLabel": next(
				(
					label
					for label, value in FILE_SPLIT_TOKEN_OPTIONS.items()
					if value == sidebar_state["file_split_max_tokens"]
				),
				DEFAULT_FILE_SPLIT_LABEL,
			),
			"models": MODEL_OPTIONS,
			"reasoningOptions": REASONING_EFFORT_OPTIONS,
			"ocrModeOptions": [
				{"label": label, "value": value}
				for label, value in OCR_MODE_OPTIONS.items()
			],
			"fileSplitTokenOptions": [
				{"label": label, "value": value}
				for label, value in FILE_SPLIT_TOKEN_OPTIONS.items()
			],
		},
		"ui": {
			"title": conversation.get("title", "Chat CGENE"),
			"currentConversationId": conversation.get("id", ""),
			"hasLastAssistantMessage": bool(conversation_messages and conversation_messages[-1].get("role") == "assistant"),
			"contextTokens": format_token_number(token_budget["input_tokens"]),
			"contextWindowTokens": format_token_number(token_budget["context_window_tokens"]),
			"remainingWindowTokens": format_token_number(token_budget["remaining_window_tokens"]),
			"calculatedOutputTokens": format_token_number(token_budget["available_output_tokens"]),
			"modelMaxOutputTokens": format_token_number(token_budget["model_max_output_tokens"]),
			"contextPercentage": int(context_percentage * 100),
			"contextNearLimit": context_percentage >= 0.9,
			"contextWarning": 0.75 <= context_percentage < 0.9,
			"automaticTokenManagement": sidebar_state["automatic_token_management"],
			"outputReduced": bool(token_budget["output_reduced"]),
			"inputExceedsWindow": bool(token_budget["input_exceeds_window"]),
			"downloadsFormatOptions": [item["extension"] for item in EXPORT_FORMATS],
		},
	}


def _build_context(request: HttpRequest, conversation: dict) -> dict:
	sidebar_state = _get_sidebar_state(request)
	conversations = _build_conversation_list()
	current_model = sidebar_state["model"]
	current_reasoning = sidebar_state["reasoning_effort"]
	messages_for_budget = build_messages_for_llm(conversation)
	token_budget = calculate_output_token_budget(conversation, current_model, messages=messages_for_budget)
	context_tokens = int(token_budget["input_tokens"])
	context_limit = max(int(token_budget["context_window_tokens"]), 1)
	context_percentage = min(context_tokens / context_limit, 1.0)
	downloads_context = _build_downloads_context(conversation)
	conversation_messages = _conversation_messages_for_template(conversation)
	document_items = _document_display_data(conversation)

	indexable_conversations = [
		item
		for item in conversations
		if item.get("id") != conversation["id"]
	]
	frontend_bootstrap = _build_frontend_bootstrap(
		request,
		conversation,
		conversation_messages=conversation_messages,
		conversations=conversations,
		indexable_conversations=indexable_conversations,
		document_items=document_items,
		downloads_context=downloads_context,
		sidebar_state=sidebar_state,
		token_budget=token_budget,
		context_percentage=context_percentage,
	)

	return {
		"conversation": conversation,
		"conversation_messages": conversation_messages,
		"has_last_assistant_message": bool(conversation_messages and conversation_messages[-1].get("role") == "assistant"),
		"conversations": conversations,
		"indexable_conversations": indexable_conversations,
		"documents": document_items,
		"document_count": len(document_items),
		"downloads_context": downloads_context,
		"model_options": MODEL_OPTIONS,
		"ocr_mode_options": OCR_MODE_OPTIONS,
		"reasoning_options": REASONING_EFFORT_OPTIONS,
		"selected_model": current_model,
		"selected_reasoning_effort": current_reasoning,
		"show_reasoning": current_model in GPT_REASONING_MODELS,
		"temperature": sidebar_state["temperature"],
		"split_large_file": sidebar_state["split_large_file"],
		"index_previous_conversations": sidebar_state["index_previous_conversations"],
		"automatic_token_management": sidebar_state["automatic_token_management"],
		"file_split_token_options": FILE_SPLIT_TOKEN_OPTIONS,
		"selected_split_label": next(
			(
				label
				for label, value in FILE_SPLIT_TOKEN_OPTIONS.items()
				if value == sidebar_state["file_split_max_tokens"]
			),
			DEFAULT_FILE_SPLIT_LABEL,
		),
		"selected_ocr_mode": sidebar_state["document_ocr_mode"],
		"current_conversation_id": conversation["id"],
		"context_tokens": format_token_number(context_tokens),
		"context_limit_tokens": format_token_number(context_limit),
		"remaining_window_tokens": format_token_number(token_budget["remaining_window_tokens"]),
		"calculated_output_tokens": format_token_number(token_budget["available_output_tokens"]),
		"model_max_output_tokens": format_token_number(token_budget["model_max_output_tokens"]),
		"context_percentage": int(context_percentage * 100),
		"context_near_limit": context_percentage >= 0.9,
		"context_warning": 0.75 <= context_percentage < 0.9,
		"output_reduced": bool(token_budget["output_reduced"]),
		"input_exceeds_window": bool(token_budget["input_exceeds_window"]),
		"downloads_format_options": [item["extension"] for item in EXPORT_FORMATS],
		"frontend_bootstrap": frontend_bootstrap,
	}


@require_http_methods(["GET", "POST"])
def conversation_view(request: HttpRequest, conversation_id: str | None = None) -> HttpResponse:
	conversation = _get_current_conversation(request, conversation_id)
	_set_active_conversation_id(request, conversation["id"])

	if request.method == "POST":
		return _handle_action(request, conversation)

	context = _build_context(request, conversation)
	return render(request, "webchat/chat_layout.html", context)


@require_http_methods(["GET"])
def conversation_bootstrap_json_view(request: HttpRequest, conversation_id: str) -> JsonResponse:
	conversation = _get_current_conversation(request, conversation_id)
	_set_active_conversation_id(request, conversation["id"])
	context = _build_context(request, conversation)
	return JsonResponse(
		{
			"ok": True,
			"conversationId": conversation["id"],
			"bootstrap": context["frontend_bootstrap"],
		}
	)


@require_http_methods(["POST"])
def chat_submit_json_view(request: HttpRequest, conversation_id: str) -> JsonResponse:
	conversation = _get_current_conversation(request, conversation_id)
	_set_active_conversation_id(request, conversation["id"])
	return _handle_chat_action_json(request, conversation)


@require_http_methods(["POST"])
def sidebar_update_json_view(request: HttpRequest, conversation_id: str) -> JsonResponse:
	conversation = _get_current_conversation(request, conversation_id)
	_set_active_conversation_id(request, conversation["id"])
	return _handle_sidebar_update_json(request, conversation)


@require_http_methods(["POST"])
def document_action_json_view(request: HttpRequest, conversation_id: str) -> JsonResponse:
	conversation = _get_current_conversation(request, conversation_id)
	_set_active_conversation_id(request, conversation["id"])
	return _handle_document_action_json(request, conversation)


@require_http_methods(["POST"])
def conversation_action_json_view(request: HttpRequest, conversation_id: str) -> JsonResponse:
	conversation = _get_current_conversation(request, conversation_id)
	_set_active_conversation_id(request, conversation["id"])
	return _handle_conversation_action_json(request, conversation)


@require_http_methods(["GET"])
def download_view(request: HttpRequest, kind: str, conversation_id: str, payload: str) -> HttpResponse:
	try:
		conversation = ensure_conversation_structure(load_conversation(conversation_id))
	except FileNotFoundError as error:
		raise Http404(str(error)) from error

	if kind == "answer":
		try:
			message_index = int(payload)
		except ValueError as error:
			raise Http404("Resposta inválida.") from error
		messages_list = conversation.get("messages", [])
		if message_index < 0 or message_index >= len(messages_list):
			raise Http404("Resposta não encontrada.")
		message = messages_list[message_index]
		if message.get("role") != "assistant":
			raise Http404("Mensagem não é uma resposta do assistente.")
		default_extension = requested_export_extension(
			previous_user_message(messages_list, message_index)
		)
		extension = _resolve_download_extension(request.GET.get("extension"), default_extension)
		title = f"ultima_resposta_{conversation_id}"
		content = message.get("content", "")
	elif kind == "conversation":
		extension = _resolve_download_extension(request.GET.get("extension"), payload)
		title = conversation.get("title", "conversa")
		content = export_conversation_to_markdown(conversation)
	else:
		raise Http404("Download inválido.")

	data = export_content(content, title, extension)
	filename = export_filename(title, extension)
	response = HttpResponse(data, content_type=next((item["mime"] for item in EXPORT_FORMATS if item["extension"] == extension), "application/octet-stream"))
	response["Content-Disposition"] = f'attachment; filename="{filename}"'
	return response
