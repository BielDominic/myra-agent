# -*- coding: utf-8 -*-
"""Plugins: deteção automática, engrenagem/config por plugin, segredo
protegido, testar com feedback e estado real no cartão."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["MYRA_DATA_DIR"] = tempfile.mkdtemp(prefix="myra-plugins-")

from tasks import (connectors_free, plugin_config, plugin_installer,  # noqa: E402
                   plugin_library)


def entry(name):
    return next(e for e in plugin_library.CATALOG if e["name"] == name)


class PluginsConfigDeteccaoTests(unittest.TestCase):
    def test_segredo_guardado_nunca_exibido_e_persiste(self):
        e = entry("home-assistant")
        cfg = plugin_config.guardar("home-assistant", e, {"campos": {
            "ha_url": "http://homeassistant.local:8123",
            "ha_token": "segredo-super-secreto"}})
        token = next(c for c in cfg["campos"] if c["id"] == "ha_token")
        self.assertTrue(token["configurado"])
        self.assertEqual(token["valor"], "")
        self.assertNotIn("segredo-super-secreto", str(cfg))
        # Guardar de novo com segredo vazio mantém o anterior.
        plugin_config.guardar("home-assistant", e, {"campos": {
            "ha_url": "http://homeassistant.local:8123", "ha_token": ""}})
        self.assertEqual(os.environ["MYRA_HOME_ASSISTANT_TOKEN"],
                         "segredo-super-secreto")
        # Ficheiro local protegido (0600 onde o SO o suporta).
        if sys.platform != "win32":
            self.assertEqual(oct(plugin_config._path().stat().st_mode)[-3:], "600")
        # Só sai ao apagar explicitamente.
        plugin_config.apagar("home-assistant")
        self.assertNotIn("MYRA_HOME_ASSISTANT_TOKEN", os.environ)

    def test_pasta_vault_valida_e_permissoes(self):
        vault = Path(os.environ["MYRA_DATA_DIR"]) / "vault"
        vault.mkdir(exist_ok=True)
        (vault / "nota.md").write_text("# oi", encoding="utf-8")
        e = entry("notas-locais")
        cfg = plugin_config.guardar("notas-locais", e, {
            "campos": {"vault": str(vault)},
            "permissoes": {"read": True}})
        self.assertTrue(cfg["campos"][0]["configurado"])
        self.assertEqual(cfg["campos"][0]["valor"], str(vault))
        with self.assertRaises(ValueError):
            plugin_config.guardar("notas-locais", e,
                                  {"campos": {"vault": "/nao/existe/xyz"}})
        health = plugin_installer.healthcheck(e)
        self.assertTrue(health["ok"])
        self.assertIn("1 nota(s)", health["detalhe"])

    def test_docker_e_obsidian_detectados_fora_do_path(self):
        with mock.patch.object(connectors_free, "docker_exe",
                               return_value="/opt/docker/docker"), \
             mock.patch.object(plugin_installer, "_docker_no_ar",
                               return_value=False):
            det = plugin_installer.detectar(entry("docker-local"))
            self.assertEqual(det["estado"], "configurado")
            self.assertIn("detectado", det["dependencias"][0]["detalhe"])
            health = plugin_installer.healthcheck(entry("docker-local"))
            self.assertFalse(health["ok"])
            self.assertIn("daemon está desligado", health["motivo"]["pt"])
        vault = Path(os.environ["MYRA_DATA_DIR"]) / "vault2"
        vault.mkdir(exist_ok=True)
        with mock.patch.object(connectors_free, "obsidian_vaults",
                               return_value=[str(vault)]), \
             mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MYRA_OBSIDIAN_VAULT", None)
            self.assertEqual(connectors_free._vault_path(), vault)

    def test_ui_engrenagem_testar_feedback_estado(self):
        raiz = Path(__file__).resolve().parents[1]
        js = (raiz / "src/desktop.js").read_text(encoding="utf-8")
        css = (raiz / "src/desktop-responsive-fix.css").read_text(encoding="utf-8")
        for frag in ("abrirConfigPlugin", "plugin-gear", "testarPlugin",
                     "A testar de verdade", "Ativar (já detectado)",
                     "Guardar configuração", "/test\""):
            self.assertIn(frag, js)
        self.assertIn("minmax(min(270px,100%),1fr)", css)
        self.assertIn(".plugin-feedback", css)


if __name__ == "__main__":
    unittest.main()
