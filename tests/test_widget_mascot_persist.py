# -*- coding: utf-8 -*-
"""Regressão Gabriel: olho/expressão/tamanho do mascote não salvavam.

Causa: setupAvatarSettings gravava a prévia direto no localStorage e o
botão Salvar só mudava o texto de status; o backend
(/widget/preferences) nem conhecia o mascote, então reabrir em outro
WebView/reiniciar perdia tudo. Agora: prévia = rascunho em memória,
Salvar = localStorage + POST /widget/preferences (validado), abrir/
reiniciar relê o GET, cancelar reverte e voltar guarda (pos-0.26.44).

Também: botão de chamada do widget é só ícone de telefone SVG (sem
texto visível "Hey Myra"; aria-label/tooltip mantêm o nome e os
estados ouvindo/pensando/falando/erro vão em data-state/aria).
"""
import importlib
import json
import os
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MAIN = (ROOT / "src/main.js").read_text(encoding="utf-8")
ORB = (ROOT / "src/mascot-orb.js").read_text(encoding="utf-8")
HTML = (ROOT / "src/index.html").read_text(encoding="utf-8")
CSS = (ROOT / "src/style.css").read_text(encoding="utf-8")

COMPLETO = {
    "shape": "drop", "colorMode": "personalizada", "color": "#7C3AED",
    "eyeColor": "#FDE68A", "eyeShape": "oval", "size": "grande",
    "sounds": False,
}
ESPERADO = {**COMPLETO, "color": "#7c3aed", "eyeColor": "#fde68a"}


def _importar_rotas():
    """routes_phases sem exigir fastapi instalado (stub mínimo)."""
    if "fastapi" not in sys.modules:
        try:
            import fastapi  # noqa: F401
        except ImportError:
            stub = types.ModuleType("fastapi")

            class _Router:
                def get(self, *_a, **_k):
                    return lambda fn: fn

                def post(self, *_a, **_k):
                    return lambda fn: fn

            stub.APIRouter = _Router
            responses = types.ModuleType("fastapi.responses")

            class _JSONResponse:
                def __init__(self, content, status_code=200):
                    self.content = content
                    self.status_code = status_code
                    self.body = json.dumps(content).encode()

            responses.JSONResponse = _JSONResponse
            stub.responses = responses
            sys.modules["fastapi"] = stub
            sys.modules["fastapi.responses"] = responses
    from tasks import routes_phases
    return routes_phases


def _status_e_corpo(resultado):
    if isinstance(resultado, dict):
        return 200, resultado
    corpo = getattr(resultado, "content", None)
    if corpo is None:
        corpo = json.loads(resultado.body)
    return resultado.status_code, corpo


class MascoteBackendRoundTripTest(unittest.TestCase):
    def setUp(self):
        self.rotas = _importar_rotas()
        self.tmp = tempfile.TemporaryDirectory()
        self.env = mock.patch.dict(
            os.environ, {"MYRA_DATA_DIR": self.tmp.name})
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def get(self):
        status, corpo = _status_e_corpo(self.rotas.widget_preferences())
        self.assertEqual(status, 200)
        return corpo

    def post(self, payload):
        return _status_e_corpo(
            self.rotas.widget_preferences_save(payload))

    def test_nunca_salvo_mascot_none_e_autostart_padrao(self):
        corpo = self.get()
        self.assertIsNone(corpo["mascot"])
        self.assertIs(corpo["widget_autostart"], True)

    def test_round_trip_completo_cada_campo(self):
        status, corpo = self.post({"mascot": dict(COMPLETO)})
        self.assertEqual(status, 200)
        self.assertEqual(corpo["mascot"], ESPERADO)
        self.assertEqual(self.get()["mascot"], ESPERADO)

    def test_round_trip_parcial_campo_a_campo(self):
        # Cada campo sozinho: grava, relê e os demais ficam.
        casos = [
            ("shape", "wide"), ("colorMode", "personalizada"),
            ("color", "#112233"), ("eyeColor", "#445566"),
            ("eyeShape", "oval"), ("size", "pequeno"),
            ("sounds", False), ("eyeColor", ""), ("sounds", True),
        ]
        esperado = dict(self.rotas.MASCOT_DEFAULTS)
        for campo, valor in casos:
            status, corpo = self.post({"mascot": {campo: valor}})
            self.assertEqual(status, 200, (campo, corpo))
            esperado[campo] = valor
            self.assertEqual(corpo["mascot"], esperado, campo)
            self.assertEqual(self.get()["mascot"], esperado, campo)

    def test_todas_as_formas_olhos_e_tamanhos(self):
        for shape in ("round", "soft", "compact", "drop", "wide",
                      "tall", "large"):
            status, corpo = self.post({"mascot": {"shape": shape}})
            self.assertEqual((status, corpo["mascot"]["shape"]),
                             (200, shape))
        for eye in ("capsule", "oval"):
            status, corpo = self.post({"mascot": {"eyeShape": eye}})
            self.assertEqual(corpo["mascot"]["eyeShape"], eye)
        for size in ("pequeno", "normal", "grande"):
            status, corpo = self.post({"mascot": {"size": size}})
            self.assertEqual(corpo["mascot"]["size"], size)

    def test_persiste_em_disco_e_sobrevive_a_reinicio(self):
        self.post({"mascot": dict(COMPLETO)})
        arquivo = Path(self.tmp.name) / "widget_mascot.json"
        self.assertEqual(json.loads(arquivo.read_text("utf-8")), ESPERADO)
        # "Reiniciar": módulo recarregado relê do disco.
        rotas = importlib.reload(self.rotas)
        status, corpo = _status_e_corpo(rotas.widget_preferences())
        self.assertEqual(corpo["mascot"], ESPERADO)

    def test_invalido_recusado_sem_gravar_parcial(self):
        self.post({"mascot": dict(COMPLETO)})
        invalidos = [
            {"shape": "quadrada"}, {"colorMode": "arco-iris"},
            {"color": "roxo"}, {"color": "#12345"},
            {"eyeColor": "amarelo"}, {"eyeShape": "redondo"},
            {"size": "gigante"}, {"sounds": "sim"}, {"sounds": 1},
            {"defaultExpression": "beaming"},  # expressão manual: não
            {"shape": "wide", "size": "gigante"},  # parcial não grava
        ]
        for payload in invalidos:
            status, corpo = self.post({"mascot": payload})
            self.assertEqual(status, 422, payload)
            self.assertEqual(corpo["status"], "erro")
            self.assertEqual(self.get()["mascot"], ESPERADO, payload)

    def test_mascot_nao_objeto_e_payload_vazio(self):
        self.assertEqual(self.post({"mascot": "drop"})[0], 422)
        self.assertEqual(self.post({})[0], 422)
        self.assertEqual(self.post(None)[0], 422)

    def test_widget_autostart_continua_e_combina_com_mascote(self):
        status, corpo = self.post({"widget_autostart": False})
        self.assertEqual(status, 200)
        self.assertIs(corpo["widget_autostart"], False)
        self.assertIsNone(corpo["mascot"])
        status, corpo = self.post(
            {"widget_autostart": True, "mascot": {"size": "grande"}})
        self.assertIs(corpo["widget_autostart"], True)
        self.assertEqual(corpo["mascot"]["size"], "grande")
        self.assertIs(self.get()["widget_autostart"], True)


class MascoteFrontendContratoTest(unittest.TestCase):
    def trecho_avatar(self):
        inicio = MAIN.index("function setupAvatarSettings()")
        fim = MAIN.index("function setupOrbQuickActions()")
        return MAIN[inicio:fim]

    def test_previa_e_rascunho_sem_gravar_localstorage(self):
        trecho = self.trecho_avatar()
        # Prévia despacha o rascunho no detail, sem persistir.
        self.assertIn("detail: { settings: { ...cfg }, preview:", trecho)
        previa = trecho[trecho.index("const showPreview"):
                        trecho.index("const revert")]
        self.assertNotIn("localStorage.setItem", previa)
        self.assertIn("Prévia ao vivo", previa)

    def test_salvar_grava_backend_e_local_com_feedback(self):
        trecho = self.trecho_avatar()
        self.assertIn('method: "POST"', trecho)
        self.assertIn("127.0.0.1:8000/widget/preferences", trecho)
        self.assertIn("JSON.stringify({ mascot: cfg })", trecho)
        self.assertIn("persistLocal(saved)", trecho)
        self.assertIn('"Mascote salvo."', trecho)
        # Backend falhou: mantém local e avisa (não finge sucesso total).
        self.assertIn("backend não ", trecho)
        self.assertIn("salvo neste aparelho", trecho)

    def test_rele_backend_ao_abrir_e_sincroniza_controles(self):
        trecho = self.trecho_avatar()
        self.assertIn("const loadFromBackend", trecho)
        self.assertIn("void loadFromBackend();", trecho)
        # Abrir configurações relê; voltar guarda o rascunho (cores
        # nao se perdem no voltar, como tema/fundo).
        self.assertIn("if (isSettings) { void loadFromBackend(); }", trecho)
        self.assertIn("else if (isDirty()) { void save(); }", trecho)
        self.assertIn("syncControls();", trecho)
        self.assertIn('id="mascot-cancel"', HTML)

    def test_cancelar_reverte_para_salvo(self):
        trecho = self.trecho_avatar()
        self.assertIn("draft = { ...saved };", trecho)
        self.assertIn("applyToOrbs(saved, false);", trecho)
        self.assertIn("revert(true)", trecho)  # só Cancelar descarta

    def test_orbs_aplicam_detail_em_todos_os_modos(self):
        self.assertIn("event?.detail?.settings", ORB)
        self.assertIn("sanitizeMascotSettings(event.detail.settings)", ORB)
        self.assertIn("myraDefinition(this._theme, this._settings)", ORB)
        self.assertIn("this._settings?.size", ORB)
        self.assertIn("this._settings?.sounds", ORB)
        # Sem expressão manual salva.
        self.assertNotIn("settings.defaultExpression", ORB)

    def test_sanitize_descarta_expressao_e_invalidos(self):
        self.assertIn("export function sanitizeMascotSettings", ORB)
        for campo in ("shape", "colorMode", "eyeShape", "size",
                      "color", "eyeColor", "sounds"):
            self.assertIn(campo, ORB)


class BotaoTelefoneHeyMyraTest(unittest.TestCase):
    def botao(self):
        m = re.search(r'<button id="btn-hey-myra".*?</button>', HTML, re.S)
        self.assertIsNotNone(m)
        return m.group(0)

    def test_so_icone_svg_sem_texto_visivel(self):
        botao = self.botao()
        self.assertIn("<svg", botao)
        self.assertIn("hey-myra-phone-icon", botao)
        texto = re.sub(r"<[^>]+>", "", botao).strip()
        self.assertEqual(texto, "")
        self.assertNotIn(">Hey Myra<", botao)

    def test_aria_e_tooltip_mantem_hey_myra(self):
        botao = self.botao()
        self.assertIn('aria-label="Iniciar chamada Hey Myra"', botao)
        self.assertIn('title="Hey Myra', botao)
        self.assertIn('data-state="off"', botao)

    def test_estados_por_data_state_e_aria_sem_textcontent(self):
        trecho = MAIN[MAIN.index("function heyMyraSetState"):
                      MAIN.index("function heyMyraSpeak")]
        for estado in ("listening", "thinking", "speaking", "error"):
            self.assertIn(estado, trecho)
            self.assertIn(f'#btn-hey-myra[data-state="{estado}"]', CSS)
        self.assertIn("callBtn.dataset.state = state", trecho)
        self.assertIn('callBtn.setAttribute("aria-label", aria)', trecho)
        self.assertIn("callBtn.title = aria", trecho)
        # Nunca escreve texto no botão do widget (apagaria o ícone).
        self.assertNotIn("callBtn.textContent", trecho)
        # Configurações mantêm Ligar/Encerrar.
        self.assertIn('"Ligar" : "Encerrar"', trecho)
        self.assertIn('id="btn-hey-myra-settings"', HTML)

    def test_encerrar_continua_no_mesmo_botao(self):
        # toggleHeyMyra: ativo -> encerra (mesmo botão ícone).
        trecho = MAIN[MAIN.index("async function toggleHeyMyra"):]
        self.assertIn('heyMyraSetState("off", "Chamada encerrada.")', trecho)
        self.assertIn('getElementById("btn-hey-myra")', MAIN)

    def test_compacto_continua_sem_botao_chamada(self):
        self.assertIn('body[data-compact="on"] .view-idle #btn-hey-myra',
                      CSS)


if __name__ == "__main__":
    unittest.main()
