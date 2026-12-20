# -*- coding: utf-8 -*-
"""Telegram por usuário: token local, pareamento só do dono, revogar."""
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tasks import telegram_setup
from tasks.telegram_bot import TelegramBot

TOKEN = "123456789:AAEexemploDeTokenDoBotFather123456"


class TelegramSetupTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        patcher = mock.patch.dict(os.environ, {"MYRA_DATA_DIR": self.tmp.name})
        patcher.start()
        self.addCleanup(patcher.stop)
        for var in ("MYRA_TELEGRAM_BOT_TOKEN", "MYRA_TELEGRAM_ALLOWED_CHAT_IDS"):
            os.environ.pop(var, None)

    def test_token_invalido_e_teste_falho_nao_guardam(self):
        self.assertEqual(telegram_setup.salvar_token(
            "lixo", lambda t: "bot")["status"], "erro")
        def falha(token):
            raise RuntimeError("sem rede")
        self.assertEqual(telegram_setup.salvar_token(TOKEN, falha)["status"],
                         "erro")
        self.assertFalse(telegram_setup.status()["configurado"])

    def test_salvar_gera_codigo_e_token_fica_local(self):
        resultado = telegram_setup.salvar_token(TOKEN, lambda t: "minha_myra_bot")
        self.assertEqual(resultado["status"], "ok")
        self.assertEqual(len(resultado["codigo_pareamento"]), 6)
        estado = telegram_setup.status()
        self.assertTrue(estado["configurado"])
        self.assertFalse(estado["pareado"])
        self.assertNotIn(TOKEN, str(estado))  # API nunca devolve o token
        caminho = telegram_setup._path()
        # Windows TEMP pode vir 8.3 (RUNNER~1) e data_dir resolve p/ nome longo
        self.assertTrue(Path(caminho).resolve().is_relative_to(Path(self.tmp.name).resolve()))
        if os.name != "nt":
            self.assertEqual(stat.S_IMODE(caminho.stat().st_mode), 0o600)

    def test_so_dono_com_codigo_pareia_terceiro_ignorado(self):
        resultado = telegram_setup.salvar_token(TOKEN, lambda t: "bot")
        codigo = resultado["codigo_pareamento"]
        self.assertFalse(telegram_setup.tentar_parear("999", "000000"))
        self.assertFalse(telegram_setup.status()["pareado"])
        self.assertTrue(telegram_setup.tentar_parear("111", codigo))
        self.assertTrue(telegram_setup.status()["pareado"])
        # código é de uso único
        self.assertFalse(telegram_setup.tentar_parear("222", codigo))
        self.assertEqual(telegram_setup.config()["allowed_chat_ids"], {"111"})

    def test_bot_ignora_terceiro_e_aceita_pareamento(self):
        resultado = telegram_setup.salvar_token(TOKEN, lambda t: "bot")
        bot = TelegramBot(token=TOKEN, allowed_chat_ids=set())
        enviados = []
        bot._send_message = lambda chat, text, **kw: enviados.append((chat, text)) or True
        bot.handle_update({"message": {"chat": {"id": 999}, "text": "/help"}})
        self.assertEqual(enviados, [])  # terceiro ignorado
        bot.handle_update({"message": {"chat": {"id": 111},
                                       "text": resultado["codigo_pareamento"]}})
        self.assertIn("111", bot.allowed_chat_ids)
        self.assertTrue(any("Pareado" in texto for _, texto in enviados))

    def test_revogar_apaga_token_e_pareamento(self):
        resultado = telegram_setup.salvar_token(TOKEN, lambda t: "bot")
        telegram_setup.tentar_parear("111", resultado["codigo_pareamento"])
        telegram_setup.revogar()
        estado = telegram_setup.status()
        self.assertFalse(estado["configurado"])
        self.assertFalse(estado["pareado"])
        self.assertFalse(telegram_setup._path().exists())

    def test_trocar_token_limpa_allowlist_antiga(self):
        r1 = telegram_setup.salvar_token(TOKEN, lambda t: "bot1")
        telegram_setup.tentar_parear("111", r1["codigo_pareamento"])
        outro = "987654321:BBFoutroTokenDoBotFather1234567890"
        telegram_setup.salvar_token(outro, lambda t: "bot2")
        self.assertFalse(telegram_setup.status()["pareado"])


if __name__ == "__main__":
    unittest.main()
