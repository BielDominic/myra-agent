import json
import os
import unittest
from unittest.mock import patch

from tasks import model_provider


class _Response:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return self.payload


class ModelProviderTests(unittest.TestCase):
    def _call(self, payload, **kwargs):
        with patch.dict(os.environ, kwargs, clear=True):
            with patch.object(model_provider, "urlopen", return_value=_Response(payload)) as mocked:
                result = model_provider.generate(
                    "prompt", system="system", default_model="qwen2.5:3b",
                    ollama_url="http://127.0.0.1:11434/api/generate",
                )
        return result, mocked.call_args

    def test_ollama_remains_default(self):
        result, call = self._call({"response": "ok"})
        self.assertEqual(result, "ok")
        request = call.args[0]
        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(request.full_url, "http://127.0.0.1:11434/api/generate")
        self.assertEqual(body["model"], "qwen2.5:3b")
        self.assertEqual(body["format"], "json")

    def test_openai_compatible_provider_supports_deepseek_endpoint(self):
        result, call = self._call(
            {"choices": [{"message": {"content": "{\"ok\": true}"}}]},
            MYRA_LLM_PROVIDER="deepseek",
            MYRA_LLM_BASE_URL="https://api.deepseek.com/v1",
            MYRA_LLM_MODEL="deepseek-chat",
            MYRA_LLM_API_KEY="test-secret",
        )
        self.assertEqual(result, '{"ok": true}')
        request = call.args[0]
        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(request.full_url, "https://api.deepseek.com/v1/chat/completions")
        self.assertEqual(body["model"], "deepseek-chat")
        self.assertEqual(body["messages"][0], {"role": "system", "content": "system"})
        self.assertEqual(request.get_header("Authorization"), "Bearer test-secret")
        self.assertEqual(body["response_format"], {"type": "json_object"})

    def test_openai_endpoint_with_full_path_is_not_duplicated(self):
        result, call = self._call(
            {"choices": [{"message": {"content": "done"}}]},
            MYRA_LLM_PROVIDER="openai-compatible",
            MYRA_LLM_BASE_URL="http://127.0.0.1:1234/v1/chat/completions",
        )
        self.assertEqual(result, "done")
        self.assertEqual(
            call.args[0].full_url,
            "http://127.0.0.1:1234/v1/chat/completions",
        )

    def test_missing_base_url_fails_closed(self):
        with patch.dict(os.environ, {"MYRA_LLM_PROVIDER": "openai-compatible"}, clear=True):
            with self.assertRaisesRegex(ValueError, "MYRA_LLM_BASE_URL"):
                model_provider.generate(
                    "prompt", default_model="qwen2.5:3b",
                    ollama_url="http://127.0.0.1:11434/api/generate",
                )

    def test_invalid_provider_is_rejected(self):
        with patch.dict(os.environ, {"MYRA_LLM_PROVIDER": "unknown"}, clear=True):
            with self.assertRaisesRegex(ValueError, "MYRA_LLM_PROVIDER inválido"):
                model_provider.generate(
                    "prompt", default_model="qwen2.5:3b",
                    ollama_url="http://127.0.0.1:11434/api/generate",
                )

    def test_remote_http_endpoint_is_rejected(self):
        with patch.dict(os.environ, {
            "MYRA_LLM_PROVIDER": "openai-compatible",
            "MYRA_LLM_BASE_URL": "http://example.com/v1",
        }, clear=True):
            with self.assertRaisesRegex(ValueError, "HTTPS"):
                model_provider.generate(
                    "prompt", default_model="model",
                    ollama_url="http://127.0.0.1:11434/api/generate",
                )

    def test_invalid_base_url_is_rejected(self):
        with patch.dict(os.environ, {
            "MYRA_LLM_PROVIDER": "openai-compatible",
            "MYRA_LLM_BASE_URL": "file:///etc/passwd",
        }, clear=True):
            with self.assertRaisesRegex(ValueError, "URL http"):
                model_provider.generate(
                    "prompt", default_model="qwen2.5:3b",
                    ollama_url="http://127.0.0.1:11434/api/generate",
                )

    def test_empty_provider_response_is_not_reported_as_success(self):
        with patch.dict(os.environ, {
            "MYRA_LLM_PROVIDER": "openai-compatible",
            "MYRA_LLM_BASE_URL": "http://127.0.0.1:1234/v1",
        }, clear=True):
            with patch.object(model_provider, "urlopen",
                              return_value=_Response({"choices": []})):
                with self.assertRaisesRegex(RuntimeError, "choices"):
                    model_provider.generate(
                        "prompt", default_model="model",
                        ollama_url="http://127.0.0.1:11434/api/generate",
                    )


    def test_chat_generation_preserves_conversation_roles_and_auth(self):
        captured = {}

        def poster(url, payload, timeout):
            captured.update(url=url, payload=payload, timeout=timeout)
            return {"choices": [{"message": {"content": "resposta do chat"}}],
                    "usage": {"prompt_tokens": 12, "completion_tokens": 4}}

        with patch.dict(os.environ, {
            "MYRA_LLM_PROVIDER": "deepseek",
            "MYRA_LLM_BASE_URL": "https://api.deepseek.com/v1",
            "MYRA_LLM_API_KEY": "test-secret",
        }, clear=True):
            with patch.object(model_provider, "urlopen") as mocked:
                result = model_provider.generate_chat(
                    [{"role": "system", "content": "Você é MYRA."},
                     {"role": "user", "content": "Olá"},
                     {"role": "assistant", "content": "Oi"},
                     {"role": "user", "content": "Continue"}],
                    "deepseek-chat", config={"temperature": 0.2},
                    poster=poster,
                )
                mocked.assert_not_called()

        self.assertEqual(result["text"], "resposta do chat")
        self.assertEqual(result["usage"]["prompt_tokens"], 12)
        self.assertEqual(captured["url"],
                         "https://api.deepseek.com/v1/chat/completions")
        self.assertEqual([m["role"] for m in captured["payload"]["messages"]],
                         ["system", "user", "assistant", "user"])
        self.assertEqual(captured["payload"]["temperature"], 0.2)

    def test_chat_generation_refuses_images(self):
        with patch.dict(os.environ, {
            "MYRA_LLM_PROVIDER": "deepseek",
            "MYRA_LLM_BASE_URL": "https://api.deepseek.com/v1",
        }, clear=True):
            with self.assertRaisesRegex(ValueError, "não recebe imagens"):
                model_provider.generate_chat(
                    [{"role": "user", "content": "O que há na foto?",
                      "images": ["ZmFrZQ=="]}], "deepseek-chat")

    def test_runtime_config_reads_saved_preferences_and_vault_key(self):
        from tasks import user_data, credentials_vault
        with patch.dict(os.environ, {}, clear=True):
            with patch.object(user_data, "load_settings", return_value={
                "llm_provider": "deepseek",
                "llm_base_url": "https://api.deepseek.com/v1",
                "llm_model": "deepseek-chat",
            }), patch.object(credentials_vault, "get",
                             return_value={"secret": "vault-secret"}):
                config = model_provider.runtime_config()
        self.assertEqual(config["provider"], "deepseek")
        self.assertEqual(config["base_url"], "https://api.deepseek.com/v1")
        self.assertEqual(config["model"], "deepseek-chat")
        self.assertEqual(config["api_key"], "vault-secret")

    def test_environment_overrides_saved_provider_settings(self):
        from tasks import user_data, credentials_vault
        with patch.dict(os.environ, {"MYRA_LLM_PROVIDER": "ollama"}, clear=True):
            with patch.object(user_data, "load_settings", return_value={
                "llm_provider": "deepseek", "llm_model": "deepseek-chat"
            }), patch.object(credentials_vault, "get", return_value={}):
                config = model_provider.runtime_config()
        self.assertEqual(config["provider"], "ollama")

    def test_ollama_planner_ignores_saved_remote_model_name(self):
        with patch.dict(os.environ, {}, clear=True):
            with patch.object(model_provider, "runtime_config", return_value={
                "provider": "ollama", "model": "deepseek-chat",
                "base_url": "", "api_key": ""
            }), patch.object(model_provider, "urlopen",
                             return_value=_Response({"response": "local"})) as mocked:
                model_provider.generate(
                    "prompt", default_model="qwen2.5:3b",
                    ollama_url="http://127.0.0.1:11434/api/generate")
        body = json.loads(mocked.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(body["model"], "qwen2.5:3b")


if __name__ == "__main__":
    unittest.main()
