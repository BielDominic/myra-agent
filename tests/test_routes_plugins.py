# -*- coding: utf-8 -*-
"""Paridade do bloco extraído para tasks/routes_plugins.py.

Monta só o router (sem importar agent.py, sem rede e sem estado real:
domínio mockado) e prova caminhos/métodos/ordem, respostas de erro,
injeção de hub/caminho_no_workspace, escopos e auth do middleware
global que continua em agent.py.
"""
import os
import unittest
from unittest import mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from tasks import connectors_free, new_features, plugin_installer, plugin_library
from tasks import routes_plugins
from tasks.local_auth import LocalAuthMiddleware, required_scope

EXPECTED_ROUTES = [
    ("GET", "/plugins/catalog"),
    ("POST", "/plugins/install"),
    ("POST", "/plugins/{name}/install-oneclick"),
    ("GET", "/plugins/install-jobs/{job_id}"),
    ("GET", "/plugins/{name}/health"),
    ("GET", "/plugins/{name}/config"),
    ("POST", "/plugins/{name}/config"),
    ("POST", "/plugins/{name}/test"),
    ("POST", "/plugins/youtube-transcricao/transcrever"),
    ("POST", "/plugins/video-foto/processar"),
    ("GET", "/monitors"),
    ("POST", "/monitors"),
    ("POST", "/monitors/check"),
    ("POST", "/plugins/instagram-autopost/publicar"),
    ("POST", "/plugins/{name}/uninstall"),
    ("POST", "/plugins/import"),
    ("POST", "/plugins/{name}/rollback"),
    ("GET", "/connectors/status"),
    ("POST", "/connectors/rss"),
    ("POST", "/connectors/wikipedia"),
    ("POST", "/connectors/osm"),
    ("GET", "/ollama/models"),
    ("POST", "/ollama/pull"),
]

EXPECTED_SCOPES = {
    ("GET", "/plugins/catalog"): "read",
    ("POST", "/plugins/install"): "execute",
    ("POST", "/plugins/x/install-oneclick"): "execute",
    ("GET", "/plugins/install-jobs/x"): "read",
    ("GET", "/plugins/x/health"): "read",
    ("GET", "/plugins/x/config"): "write",
    ("POST", "/plugins/x/config"): "execute",
    ("POST", "/plugins/x/test"): "execute",
    ("POST", "/plugins/youtube-transcricao/transcrever"): "execute",
    ("POST", "/plugins/video-foto/processar"): "execute",
    ("GET", "/monitors"): "read",
    ("POST", "/monitors"): "write",
    ("POST", "/monitors/check"): "execute",
    ("POST", "/plugins/instagram-autopost/publicar"): "execute",
    ("POST", "/plugins/x/uninstall"): "write",
    ("POST", "/plugins/import"): "execute",
    ("POST", "/plugins/x/rollback"): "write",
    ("GET", "/connectors/status"): "read",
    ("POST", "/connectors/rss"): "read",
    ("POST", "/connectors/wikipedia"): "read",
    ("POST", "/connectors/osm"): "read",
    ("GET", "/ollama/models"): "read",
    ("POST", "/ollama/pull"): "execute",
}


class RoutesPluginsTests(unittest.TestCase):
    def setUp(self):
        self.hub = object()
        self.caminho = mock.Mock(side_effect=lambda p: f"/ws/{p}")
        routes_plugins.configure(self.hub, self.caminho)
        app = FastAPI()
        app.include_router(routes_plugins.router)
        self.client = TestClient(app, raise_server_exceptions=False)
        self.known = plugin_library.CATALOG[0]["name"]

    def tearDown(self):
        routes_plugins.configure(None, None)

    def test_routes_and_order_preserved(self):
        actual = [(sorted(r.methods)[0], r.path)
                  for r in routes_plugins.router.routes]
        self.assertEqual(actual, EXPECTED_ROUTES)

    def test_scopes_preserved(self):
        for (method, path), scope in EXPECTED_SCOPES.items():
            self.assertEqual(required_scope(method, path), scope, path)

    def test_catalog_passthrough(self):
        with mock.patch.object(plugin_library, "catalog",
                               return_value=[{"name": "x"}]) as catalog:
            resp = self.client.get("/plugins/catalog",
                                   params={"q": "video", "category": ""})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(),
                         {"status": "ok", "catalog": [{"name": "x"}]})
        catalog.assert_called_once_with("video", None)

    def test_install_unknown_plugin_422(self):
        resp = self.client.post("/plugins/install",
                                json={"name": "nao-existe-xyz"})
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(resp.json()["status"], "erro")
        self.assertIn("não está no catálogo", resp.json()["result"])

    def test_install_injects_hub_and_scopes(self):
        job = {"estado": "pronto"}
        with mock.patch.object(plugin_installer, "instalar",
                               return_value=job) as instalar:
            resp = self.client.post("/plugins/install", json={
                "name": self.known, "granted_scopes": ["read"],
                "config": {"a": 1}, "origem": "teste"})
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["plugin"]["name"], self.known)
        _, kwargs = instalar.call_args
        self.assertIs(kwargs["hub"], self.hub)
        self.assertEqual(instalar.call_args[0][1], ["read"])
        self.assertEqual(kwargs["config"], {"a": 1})
        self.assertEqual(kwargs["origem"], "teste")

    def test_install_not_ready_422_with_job(self):
        job = {"estado": "erro", "erro": {"pt": "falhou"}}
        with mock.patch.object(plugin_installer, "instalar",
                               return_value=job):
            resp = self.client.post("/plugins/install",
                                    json={"name": self.known})
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(resp.json(),
                         {"status": "erro", "result": "falhou", "job": job})

    def test_install_oneclick_unknown_404_and_default_scopes(self):
        resp = self.client.post("/plugins/nao-existe-xyz/install-oneclick",
                                json={})
        self.assertEqual(resp.status_code, 404)
        with mock.patch.object(plugin_installer, "instalar_async",
                               return_value={"estado": "executando"}) as async_:
            resp = self.client.post(
                f"/plugins/{self.known}/install-oneclick", json={})
        self.assertEqual(resp.status_code, 200)
        entry = next(e for e in plugin_library.CATALOG
                     if e["name"] == self.known)
        self.assertEqual(async_.call_args[0][1], entry.get("scopes") or [])
        self.assertIs(async_.call_args[1]["hub"], self.hub)

    def test_job_and_health_unknown_404(self):
        with mock.patch.object(plugin_installer, "job_status",
                               return_value=None):
            self.assertEqual(
                self.client.get("/plugins/install-jobs/x").status_code, 404)
        self.assertEqual(
            self.client.get("/plugins/nao-existe-xyz/health").status_code,
            404)

    def test_media_uses_injected_workspace_containment(self):
        with mock.patch.object(connectors_free, "media_process",
                               return_value={"ok": True}) as process:
            resp = self.client.post("/plugins/video-foto/processar", json={
                "caminho": "a.png", "acao": "miniatura", "largura": 320})
        self.assertEqual(resp.status_code, 200)
        self.caminho.assert_called_once_with("a.png")
        process.assert_called_once_with("/ws/a.png", "miniatura", 320)

    def test_media_escape_is_422_not_500(self):
        self.caminho.side_effect = ValueError("caminho fora do workspace")
        resp = self.client.post("/plugins/video-foto/processar",
                                json={"caminho": "../fora.png"})
        self.assertEqual(resp.status_code, 422)
        self.assertIn("ValueError", resp.json()["result"])

    def test_monitors_check_notifies_only_on_target(self):
        resultados = [{"titulo": "A", "ultimo_preco": 10,
                       "atingiu_alvo": True},
                      {"titulo": "B", "ultimo_preco": 20,
                       "atingiu_alvo": False}]
        with mock.patch.object(connectors_free, "monitor_check",
                               return_value=resultados), \
                mock.patch.object(new_features, "notify") as notify:
            resp = self.client.post("/monitors/check", json={})
        self.assertEqual(resp.status_code, 200)
        notify.assert_called_once_with("Preço atingiu o alvo", "A: 10")

    def test_connector_and_ollama_error_status_preserved(self):
        with mock.patch.object(connectors_free, "rss_read",
                               side_effect=RuntimeError("sem rede")):
            resp = self.client.post("/connectors/rss",
                                    json={"url": "https://exemplo.invalid"})
        self.assertEqual(resp.status_code, 502)
        with mock.patch.object(connectors_free, "ollama_models",
                               side_effect=RuntimeError("off")):
            resp = self.client.get("/ollama/models")
        self.assertEqual(resp.status_code, 503)
        self.assertIn("Ollama indisponível", resp.json()["result"])

    def test_import_permission_403_and_rollback_passthrough(self):
        with mock.patch.object(plugin_library, "import_local",
                               side_effect=PermissionError("escopo")):
            resp = self.client.post("/plugins/import", json={"path": "x"})
        self.assertEqual(resp.status_code, 403)
        with mock.patch.object(plugin_library, "rollback",
                               return_value={"status": "ok"}):
            resp = self.client.post(f"/plugins/{self.known}/rollback")
        self.assertEqual(resp.json(), {"status": "ok"})

    def test_global_auth_middleware_still_guards_router(self):
        env = {"MYRA_AUTH_MODE": "enforce",
               "MYRA_LOCAL_TOKEN": "token-principal-de-teste-123456",
               "MYRA_READ_TOKEN": "token-leitura-de-teste",
               "MYRA_EXECUTE_TOKEN": "token-execucao-de-teste"}
        app = FastAPI()
        app.add_middleware(LocalAuthMiddleware)
        app.include_router(routes_plugins.router)
        client = TestClient(app, raise_server_exceptions=False)
        with mock.patch.dict(os.environ, env), \
                mock.patch.object(plugin_library, "catalog",
                                  return_value=[]), \
                mock.patch.object(connectors_free, "ollama_pull",
                                  return_value={"baixado": True}):
            self.assertEqual(client.get("/plugins/catalog").status_code, 401)
            read = {"Authorization": "Bearer token-leitura-de-teste"}
            self.assertEqual(
                client.get("/plugins/catalog", headers=read).status_code,
                200)
            # token de leitura não executa pull (escopo execute)
            self.assertEqual(
                client.post("/ollama/pull", json={"model": "x"},
                            headers=read).status_code, 403)
            execute = {"Authorization": "Bearer token-execucao-de-teste"}
            self.assertEqual(
                client.post("/ollama/pull", json={"model": "x"},
                            headers=execute).status_code, 200)


if __name__ == "__main__":
    unittest.main()
