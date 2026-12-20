# -*- coding: utf-8 -*-
import datetime, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("MYRA_DATA_DIR", tempfile.mkdtemp(prefix="myra-gps-"))
from tasks import gps

LUGARES = {"Lisboa": {"nome": "Lisboa, Portugal", "lat": 38.7223, "lon": -9.1393},
           "Porto": {"nome": "Porto, Portugal", "lat": 41.1579, "lon": -8.6291},
           "Coimbra": {"nome": "Coimbra, Portugal", "lat": 40.2033, "lon": -8.4103}}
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


PHOTON = {"features": [
    {"geometry": {"coordinates": [-9.1393, 38.7223]},
     "properties": {"name": "Lisboa", "city": "Lisboa", "country": "Portugal",
                    "osm_value": "city"}},
    {"geometry": {"coordinates": [-9.1427, 38.7223]},
     "properties": {"name": "Aeroporto de Lisboa", "street": "Alameda das Comunidades",
                    "housenumber": "1", "postcode": "1700-111", "city": "Lisboa",
                    "country": "Portugal", "osm_value": "aerodrome"}},
    {"geometry": {"coordinates": [-9.1393, 38.7223]},
     "properties": {"name": "Lisboa", "city": "Lisboa", "country": "Portugal",
                    "osm_value": "city"}},
    {"geometry": {"coordinates": [999, 999]},
     "properties": {"name": "Inválido"}},
]}


def test_sugestoes_autocomplete():
    gps._SUGGEST_CACHE.clear()
    chamadas = []
    def sugerir(url):
        chamadas.append(url)
        assert "photon.komoot.io" in url and "q=Lisb" in url
        return PHOTON
    perto = {"lat": 38.7223, "lon": -9.1393}
    s = gps.suggest_places("Lisb", perto=perto, fontes={"sugerir": sugerir})
    assert [x["nome"] for x in s] == ["Lisboa", "Aeroporto de Lisboa"], s
    assert s[0]["distancia_km"] == 0.0
    assert "1700-111" in s[1]["endereco"] and "Lisboa" in s[1]["endereco"]
    assert s[1]["lat"] == 38.7223 and s[1]["lon"] == -9.1427
    # cache curto: segunda vez não chama o serviço
    assert gps.suggest_places("Lisb", perto=perto,
                              fontes={"sugerir": sugerir}) == s
    assert len(chamadas) == 1
    # consulta curta: [] sem chamar o serviço (anti-tempestade de pedidos)
    assert gps.suggest_places("Li", fontes={"sugerir": sugerir}) == []
    assert gps.suggest_places("", fontes={"sugerir": sugerir}) == []
    assert len(chamadas) == 1
    # limite respeitado
    gps._SUGGEST_CACHE.clear()
    assert len(gps.suggest_places("Lisb", limite=1,
                                  fontes={"sugerir": sugerir})) == 1
    # sem resultados é lista vazia honesta; serviço fora é erro honesto
    gps._SUGGEST_CACHE.clear()
    assert gps.suggest_places("Xyzabc", fontes={
        "sugerir": lambda url: {"features": []}}) == []
    gps._SUGGEST_CACHE.clear()
    _espera_value_error(lambda: gps.suggest_places(
        "Lisboa", fontes={"sugerir": lambda url: (_ for _ in ()).throw(OSError())}),
        "sugestões de endereços")
    gps._SUGGEST_CACHE.clear()


def test_rota_com_coordenadas_da_sugestao():
    # sugestão escolhida: coordenadas exatas mandam, sem re-geocodificar
    def resolve_proibido(x):
        raise AssertionError("não devia geocodificar " + x)
    fontes = dict(FONTES, resolve=resolve_proibido)
    p = gps.plan("Minha localização", "Aeroporto de Lisboa", sair=FORA,
                 fontes=fontes,
                 origem_coords={"nome": "Minha localização",
                                "lat": 38.7223, "lon": -9.1393},
                 destino_coords={"nome": "Aeroporto de Lisboa",
                                 "lat": 38.7742, "lon": -9.1342})
    assert p["destino"]["lat"] == 38.7742
    assert p["origem"]["nome"] == "Minha localização"
    # coordenadas inválidas da sugestão são ignoradas e resolve pelo nome
    p = gps.plan("Lisboa", "Porto", sair=FORA, fontes=FONTES,
                 destino_coords={"nome": "Porto", "lat": 999, "lon": 999})
    assert p["destino"]["nome"] == "Porto, Portugal"


def test_ui_gps_mapa_pesquisa_autocomplete():
    raiz = os.path.join(os.path.dirname(__file__), "..")
    js = open(os.path.join(raiz, "src", "gps-skill.js"), encoding="utf-8").read()
    for trecho in ("gps-shell", "Pesquisar destino ou endereço",
                   "/gps/suggest", "setTimeout(pesquisar, 350)",
                   "consulta.length < 3", "ArrowDown", "ArrowUp",
                   "Escape", "aria-activedescendant", "Sem resultados para",
                   "A pesquisar endereços", "myra-gps-recentes",
                   "Recentes e favoritos", "gps-zoom-mais", "gps-recentrar",
                   "gps-ver-rota", "destino_coords", "origem_coords",
                   "sugestões Photon", "pointerdown"):
        assert trecho in js, trecho
    agente = open(os.path.join(raiz, "agent.py"), encoding="utf-8").read()
    assert '"/gps/suggest"' in agente and "suggest_places" in agente



FONTES_AGENTE = dict(FONTES,
    sugerir=lambda url: PHOTON,
    pois=lambda query: {"elements": [
        {"lat": 40.21, "lon": -8.41,
         "tags": {"name": "Restaurante Perto", "amenity": "restaurant",
                  "addr:street": "Rua A"}},
        {"lat": 40.30, "lon": -8.50,
         "tags": {"name": "Restaurante Longe", "amenity": "restaurant"}}]})


def test_agente_interage_no_mapa():
    gps._reset_map_state_for_tests()
    # mostrar lugar: abre aba, marcador, centro, evento para a UI
    estado, texto = gps.handle_gps_prompt(
        "mostra Lisboa no mapa", fontes=FONTES_AGENTE)
    assert "Mostrei Lisboa" in texto
    assert estado["aberto"] and estado["destino"]["nome"].startswith("Lisboa")
    assert estado["centro"]["lat"] == 38.7223 and estado["centro"]["zoom"] >= 14
    eventos = gps.map_events(0)["eventos"]
    assert eventos[-1]["acao"] == "mostrar"
    # pesquisar/sugestões
    estado, texto = gps.handle_gps_prompt(
        "pesquisa endereços para Lisb no mapa", fontes=FONTES_AGENTE)
    assert "Aeroporto de Lisboa" in texto and estado["sugestoes"]
    # traçar rota da localização definida até destino; plano vai para a UI
    estado, texto = gps.handle_gps_prompt(
        "traça rota até Porto", agora=FORA, fontes=dict(
            FONTES_AGENTE, resolve=lambda x: LUGARES["Lisboa"] if x in ("", "Minha localização") else LUGARES[x]))
    assert "313.0 km" in texto and estado["plano"]["destino"]["nome"].startswith("Porto")
    assert gps.map_events(0)["eventos"][-1]["acao"] == "plano"
    # alternativas: listar e trocar
    estado, texto = gps.handle_gps_prompt("mostra alternativas", fontes=FONTES_AGENTE)
    assert "Alternativa 2" in texto
    estado, texto = gps.handle_gps_prompt("usa a alternativa 2", fontes=FONTES_AGENTE)
    assert estado["rota_atual"] == 1 and "330.0 km" in texto
    # mudar destino mantém origem
    estado, texto = gps.handle_gps_prompt(
        "muda o destino para Coimbra", agora=FORA, fontes=FONTES_AGENTE)
    assert estado["destino"]["nome"].startswith("Coimbra")
    assert estado["origem"]["nome"].startswith("Lisboa")
    # zoom e estado
    z0 = gps.map_state()["centro"]["zoom"]
    estado, _ = gps.handle_gps_prompt("aproxima o mapa", fontes=FONTES_AGENTE)
    assert estado["centro"]["zoom"] == z0 + 1
    estado, _ = gps.handle_gps_prompt("afasta o mapa", fontes=FONTES_AGENTE)
    assert estado["centro"]["zoom"] == z0
    estado, texto = gps.handle_gps_prompt("o que está no mapa?", fontes=FONTES_AGENTE)
    assert "No mapa agora" in texto and "destino Coimbra" in texto
    # favoritos: guardar destino atual, listar, remover
    estado, texto = gps.handle_gps_prompt(
        "guarda nos favoritos", fontes=FONTES_AGENTE)
    assert any(f["nome"].startswith("Coimbra") for f in estado["favoritos"])
    estado, texto = gps.executar_comando_mapa("favoritos", fontes=FONTES_AGENTE)
    assert "Coimbra" in texto
    estado, texto = gps.handle_gps_prompt(
        "remove Coimbra dos favoritos", fontes=FONTES_AGENTE)
    assert not estado["favoritos"]
    # POIs perto, ordenados por distância e marcados no estado
    estado, texto = gps.handle_gps_prompt(
        "restaurantes perto de mim", fontes=FONTES_AGENTE)
    assert "Restaurante Perto" in texto
    assert estado["pois"][0]["nome"] == "Restaurante Perto"
    estado, texto = gps.handle_gps_prompt("o que há perto daqui?",
                                          fontes=FONTES_AGENTE)
    assert "Perto daqui" in texto
    # clima/obras e passo a passo da rota atual
    estado, texto = gps.handle_gps_prompt("clima no caminho", fontes=FONTES_AGENTE)
    assert "chuva fraca" in texto
    estado, texto = gps.handle_gps_prompt(
        "passo a passo da rota", fontes=FONTES_AGENTE)
    assert "Passo a passo" in texto
    # recentrar sem localização: pede permissão, não inventa posição
    estado, texto = gps.handle_gps_prompt(
        "recentra em mim", fontes=FONTES_AGENTE)
    assert "permissão" in texto
    assert gps.map_events(0)["eventos"][-1]["acao"] == "pedir_localizacao"
    # com localização sincronizada pela UI (consentimento), centra nela
    gps.sync_map_state({"minha_localizacao": {"lat": 38.7, "lon": -9.1}})
    estado, texto = gps.handle_gps_prompt(
        "recentra em mim", fontes=FONTES_AGENTE)
    assert estado["centro"]["lat"] == 38.7
    assert "38.7" not in texto  # coordenadas nunca na resposta
    # limpar
    estado, texto = gps.handle_gps_prompt("limpa a rota", fontes=FONTES_AGENTE)
    assert estado["plano"] is None and estado["destino"] is None
    # abrir aba
    estado, texto = gps.handle_gps_prompt("abre a aba GPS", fontes=FONTES_AGENTE)
    assert estado["aberto"]


def test_agente_mapa_erros_honestos():
    gps._reset_map_state_for_tests()
    estado, texto = gps.handle_gps_prompt(
        "mostra Xyzabc no mapa", fontes=FONTES_AGENTE)
    assert estado is None and "GPS:" in texto
    def rebenta(url):
        raise OSError("fora")
    gps._SUGGEST_CACHE.clear()
    estado, texto = gps.handle_gps_prompt(
        "pesquisa endereços para Lisboa no mapa",
        fontes=dict(FONTES_AGENTE, sugerir=rebenta))
    assert estado is None and "indisponível" in texto
    estado, texto = gps.executar_comando_mapa("alternativas",
                                              fontes=FONTES_AGENTE)
    assert "Ainda não há alternativas" in texto
    # não rouba conversa comum
    assert gps.handle_gps_prompt("mostra-me uma música", fontes=FONTES_AGENTE) is None
    assert gps.handle_gps_prompt("aproxima a reunião de amanhã",
                                 fontes=FONTES_AGENTE) is None


def test_ui_aplica_comandos_do_agente():
    raiz = os.path.join(os.path.dirname(__file__), "..")
    js = open(os.path.join(raiz, "src", "gps-skill.js"), encoding="utf-8").read()
    for trecho in ("/gps/events", "/gps/state", "aplicarEstadoAgente",
                   "pedir_localizacao", "marcadoresPoi", "setInterval",
                   "Peça à Myra no chat", "mostra o Aeroporto de Lisboa no mapa"):
        assert trecho in js, trecho
    agente = open(os.path.join(raiz, "agent.py"), encoding="utf-8").read()
    for trecho in ('"/gps/state"', '"/gps/events"', '"/gps/command"',
                   "executar_comando_mapa"):
        assert trecho in agente, trecho
    ferramentas = open(os.path.join(raiz, "tasks", "structured_tools.py"),
                       encoding="utf-8").read()
    assert '"gps_map"' in ferramentas and "/gps/command" in ferramentas


if __name__ == "__main__":
    for nome, fn in sorted(dict(globals()).items()):
        if nome.startswith("test_"):
            fn(); print("OK", nome)
