# -*- coding: utf-8 -*-
import datetime, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MYRA_DATA_DIR", tempfile.mkdtemp(prefix="myra-gps-"))
from tasks import gps

LUGARES = {"Lisboa": {"nome": "Lisboa, Portugal", "lat": 38.7223, "lon": -9.1393},
           "Porto": {"nome": "Porto, Portugal", "lat": 41.1579, "lon": -8.6291}}
FONTES = {
    "resolve": lambda x: LUGARES[x] if x in LUGARES else (_ for _ in ()).throw(ValueError("não encontrei")),
    "rota": lambda: {"routes": [
        {"duration": 10800, "distance": 313000, "legs": [{"summary": "A1", "steps": [
            {"name": "A1", "distance": 300000}, {"name": "A20", "distance": 5000}]}]},
        {"duration": 12600, "distance": 330000, "legs": [{"summary": "A8", "steps": [
            {"name": "A8", "distance": 320000}]}]}]},
    "clima": lambda p: {"current": {"temperature_2m": 18, "weather_code": 61,
                                     "wind_speed_10m": 20, "precipitation": 1.2}},
    "eventos": lambda bbox: {"elements": [
        {"tags": {"name": "A1 km 120", "highway": "construction"}}]},
}
PICO = datetime.datetime(2026, 12, 11, 8, 0)   # sexta 08:00
FORA = datetime.datetime(2026, 12, 11, 11, 0)

def test_plano_completo_saindo_agora():
    p = gps.plan("Lisboa", "Porto", sair=PICO, fontes=FONTES)
    assert p["minutos_base"] == 180 and p["minutos_estimados"] == 234  # +30% ponta
    assert p["chegar_as"] == "11:54" and p["rotas"][0]["km"] == 313.0
    assert "Alternativa 2" in p["texto"] and "chuva fraca" in p["texto"]
    assert "via em construção/obras: A1 km 120" in p["texto"]
    assert "não tenho congestionamento/incidentes ao vivo" in p["texto"]

def test_chegar_a_tempo_hora_de_sair():
    chegar = datetime.datetime(2026, 12, 11, 15, 0)
    p = gps.plan("Lisboa", "Porto", chegar=chegar, margem_min=10, fontes=FONTES)
    assert p["sair_as"] == "11:50"  # 180 + 10 margem, sem ponta às 15h

def test_prompt_gps_e_nao_rouba_resto():
    # origem definida nas settings via resolve injetado não cobre settings;
    # usa forma de dois lugares e chegar-a-tempo com destino conhecido
    r = gps.handle_gps_prompt("quanto tempo de Lisboa para Porto saindo agora",
                              agora=FORA, fontes=FONTES)
    assert r and "313.0 km" in r[1]
    r = gps.handle_gps_prompt("distância de Lisboa a Porto", agora=FORA, fontes=FONTES)
    assert r and "linha reta" in r[1]
    assert gps.handle_gps_prompt("toca uma música", fontes=FONTES) is None
    assert gps.handle_gps_prompt("me lembra de ligar amanhã", fontes=FONTES) is None
    assert gps.handle_gps_prompt("cria um documento sobre Lisboa", fontes=FONTES) is None

def test_agenda_local_e_ui_gps():
    from tasks import agenda
    item = agenda.create({"titulo": "Dentista", "data": "2026-12-20",
                          "hora": "09:30", "local": "Porto"})
    assert item["local"] == "Porto"
    assert agenda.update(item["id"], {"local": "Lisboa"})["local"] == "Lisboa"
    raiz = os.path.join(os.path.dirname(__file__), "..")
    agenda_js = open(os.path.join(raiz, "src", "agenda.js"), encoding="utf-8").read()
    # GPS é skill própria, NÃO cartão da Agenda; Agenda só integra (botão Rota)
    assert "GPS e rotas" not in agenda_js and "ag-gps" not in agenda_js
    assert "data-ag-rota" in agenda_js and "myra:gps-rota" in agenda_js
    assert "data-ag-editar" in agenda_js and "✏️ Editar" in agenda_js
    skill_js = open(os.path.join(raiz, "src", "gps-skill.js"), encoding="utf-8").read()
    assert "GPS e rotas" in skill_js and "/gps/route" in skill_js
    assert "myra:gps-rota" in skill_js and "view-gps" in skill_js
    html = open(os.path.join(raiz, "src", "desktop.html"), encoding="utf-8").read()
    assert "gps-skill.js" in html
    from tasks import skills_import
    nomes = [e["name"] for e in skills_import.catalog()]
    assert "gps-rotas" in nomes, nomes

def _espera_value_error(fn, trecho):
    try:
        fn()
    except ValueError as exc:
        assert trecho in str(exc), exc
        return
    raise AssertionError(f"devia levantar ValueError com {trecho!r}")


def test_validacao_destino_e_coordenadas():
    # destino vazio NÃO resolve para a própria localização em silêncio
    _espera_value_error(lambda: gps.plan("Lisboa", "", fontes=FONTES),
                        "indique o destino")
    _espera_value_error(lambda: gps.plan("Lisboa", "minha localização",
                                         fontes=FONTES), "indique o destino")
    _espera_value_error(lambda: gps.resolve_place("999,999"), "coordenadas inválidas")
    _espera_value_error(lambda: gps.resolve_place("-91,0"), "coordenadas inválidas")
    assert gps.resolve_place("38.7223,-9.1393")["lat"] == 38.7223
    # origem == destino
    _espera_value_error(lambda: gps.plan("Lisboa", "Lisboa", fontes=FONTES),
                        "mesmo lugar")
    # sem localização definida: erro claro, não inventa posição
    _espera_value_error(lambda: gps.resolve_place("", {}), "não sei onde você está")
    assert gps.resolve_place("", {"latitude": 38.7, "longitude": -9.1,
                                  "cidade_detectada": "Lisboa"})["nome"] == "Lisboa"


def test_servico_fora_nao_propaga():
    def rebenta(*a, **k):
        raise OSError("rede fora")
    fontes = dict(FONTES, rota=rebenta)
    _espera_value_error(lambda: gps.plan("Lisboa", "Porto", fontes=fontes),
                        "serviço de rotas")
    # prompt/chat/voz: devolve mensagem honesta, nunca propaga exceção
    r = gps.handle_gps_prompt("quanto tempo de Lisboa para Porto",
                              agora=FORA, fontes=fontes)
    assert r and "indisponível" in r[1]
    # geocodificação fora do ar
    from tasks import connectors_free
    original = connectors_free.osm_geocode
    connectors_free.osm_geocode = rebenta
    try:
        _espera_value_error(lambda: gps.resolve_place("Lisboa"), "Nominatim")
    finally:
        connectors_free.osm_geocode = original
    # destino inválido (não encontrado)
    r = gps.handle_gps_prompt("quanto tempo de Lisboa para Xyzabc",
                              agora=FORA, fontes=FONTES)
    assert r and "GPS:" in r[1]


def test_passos_e_geometria_reais():
    rota = {"duration": 600, "distance": 8000,
            "geometry": {"coordinates": [[-9.14, 38.72], [-9.10, 38.75],
                                         [-9.05, 38.80]]},
            "legs": [{"summary": "A1", "steps": [
                {"name": "Rua A", "distance": 100,
                 "maneuver": {"type": "depart"}},
                {"name": "Rua B", "distance": 500,
                 "maneuver": {"type": "turn", "modifier": "left"}},
                {"name": "A1", "distance": 7000,
                 "maneuver": {"type": "continue"}},
                {"name": "Rua C", "distance": 400,
                 "maneuver": {"type": "roundabout", "exit": 2}},
                {"name": "Rua C", "distance": 0,
                 "maneuver": {"type": "arrive"}}]}]}
    fontes = dict(FONTES, rota=lambda: {"routes": [rota]})
    p = gps.plan("Lisboa", "Porto", sair=FORA, fontes=fontes)
    passos = p["rotas"][0]["passos"]
    textos = [s["instrucao"] for s in passos]
    assert textos[0].startswith("Saia"), textos
    assert "Vire à esquerda para Rua B" in textos, textos
    assert "Continue em A1" in textos, textos
    assert any("rotunda, saída 2" in t for t in textos), textos
    assert textos[-1] == "Chegou ao destino", textos
    assert p["rotas"][0]["geometria"][0] == [38.72, -9.14]  # [lat, lon]
    assert len(p["rotas"][0]["geometria"]) == 3


def test_eventos_caixas_e_dedupe():
    chamadas = []
    def eventos(bbox):
        chamadas.append(bbox)
        return {"elements": [{"tags": {"name": "A1 km 120",
                                        "highway": "construction"}}]}
    linhas = gps.events_along(LUGARES["Lisboa"], LUGARES["Porto"],
                              {"eventos": eventos})
    assert len(chamadas) == 3  # origem/meio/destino, não retângulo inteiro
    assert linhas == ["⚠ via em construção/obras: A1 km 120"]  # sem duplicar
    fora = gps.events_along(LUGARES["Lisboa"], LUGARES["Porto"],
                            {"eventos": lambda bbox: (_ for _ in ()).throw(OSError())})
    assert "não consegui consultar" in fora[0]


def test_ui_gps_mapa_localizacao_favoritos():
    raiz = os.path.join(os.path.dirname(__file__), "..")
    js = open(os.path.join(raiz, "src", "gps-skill.js"), encoding="utf-8").read()
    for trecho in ("tile.openstreetmap.org", "© OpenStreetMap",
                   "navigator.geolocation", "Permissão de localização negada",
                   "myra-gps-favoritos", "Indique o destino",
                   "sem acompanhamento ao vivo", "Instruções passo a passo",
                   "Backend offline", "Sessão local expirada"):
        assert trecho in js, trecho
    # não promete Waze/navegação ao vivo como se existisse
    assert "estilo Waze" in js and "não há" in js


if __name__ == "__main__":
    for nome, fn in sorted(dict(globals()).items()):
        if nome.startswith("test_"):
            fn(); print("OK", nome)
