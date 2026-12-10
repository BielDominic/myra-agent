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

if __name__ == "__main__":
    for nome, fn in sorted(dict(globals()).items()):
        if nome.startswith("test_"):
            fn(); print("OK", nome)
