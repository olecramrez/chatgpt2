from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from conversation_manager import create_conversation

from webchat.services import calculate_output_token_budget
from webchat.views import SYSTEM_PROMPT
from lia_client import _extract_context_length_retry_limit


class AutomaticTokenManagementTests(TestCase):
	def test_gpt_54_budget_respects_model_limits(self):
		budget = calculate_output_token_budget(
			conversation={"system_prompt": "s", "documents": [], "messages": []},
			model="gpt-5.4",
			messages=[{"role": "user", "content": "Teste curto"}],
		)

		self.assertEqual(budget["max_input_tokens"], 922_000)
		self.assertEqual(budget["context_window_tokens"], 1_050_000)
		self.assertEqual(budget["model_max_output_tokens"], 128_000)
		self.assertLessEqual(budget["available_output_tokens"], 128_000)
		self.assertLessEqual(budget["available_output_tokens"], budget["safe_remaining_window_tokens"])

	def test_deepseek_budget_respects_model_limits(self):
		budget = calculate_output_token_budget(
			conversation={"system_prompt": "s", "documents": [], "messages": []},
			model="deepseek-ai/DeepSeek-V4-Flash",
			messages=[{"role": "user", "content": "Teste curto"}],
		)

		self.assertEqual(budget["max_input_tokens"], 1_000_000)
		self.assertEqual(budget["context_window_tokens"], 1_000_000)
		self.assertEqual(budget["model_max_output_tokens"], 384_000)
		self.assertLessEqual(budget["available_output_tokens"], 384_000)
		self.assertLessEqual(budget["available_output_tokens"], budget["safe_remaining_window_tokens"])
		self.assertGreaterEqual(budget["remaining_window_tokens"], budget["safe_remaining_window_tokens"])

	def test_gpt_56_budget_uses_input_cap_distinct_from_context_window(self):
		budget = calculate_output_token_budget(
			conversation={"system_prompt": "s", "documents": [], "messages": []},
			model="gpt-5.6-luna",
			messages=[{"role": "user", "content": "Teste curto"}],
		)

		self.assertEqual(budget["max_input_tokens"], 922_000)
		self.assertEqual(budget["context_window_tokens"], 1_050_000)
		self.assertEqual(budget["model_max_output_tokens"], 128_000)
		self.assertGreater(budget["remaining_window_tokens"], budget["remaining_input_tokens"])
		self.assertLessEqual(budget["available_output_tokens"], budget["safe_remaining_window_tokens"])

	def test_context_retry_limit_uses_api_reported_input_tokens(self):
		retry_limit = _extract_context_length_retry_limit(
			"This model's maximum context length is 500000 tokens. However, you requested 174259 output tokens and your prompt contains at least 325742 input tokens, for a total of at least 500001 tokens.",
			174_259,
		)

		self.assertEqual(retry_limit, 174_226)


class AutomaticTokenManagementViewTests(TestCase):
	def setUp(self):
		self.conversation = create_conversation(SYSTEM_PROMPT)

	@patch("webchat.views.complete_response")
	def test_checkbox_disabled_keeps_current_behavior(self, complete_response_mock):
		complete_response_mock.return_value = "Resposta simples"

		response = self.client.post(
			reverse("webchat:chat_submit_json", args=[self.conversation["id"]]),
			{
				"prompt": "Teste curto",
			},
		)

		self.assertEqual(response.status_code, 200)
		_, call_kwargs = complete_response_mock.call_args
		self.assertIsNone(call_kwargs["max_output_tokens"])

	@patch("webchat.views.complete_response")
	def test_checkbox_enabled_sends_maximum_available_output(self, complete_response_mock):
		complete_response_mock.return_value = "Resposta simples"

		session = self.client.session
		session["automatic_token_management"] = True
		session["model"] = "gpt-5.4"
		session.save()

		response = self.client.post(
			reverse("webchat:chat_submit_json", args=[self.conversation["id"]]),
			{
				"prompt": "Teste curto",
			},
		)

		self.assertEqual(response.status_code, 200)
		_, call_kwargs = complete_response_mock.call_args
		self.assertEqual(call_kwargs["max_output_tokens"], 128_000)

	@patch("webchat.views._resolve_output_limit")
	@patch("webchat.views.complete_response")
	def test_checkbox_enabled_blocks_request_when_input_fills_window(self, complete_response_mock, resolve_output_limit_mock):
		resolve_output_limit_mock.side_effect = ValueError(
			"O contexto de entrada ocupa toda a janela disponivel do modelo selecionado. Remova parte do historico ou dos documentos antes de enviar."
		)
		session = self.client.session
		session["automatic_token_management"] = True
		session["model"] = "deepseek-ai/DeepSeek-V4-Flash"
		session.save()

		response = self.client.post(
			reverse("webchat:chat_submit_json", args=[self.conversation["id"]]),
			{
				"prompt": "Teste grande",
			},
		)

		self.assertEqual(response.status_code, 200)
		payload = response.json()
		self.assertTrue(payload["ok"])
		self.assertIn("ocupa toda a janela disponivel", payload["flashMessages"][-1]["text"])
		complete_response_mock.assert_not_called()
