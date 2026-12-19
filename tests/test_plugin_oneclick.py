# -*- coding: utf-8 -*-
"""Plugin um-clique: instala dependências, testa, só pronto quando funciona;
falha = erro simples + rollback. Sem rede nem credenciais reais (mocks)."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from tasks import connectors_free, plugin_installer, plugin_library  # noqa: E402


class TestCatalogo(unittest.TestCase):
    def test_catalogo_completo_um_clique(self):
        nomes = {p["name"] for p in plugin_library.catalog()}
        for esperado in ("youtube-transcricao", "instagram-autopost",
                         "video-foto", "monitor-precos", "monitor-voos",
                         "ollama-modelos", "docker-local"):
            self.assertIn(esperado, nomes)
        for plugin in plugin_library.catalog():
            self.assertTrue(plugin["um_clique"], plugin["name"])
            self.assertIn("dependencias", plugin)
            self.assertIn("pronto", plugin)


class TestUmClique(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = {
            "MYRA_FEATURES_DB": os.path.join(self.tmp.name, "features.sqlite3"),
            "MYRA_PLUGINS_DIR": os.path.join(self.tmp.name, "plugins"),
            "MYRA_DATA_DIR": os.path.join(self.tmp.name, "data"),
        }
        patcher = mock.patch.dict(os.environ, env)
        patcher.start(); self.addCleanup(patcher.stop)
        # sem credenciais herdadas do ambiente
        for var in ("MYRA_INSTAGRAM_ACCESS_TOKEN", "MYRA_INSTAGRAM_USER_ID"):
            os.environ.pop(var, None)

    def entry(self, name):
        return next(p for p in plugin_library.catalog() if p["name"] == name)

    def test_sem_dependencias_instala_e_fica_pronto(self):
        job = plugin_installer.instalar(self.entry("monitor-precos"), ["read", "write"])
        self.assertEqual(job["estado"], "pronto", job)
        plugin = self.entry("monitor-precos")
        self.assertTrue(plugin["pronto"])
        self.assertTrue(job["passos"])

    def test_dependencia_python_faltante_e_instalada(self):
        presente = {"youtube_transcript_api": False, "yt_dlp": True}
        chamadas = []

        class Resultado:
            returncode = 0
            stdout = stderr = ""

        def run_fake(cmd, **kwargs):
            chamadas.append(cmd)
            if "youtube-transcript-api" in cmd:
                presente["youtube_transcript_api"] = True
            return Resultado()

        with mock.patch.object(plugin_installer.subprocess, "run", run_fake), \
                mock.patch.object(plugin_installer, "_importavel",
                                  lambda m: presente.get(m, True)), \
                mock.patch.object(plugin_installer, "_pip_instalados",
                                  return_value=set()):
            job = plugin_installer.instalar(
                self.entry("youtube-transcricao"), ["read", "execute"])
        self.assertEqual(job["estado"], "pronto", job)
        self.assertTrue(any("youtube-transcript-api" in c for c in chamadas), (job, chamadas))

    def test_conta_faltante_precisa_voce_sem_pronto(self):
        job = plugin_installer.instalar(self.entry("instagram-autopost"),
                                        ["read", "write", "execute"])
        self.assertEqual(job["estado"], "precisa_voce")
        self.assertIn("senha", job["erro"]["pt"])  # nunca pede senha
        self.assertFalse(self.entry("instagram-autopost")["pronto"])
        self.assertEqual(job["acao"]["tipo"], "configurar")

    def test_falha_healthcheck_faz_rollback(self):
        with mock.patch.object(plugin_installer, "healthcheck",
                               return_value={"ok": False, "motivo": {
                                   "pt": "não respondeu", "en": "no answer"}}):
            job = plugin_installer.instalar(self.entry("monitor-voos"),
                                            ["read", "write"])
        self.assertEqual(job["estado"], "falhou")
        self.assertTrue(job["rollback"])
        self.assertFalse(self.entry("monitor-voos")["installed"])

    def test_escopo_nao_concedido_explica(self):
        job = plugin_installer.instalar(self.entry("monitor-precos"), [])
        self.assertEqual(job["estado"], "falhou")
        self.assertIn("permissões", job["erro"]["pt"])


class TestFuncoesReais(unittest.TestCase):
    def test_monitor_preco_extrai_e_alvo(self):
        self.assertEqual(connectors_free.extrair_precos(
            "de R$ 1.299,90 por R$ 999,00"), [999.0, 1299.9])
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.dict(os.environ, {"MYRA_DATA_DIR": tmp}):
            monitor = connectors_free.monitor_create(
                "voo", "Voo teste", "https://example.com/voo", 500)

            class Resp:
                def __enter__(self): return self
                def __exit__(self, *exc): return False
                def read(self, n=-1): return "Passagem R$ 450,00".encode()

            with mock.patch.object(connectors_free.urllib.request, "urlopen",
                                   return_value=Resp()):
                resultados = connectors_free.monitor_check(monitor["id"])
            self.assertTrue(resultados[0]["atingiu_alvo"])

    def test_video_foto_miniatura_real(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as tmp:
            origem = os.path.join(tmp, "foto.png")
            Image.new("RGB", (800, 400), (20, 20, 20)).save(origem)
            result = connectors_free.media_process(origem, "miniatura", 200)
            self.assertTrue(os.path.exists(result["arquivo"]), result)
            with Image.open(result["arquivo"]) as img:
                self.assertLessEqual(img.width, 200)

    def test_instagram_sem_credenciais_honesto(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            status = connectors_free.instagram_status()
        self.assertFalse(status["conectado"])
        self.assertIn("Instagram", status["motivo"])


if __name__ == "__main__":
    unittest.main()
