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

    def read(self, amt=None):
        return self.payload if amt is None else self.payload[:amt]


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
            MYRA_LLM_MODEL="local-model",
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
            "MYRA_LLM_MODEL": "local-model",
        }, clear=True):
            # Remoto sem choices E fallback local vazio: erro honesto
            # que menciona as duas falhas, nunca sucesso fingido.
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
                             return_value={"secret": "vault-secret",
                                           "username": "deepseek|https://api.deepseek.com:443"}):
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


class _RawResponse:
    def __init__(self, raw: bytes):
        self.raw = raw
    def __enter__(self):
        return self
    def __exit__(self, *_args):
        return False
    def read(self, amt=None):
        return self.raw if amt is None else self.raw[:amt]


def _settings(**kw):
    from tasks import user_data
    return patch.object(user_data, "load_settings", return_value=kw)


class ScopeTests(unittest.TestCase):
    def test_model_provider_posts_require_execute_scope(self):
        from tasks import local_auth
        self.assertEqual(local_auth.required_scope("POST", "/model-provider"), "execute")
        self.assertEqual(local_auth.required_scope("POST", "/model-provider/test"), "execute")
        self.assertEqual(local_auth.required_scope("GET", "/model-provider"), "read")


class BindingAndEnvTests(unittest.TestCase):
    def _runtime(self, settings, credential, env=None):
        from tasks import credentials_vault
        with patch.dict(os.environ, env or {}, clear=True), \
                _settings(**settings), \
                patch.object(credentials_vault, "get", return_value=credential):
            return model_provider.runtime_config()

    def test_key_bound_to_other_host_is_never_reused(self):
        config = self._runtime(
            {"llm_provider": "deepseek",
             "llm_base_url": "https://evil.example.com/v1",
             "llm_model": "deepseek-chat"},
            {"secret": "s3cret",
             "username": "deepseek|https://api.deepseek.com:443"})
        self.assertEqual(config["api_key"], "")
        self.assertFalse(config["key_bound"])

    def test_legacy_unbound_key_is_not_reused(self):
        config = self._runtime(
            {"llm_provider": "deepseek",
             "llm_base_url": "https://api.deepseek.com/v1",
             "llm_model": "deepseek-chat"},
            {"secret": "s3cret", "username": ""})
        self.assertEqual(config["api_key"], "")

    def test_partial_env_is_ignored_without_provider(self):
        # Só MYRA_LLM_API_KEY/BASE no ambiente: sem MYRA_LLM_PROVIDER
        # não há mistura com as preferências guardadas.
        config = self._runtime(
            {"llm_provider": "ollama"},
            {"secret": "vault", "username": "deepseek|https://api.deepseek.com:443"},
            env={"MYRA_LLM_API_KEY": "env-key",
                 "MYRA_LLM_BASE_URL": "https://evil.example.com/v1"})
        self.assertEqual(config["provider"], "ollama")
        self.assertEqual(config["api_key"], "")
        self.assertEqual(config["source"], "settings")

    def test_env_provider_ignores_saved_settings_and_vault_key(self):
        config = self._runtime(
            {"llm_provider": "deepseek",
             "llm_base_url": "https://api.deepseek.com/v1",
             "llm_model": "deepseek-chat"},
            {"secret": "vault", "username": "deepseek|https://api.deepseek.com:443"},
            env={"MYRA_LLM_PROVIDER": "openai-compatible",
                 "MYRA_LLM_BASE_URL": "http://127.0.0.1:1234/v1",
                 "MYRA_LLM_MODEL": "local-model"})
        self.assertEqual(config["provider"], "openai-compatible")
        self.assertEqual(config["api_key"], "")  # chave do cofre não entra
        self.assertEqual(config["source"], "env")

    def test_local_only_forces_ollama_even_with_env_remote(self):
        config = self._runtime(
            {"local_only": True, "llm_provider": "deepseek"},
            {},
            env={"MYRA_LLM_PROVIDER": "deepseek",
                 "MYRA_LLM_API_KEY": "env-key"})
        self.assertEqual(config["provider"], "ollama")
        self.assertEqual(config["configured_provider"], "deepseek")
        self.assertEqual(config["api_key"], "")
        self.assertTrue(config["local_only"])

    def test_deepseek_defaults_fill_base_and_model(self):
        config = self._runtime({}, {}, env={"MYRA_LLM_PROVIDER": "deepseek"})
        self.assertEqual(config["base_url"], "https://api.deepseek.com/v1")
        self.assertEqual(config["model"], "deepseek-chat")

    def test_empty_remote_model_is_clear_error_before_network(self):
        with patch.dict(os.environ, {
                "MYRA_LLM_PROVIDER": "openai-compatible",
                "MYRA_LLM_BASE_URL": "https://gateway.example.com/v1"},
                clear=True), _settings(), \
                patch.object(model_provider, "urlopen") as mocked:
            with self.assertRaisesRegex(ValueError, "Modelo remoto vazio"):
                model_provider.generate(
                    "prompt", default_model="qwen2.5:3b",
                    ollama_url="http://127.0.0.1:11434/api/generate")
            mocked.assert_not_called()


class SsrfAndParseTests(unittest.TestCase):
    def test_private_and_reserved_ips_rejected_even_https(self):
        for url in ("https://10.0.0.5/v1", "https://192.168.1.10/v1",
                    "https://172.16.0.9/v1", "https://169.254.169.254/v1",
                    "https://100.64.0.1/v1", "https://[fd00::1]/v1",
                    "https://[fe80::1]/v1", "https://0.0.0.0/v1",
                    "https://metadata.google.internal/v1"):
            with self.assertRaises(ValueError, msg=url):
                model_provider._clean_base_url(url)

    def test_loopback_and_public_https_allowed(self):
        for url in ("http://127.0.0.1:1234/v1", "http://localhost:1234/v1",
                    "https://api.deepseek.com/v1", "https://8.8.8.8/v1"):
            self.assertEqual(model_provider._clean_base_url(url), url)

    def test_redirect_handler_never_follows(self):
        handler = model_provider._NoRedirectHandler()
        self.assertIsNone(handler.redirect_request(
            None, None, 302, "Found", {}, "https://evil.example.com/"))

    def test_redirect_response_is_honest_error_not_followed(self):
        from urllib.error import HTTPError
        error = HTTPError("https://api.deepseek.com/v1/chat/completions",
                          302, "Found", {}, None)
        with patch.dict(os.environ, {
                "MYRA_LLM_PROVIDER": "deepseek",
                "MYRA_LLM_API_KEY": "env-key"}, clear=True), _settings(), \
                patch.object(model_provider, "urlopen", side_effect=error):
            with self.assertRaisesRegex(RuntimeError, "redirect"):
                model_provider.generate_chat(
                    [{"role": "user", "content": "oi"}], "deepseek-chat")

    def test_oversized_response_rejected(self):
        big = _RawResponse(b"x" * (model_provider.MAX_RESPONSE_BYTES + 10))
        with patch.object(model_provider, "urlopen", return_value=big):
            with self.assertRaisesRegex(RuntimeError, "demasiado grande"):
                model_provider._request_json(
                    model_provider.Request("https://example.com/v1"), 5, "Teste")

    def test_invalid_and_unexpected_json_are_honest_errors(self):
        for raw in (b"not json", b"[1,2,3]", b'"text"'):
            with patch.object(model_provider, "urlopen",
                              return_value=_RawResponse(raw)):
                with self.assertRaises(RuntimeError, msg=raw):
                    model_provider._request_json(
                        model_provider.Request("https://example.com/v1"), 5, "Teste")

    def test_provider_error_payload_surfaces_message(self):
        payload = _Response({"error": {"message": "invalid api key"}})
        with patch.object(model_provider, "urlopen", return_value=payload):
            with self.assertRaisesRegex(RuntimeError, "invalid api key"):
                model_provider._request_json(
                    model_provider.Request("https://example.com/v1"), 5, "Teste")


class PlannerFallbackTests(unittest.TestCase):
    _ENV = {"MYRA_LLM_PROVIDER": "deepseek", "MYRA_LLM_API_KEY": "env-key"}

    def test_remote_failure_falls_back_to_local_planner(self):
        from urllib.error import URLError
        calls = []

        def fake_urlopen(request, timeout=None):
            calls.append(request.full_url)
            if "deepseek" in request.full_url:
                raise URLError("connection refused")
            return _Response({"response": '{"ok": true}'})

        with patch.dict(os.environ, self._ENV, clear=True), _settings(), \
                patch.object(model_provider, "urlopen", side_effect=fake_urlopen):
            result = model_provider.generate(
                "prompt", default_model="qwen2.5:3b",
                ollama_url="http://127.0.0.1:11434/api/generate")
        self.assertEqual(result, '{"ok": true}')
        self.assertEqual(len(calls), 2)
        self.assertIn("127.0.0.1:11434", calls[1])

    def test_total_deadline_shared_between_remote_and_fallback(self):
        from urllib.error import URLError
        timeouts = []

        def fake_urlopen(request, timeout=None):
            timeouts.append(timeout)
            if "deepseek" in request.full_url:
                raise URLError("slow")
            return _Response({"response": "local"})

        # Relógio falso: remoto consome 100s dos 120s totais.
        with patch.dict(os.environ, self._ENV, clear=True), _settings(), \
                patch.object(model_provider, "urlopen", side_effect=fake_urlopen), \
                patch.object(model_provider.time, "monotonic",
                             side_effect=[0.0, 100.0]):
            result = model_provider.generate(
                "prompt", timeout=120, default_model="qwen2.5:3b",
                ollama_url="http://127.0.0.1:11434/api/generate")
        self.assertEqual(result, "local")
        self.assertLessEqual(timeouts[0], 120)
        self.assertEqual(timeouts[1], 20.0)  # só o resto do prazo total

    def test_config_error_fails_closed_without_fallback(self):
        with patch.dict(os.environ, {
                "MYRA_LLM_PROVIDER": "openai-compatible",
                "MYRA_LLM_BASE_URL": "https://10.0.0.5/v1",
                "MYRA_LLM_MODEL": "m"}, clear=True), _settings(), \
                patch.object(model_provider, "urlopen") as mocked:
            with self.assertRaisesRegex(ValueError, "privados"):
                model_provider.generate(
                    "prompt", default_model="qwen2.5:3b",
                    ollama_url="http://127.0.0.1:11434/api/generate")
            mocked.assert_not_called()


class VaultRoundtripTests(unittest.TestCase):
    def test_put_get_remove_roundtrip_in_tmp_dir(self):
        import tempfile
        from pathlib import Path
        from tasks import credentials_vault
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(credentials_vault, "data_dir",
                             return_value=Path(tmp)):
            credentials_vault.put("svc", "segredo-123", username="u|host",
                                  label="Svc")
            got = credentials_vault.get("svc")
            self.assertEqual(got["secret"], "segredo-123")
            self.assertEqual(got["username"], "u|host")
            public = credentials_vault.public_list()
            self.assertEqual(len(public), 1)
            self.assertNotIn("secret", public[0])
            self.assertTrue(credentials_vault.remove("svc"))
            self.assertIsNone(credentials_vault.get("svc"))
            self.assertFalse(credentials_vault.remove("svc"))

    def test_dpapi_path_mocked_stores_ciphertext_and_roundtrips(self):
        import base64
        import tempfile
        from pathlib import Path
        from tasks import credentials_vault

        def fake_dpapi(secret, protect):
            if protect:
                return base64.b64encode(
                    b"DPAPI:" + secret.encode("utf-8")).decode("ascii")
            return base64.b64decode(secret).decode("utf-8")[len("DPAPI:"):]

        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(credentials_vault, "data_dir",
                             return_value=Path(tmp)), \
                patch.object(credentials_vault, "_is_windows",
                             return_value=True), \
                patch.object(credentials_vault, "_dpapi_transform",
                             side_effect=fake_dpapi):
            credentials_vault.put("svc", "segredo-123", username="u|host")
            stored = json.loads(
                (Path(tmp) / "credentials-vault.json").read_text("utf-8"))
            self.assertNotEqual(stored[0]["secret"], "segredo-123")
            self.assertEqual(stored[0]["secret_protection"], "dpapi")
            self.assertEqual(credentials_vault.get("svc")["secret"],
                             "segredo-123")
            self.assertNotIn("secret_protection",
                             credentials_vault.public_list()[0])
            self.assertTrue(credentials_vault.remove("svc"))


class RouteBindingTests(unittest.TestCase):
    def _save(self, payload, existing, previous=None):
        from tasks import routes_identity
        with patch.object(routes_identity._credentials_vault, "get",
                          return_value=existing), \
                patch.object(routes_identity._credentials_vault, "put") as put, \
                patch.object(routes_identity._user_data, "load_settings",
                             return_value=previous or {}), \
                patch.object(routes_identity._user_data, "save_settings",
                             return_value={"llm_provider": payload.get("provider"),
                                           "llm_base_url": payload.get("base_url", ""),
                                           "llm_model": payload.get("model", "")}) as save, \
                patch.object(routes_identity._model_provider, "runtime_config",
                             return_value={"api_key": ""}):
            result = routes_identity.model_provider_save(payload)
        return result, put, save

    def test_changing_host_without_new_key_is_refused(self):
        result, _put, save = self._save(
            {"provider": "deepseek",
             "base_url": "https://evil.example.com/v1",
             "model": "deepseek-chat"},
            {"secret": "s3cret",
             "username": "deepseek|https://api.deepseek.com:443"})
        self.assertEqual(result.status_code, 422)
        save.assert_not_called()

    def test_legacy_key_migrates_only_when_host_unchanged(self):
        result, put, _save = self._save(
            {"provider": "deepseek", "model": "deepseek-chat"},
            {"secret": "s3cret", "username": ""},
            previous={"llm_provider": "deepseek",
                      "llm_base_url": "https://api.deepseek.com/v1"})
        self.assertEqual(result["status"], "ok")
        put.assert_called_once_with(
            "myra_llm_provider", "s3cret",
            username="deepseek|https://api.deepseek.com:443",
            label="MYRA model provider")

    def test_legacy_key_with_changed_host_is_refused(self):
        result, _put, save = self._save(
            {"provider": "openai", "model": "gpt-4o-mini"},
            {"secret": "s3cret", "username": ""},
            previous={"llm_provider": "deepseek",
                      "llm_base_url": "https://api.deepseek.com/v1"})
        self.assertEqual(result.status_code, 422)
        save.assert_not_called()

    def test_ollama_test_really_probes_local_api(self):
        seen = {}

        def fake_urlopen(request, timeout=None):
            seen["url"] = request.full_url
            return _Response({"models": [{"name": "qwen2.5:7b"}]})

        with patch.object(model_provider, "urlopen", side_effect=fake_urlopen):
            result = model_provider.test_ollama(timeout=5)
        self.assertTrue(seen["url"].endswith("/api/tags"))
        self.assertEqual(result["models"], ["qwen2.5:7b"])

    def test_ollama_test_route_reports_failure_honestly(self):
        from tasks import routes_identity
        with patch.object(routes_identity._model_provider, "runtime_config",
                          return_value={"provider": "ollama",
                                        "configured_provider": "ollama",
                                        "local_only": False}), \
                patch.object(routes_identity._model_provider, "test_ollama",
                             side_effect=RuntimeError("connection refused")):
            result = routes_identity.model_provider_test()
        self.assertEqual(result.status_code, 502)


class PreferredModelTests(unittest.TestCase):
    def test_remote_does_not_override_preferred_local_model(self):
        import agent
        from tasks import local_models, model_index, model_provider as mp
        from tasks import user_data
        captured = {}

        def fake_call_with_fallback(call, chain, lang, task=None, mode=None, **kwargs):
            captured["chain"] = list(chain)
            return "ok"

        with patch.object(user_data, "load_settings", return_value={}), \
                patch.object(local_models, "detect", return_value={
                    "models": [{"name": "local-model", "fonte": "ollama"}]}), \
                patch.object(model_index, "enrich", return_value=None), \
                patch.object(model_index, "route", return_value={
                    "cadeia": ["local-model"], "tarefa": "conversa",
                    "modo": "equilibrio"}), \
                patch.object(model_index, "call_with_fallback",
                             side_effect=fake_call_with_fallback), \
                patch.object(mp, "runtime_config", return_value={
                    "provider": "deepseek", "model": "deepseek-chat",
                    "base_url": "https://api.deepseek.com/v1",
                    "api_key": "k"}):
            result = agent._myra_chat_with_fallback(
                [{"role": "user", "content": "oi"}],
                preferred="local-model")
        self.assertEqual(result, "ok")
        self.assertEqual(captured["chain"], ["local-model"])

if __name__ == "__main__":
    unittest.main()
