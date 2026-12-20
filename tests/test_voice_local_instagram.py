# -*- coding: utf-8 -*-
"""Voz local honesta (Whisper/Piper) + Instagram só com confirmação."""
import os
import unittest
from unittest import mock

from tasks import connectors_free, voice_local


class TestInstagramConfirmacao(unittest.TestCase):
    def test_sem_confirmacao_nao_publica_e_devolve_previa(self):
        with mock.patch.object(connectors_free.urllib.request, "urlopen") as abrir:
            resultado = connectors_free.instagram_publish(
                "https://example.com/foto.jpg", "legenda teste")
        abrir.assert_not_called()
        self.assertFalse(resultado["publicado"])
        self.assertTrue(resultado["precisa_confirmacao"])
        self.assertEqual(resultado["previa"]["legenda"], "legenda teste")

    def test_confirmado_sem_conta_erro_honesto(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(RuntimeError):
                connectors_free.instagram_publish(
                    "https://example.com/foto.jpg", "", confirmado=True)


class TestVozLocal(unittest.TestCase):
    def test_status_honesto_sem_motores(self):
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(voice_local.shutil, "which",
                                  return_value=None), \
                mock.patch.object(voice_local.importlib.util, "find_spec",
                                  return_value=None):
            estado = voice_local.status()
        self.assertFalse(estado["stt"]["pronto"])
        self.assertFalse(estado["tts"]["pronto"])
        self.assertIn("grátis", estado["stt"]["instalar_pt"])

    def test_transcrever_sem_motor_erro_claro(self):
        with mock.patch("tasks.file_reader._transcribe_audio",
                        return_value=(None, "nenhum transcritor local instalado")):
            with self.assertRaises(RuntimeError):
                voice_local.transcrever_audio_bytes(b"RIFF....", ".wav")

    def test_transcrever_com_motor(self):
        with mock.patch("tasks.file_reader._transcribe_audio",
                        return_value=("olá Myra", "faster-whisper (small, local)")):
            resultado = voice_local.transcrever_audio_bytes(b"RIFF....", ".wav")
        self.assertEqual(resultado["texto"], "olá Myra")
        self.assertTrue(resultado["local"])

    def test_sintetizar_sem_piper_erro_claro(self):
        with mock.patch.dict(os.environ, {}, clear=True), \
                mock.patch.object(voice_local.shutil, "which",
                                  return_value=None):
            with self.assertRaises(RuntimeError):
                voice_local.sintetizar("olá")


if __name__ == "__main__":
    unittest.main()
