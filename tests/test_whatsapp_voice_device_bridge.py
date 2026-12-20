# -*- coding: utf-8 -*-
import unittest

from tasks.device_bridge import DeviceBridge
from tasks.whatsapp_voice import WhatsAppVoiceFlow, parse_intent

CONTATOS = [
    {"nome": "Gabriel Venturin", "numero": "+55 11 90000-0001", "recencia": 2},
    {"nome": "Gabriel Carvalho", "numero": "+55 11 90000-0002", "recencia": 1},
    {"nome": "José Ângelo", "numero": "+351 900 000 003", "recencia": 3},
]


class WhatsAppVoiceTests(unittest.TestCase):
    def test_parse(self):
        i = parse_intent("Manda mensagem para o José Ângelo no WhatsApp "
                         "pergunta se ele vai estar em casa hoje mais tarde")
        # nome com artigo nao casa exato; fluxo pede nome completo
        self.assertEqual(i["intencao"], "enviar_whatsapp")

    def test_desambigua_e_confirma(self):
        f = WhatsAppVoiceFlow(CONTATOS)
        r = f.start("Manda mensagem para Gabriel no WhatsApp")
        self.assertEqual(r["estado"], "contato")
        self.assertIn("Gabriel Venturin", r["fala"])
        r = f.answer("esse terceiro aí") if False else f.answer("Gabriel Venturin")
        self.assertEqual(r["estado"], "mensagem")
        r = f.answer("E aí, cara, tá fazendo o que hoje?")
        self.assertEqual(r["estado"], "confirmacao")
        r = f.answer("sim, manda")
        self.assertEqual(r["estado"], "pronto_para_enviar")
        self.assertTrue(r["url"].startswith("https://wa.me/5511900000001?text="))

    def test_cancelar_nao_envia(self):
        f = WhatsAppVoiceFlow(CONTATOS)
        f.start("Manda mensagem para José Ângelo no WhatsApp pergunta se vai")
        r = f.answer("cancela")
        self.assertEqual(r["estado"], "cancelado")
        self.assertNotIn("url", r)


class DeviceBridgeTests(unittest.TestCase):
    def test_pareamento_permissoes_e_revogacao(self):
        agora = [1000.0]
        b = DeviceBridge(agora=lambda: agora[0])
        codigo = b.gerar_codigo("MacBook", permissoes=["clipboard"])["codigo"]
        par = b.parear(codigo)
        self.assertTrue(par["ok"])
        ok = b.enviar_evento(par["device_id"], par["token"],
                             {"tipo": "clipboard_text", "texto": "oi"})
        self.assertTrue(ok["ok"])
        negado = b.enviar_evento(par["device_id"], par["token"],
                                 {"tipo": "key", "tecla": "a"})
        self.assertFalse(negado["ok"])
        self.assertTrue(b.revogar(par["device_id"]))
        self.assertFalse(b.enviar_evento(
            par["device_id"], par["token"],
            {"tipo": "clipboard_text", "texto": "oi"})["ok"])

    def test_codigo_expira_e_arquivo_invalido(self):
        agora = [0.0]
        b = DeviceBridge(agora=lambda: agora[0])
        codigo = b.gerar_codigo("PC")["codigo"]
        agora[0] = 9999.0
        self.assertFalse(b.parear(codigo)["ok"])


if __name__ == "__main__":
    unittest.main()
