# -*- coding: utf-8 -*-
"""Ajustes de voz: guardar sozinho, aplicar e ouvir de verdade."""
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def read(p):
    return (ROOT / p).read_text(encoding="utf-8")


class VozConfigAplica(unittest.TestCase):
    def test_autosave_todos_controles(self):
        js = read("src/desktop.js")
        for cid in ["voice-language", "voice-tts-language", "voice-pt-voice",
                    "voice-en-voice", "voice-en-gb-voice", "voice-speed",
                    "voice-style", "voice-tone", "voice-model-path",
                    "voice-auto-speak", "voice-auto-send", "voice-continuous",
                    "voice-wake-word"]:
            self.assertIn(f'"{cid}"', js)
        self.assertIn("scheduleVoiceSave", js)
        self.assertIn('addEventListener("change",scheduleVoiceSave)', js)
        # read-back: servidor confirma antes de dizer guardado
        self.assertIn("o servidor não confirmou os ajustes", js)
        # refresh não sobrescreve enquanto edita
        self.assertIn("editingVoice", js)

    def test_preview_respeita_idioma_e_voz(self):
        js = read("src/desktop.js")
        self.assertIn('language==="en-gb"?$("voice-en-gb-voice").value', js)
        self.assertNotIn('language:"pt-br",voice:$("voice-pt-voice").value', js)

    def test_backend_aplica_config_guardada(self):
        routes = read("tasks/routes_platform.py")
        self.assertIn('language=vcfg.get("stt_language")', routes)
        self.assertIn('model_path=vcfg.get("stt_model_path")', routes)
        self.assertIn('vcfg.get("tts_style")', routes)
        self.assertIn('vcfg.get("tts_tone", 0)', routes)
        fr = read("tasks/file_reader.py")
        self.assertIn("language=(language or None)", fr)

    def test_widget_respeita_prefs(self):
        js = read("src/main.js")
        self.assertIn("prefs.en_gb_voice", js)
        self.assertIn("prefs.en_voice", js)
        self.assertNotIn('language:"pt-br"', js)


if __name__ == "__main__":
    unittest.main()
