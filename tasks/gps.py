# -*- coding: utf-8 -*-
"""Serviços de GPS/rotas da Myra (próximo bloco).

Tempo para chegar saindo agora, distância, alternativas, condições
(clima na origem/meio/destino), eventos no caminho (obras/restrições
registadas no OpenStreetMap) e planeamento (hora de sair para chegar
a tempo, com margem). Fontes reais e gratuitas, sem chave:
Nominatim (geocodificação), OSRM/FOSSGIS (rotas carro/bicicleta/a pé),
Overpass (obras/restrições OSM) e Open-Meteo (clima).

Limite honesto: congestionamento/incidentes AO VIVO exigem fonte paga
(TomTom/HERE/Google) ou chave do usuário — sem isso a Myra NÃO finge:
mostra o tempo de rota em condições normais + uma estimativa típica
de hora de ponta, rotulada como estimativa, e as obras/restrições que
o OSM tem registadas perto da origem/meio/destino da rota. Também não
há navegação ao vivo estilo Waze (sem acompanhamento da posição, sem
alertas da comunidade, sem recálculo em andamento): há mapa da rota,
instruções passo a passo da rota calculada e hora de sair/chegar.
Para ligar trânsito ao vivo um dia: chave TomTom/HERE do utilizador e
substituir typical_traffic_factor() por chamada a essa fonte — até lá
nenhuma chave é pedida nem fingida.
"""
from __future__ import annotations

import copy
import datetime
import json
import math
import re
import threading
import time
import unicodedata
import urllib.parse
import urllib.request

from tasks import connectors_free

PROFILES = {"carro": "routed-car", "bicicleta": "routed-bike", "pe": "routed-foot"}
WEATHER_CODES = {0: "céu limpo", 1: "poucas nuvens", 2: "parcialmente nublado",
                 3: "nublado", 45: "nevoeiro", 48: "nevoeiro", 51: "chuvisco",
                 53: "chuvisco", 55: "chuvisco", 61: "chuva fraca", 63: "chuva",
                 65: "chuva forte", 71: "neve fraca", 73: "neve", 75: "neve forte",
                 80: "aguaceiros", 81: "aguaceiros", 82: "aguaceiros fortes",
                 95: "trovoada", 96: "trovoada com granizo", 99: "trovoada com granizo"}


def _norm(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode().lower()


def _get_json(url: str, timeout: int = 20):
    req = urllib.request.Request(url, headers=connectors_free.UA)
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def resolve_place(lugar: str, settings: dict | None = None) -> dict:
    """Nome/coordenadas/'minha localização' -> {nome, lat, lon}."""
    texto = str(lugar or "").strip()
    s = settings or {}
    if _norm(texto) in ("", "aqui", "minha localizacao", "minha casa", "casa",
                        "onde estou", "localizacao atual", "my location", "home"):
        if s.get("latitude") is not None and s.get("longitude") is not None:
            return {"nome": s.get("cidade_detectada") or "sua localização",
                    "lat": float(s["latitude"]), "lon": float(s["longitude"])}
        if s.get("origem"):
            return resolve_place(s["origem"], {})
        if s.get("cidade"):
            return resolve_place(s["cidade"], {})
        raise ValueError("não sei onde você está: ative “Usar minha localização” "
                         "ou defina a cidade/origem nas configurações do resumo")
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)", texto)
    if m:
        lat, lon = float(m.group(1)), float(m.group(2))
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f"coordenadas inválidas: “{texto}” "
                             "(latitude -90..90, longitude -180..180)")
        return {"nome": texto, "lat": lat, "lon": lon}
    try:
        achados = connectors_free.osm_geocode(texto, limit=1)
    except Exception:
        raise ValueError("serviço de mapa (Nominatim/OpenStreetMap) "
                         "indisponível agora — verifique a ligação e "
                         "tente outra vez") from None
    if not achados:
        raise ValueError(f"não encontrei “{texto}” no mapa")
    p = achados[0]
    return {"nome": p["nome"], "lat": float(p["lat"]), "lon": float(p["lon"])}


# ------------------------------------------------------- auto-complete
# Sugestões enquanto escreve: Photon (komoot), serviço de geocodificação
# sobre dados OpenStreetMap feito para auto-complete. O Nominatim público
# NÃO permite auto-complete na sua política de uso, por isso as sugestões
# não vão para lá; o Nominatim continua só para resolver um lugar final.
# Proteções: mínimo de 3 caracteres, limite de resultados, cache curto e
# o frontend faz debounce — sem tempestade de pedidos a cada tecla.
_SUGGEST_CACHE: dict = {}
_SUGGEST_TTL = 300  # segundos


def _sugestao_de_feature(feature: dict, perto: dict | None) -> dict | None:
    props = feature.get("properties") or {}
    coords = ((feature.get("geometry") or {}).get("coordinates") or [])
    if len(coords) < 2:
        return None
    try:
        lat, lon = float(coords[1]), float(coords[0])
    except (TypeError, ValueError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    rua = " ".join(x for x in (props.get("street"),
                               str(props.get("housenumber") or "")) if x).strip()
    nome = (props.get("name") or rua or props.get("city")
            or props.get("state") or props.get("country") or "").strip()
    if not nome:
        return None
    partes = []
    for parte in (rua if rua != nome else "", props.get("postcode"),
                  props.get("city"), props.get("county"),
                  props.get("state"), props.get("country")):
        parte = str(parte or "").strip()
        if parte and parte != nome and parte not in partes:
            partes.append(parte)
    sug = {"nome": nome, "endereco": ", ".join(partes),
           "lat": lat, "lon": lon,
           "tipo": str(props.get("osm_value") or props.get("type") or "")}
    if perto and perto.get("lat") is not None and perto.get("lon") is not None:
        sug["distancia_km"] = _haversine_km(
            {"lat": float(perto["lat"]), "lon": float(perto["lon"])}, sug)
    return sug


def suggest_places(consulta: str, perto: dict | None = None,
                   limite: int = 6, fontes: dict | None = None) -> list[dict]:
    """Auto-complete de endereços/lugares (Photon/OSM), com cache curto.

    Consulta curta demais devolve [] sem chamar o serviço. Falha do
    serviço levanta ValueError honesto (a UI mostra erro, não finge
    "sem resultados"). `fontes["sugerir"]` injeta a resposta bruta do
    Photon nos testes."""
    texto = str(consulta or "").strip()
    if len(texto) < 3:
        return []
    limite = max(1, min(8, int(limite or 6)))
    chave = (_norm(texto), limite,
             round(float(perto["lat"]), 2) if perto and perto.get("lat") is not None else None,
             round(float(perto["lon"]), 2) if perto and perto.get("lon") is not None else None)
    agora = time.monotonic()
    em_cache = _SUGGEST_CACHE.get(chave)
    if em_cache and agora - em_cache[0] < _SUGGEST_TTL:
        return [dict(s) for s in em_cache[1]]
    params = {"q": texto, "limit": limite, "lang": "default"}
    if perto and perto.get("lat") is not None and perto.get("lon") is not None:
        params["lat"] = float(perto["lat"])
        params["lon"] = float(perto["lon"])
    url = "https://photon.komoot.io/api/?" + urllib.parse.urlencode(params)
    try:
        dados = (fontes or {}).get("sugerir")
        dados = dados(url) if dados else _get_json(url, timeout=10)
    except ValueError:
        raise
    except Exception:
        raise ValueError("serviço de sugestões de endereços (Photon/"
                         "OpenStreetMap) indisponível agora — verifique a "
                         "ligação e tente outra vez") from None
    sugestoes, vistos = [], set()
    for feature in (dados or {}).get("features") or []:
        sug = _sugestao_de_feature(feature, perto)
        if not sug:
            continue
        marca = (sug["nome"], sug["endereco"],
                 round(sug["lat"], 5), round(sug["lon"], 5))
        if marca in vistos:
            continue
        vistos.add(marca)
        sugestoes.append(sug)
        if len(sugestoes) >= limite:
            break
    if len(_SUGGEST_CACHE) > 200:
        _SUGGEST_CACHE.clear()
    _SUGGEST_CACHE[chave] = (agora, [dict(s) for s in sugestoes])
    return sugestoes


def _haversine_km(a: dict, b: dict) -> float:
    r = 6371.0
    la1, la2 = math.radians(a["lat"]), math.radians(b["lat"])
    dla = math.radians(b["lat"] - a["lat"]); dlo = math.radians(b["lon"] - a["lon"])
    h = math.sin(dla / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin(dlo / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(h)), 1)


def typical_traffic_factor(quando: datetime.datetime, modo: str = "carro") -> tuple[float, str]:
    """Estimativa TÍPICA (não ao vivo) de hora de ponta, dias úteis."""
    if modo != "carro" or quando.weekday() >= 5:
        return 1.0, ""
    h = quando.hour + quando.minute / 60
    if 7.5 <= h < 9.5 or 17 <= h < 19.5:
        return 1.30, "hora de ponta típica de dia útil (+~30% estimado)"
    if 7 <= h < 7.5 or 9.5 <= h < 10.5 or 16 <= h < 17 or 19.5 <= h < 20.5:
        return 1.15, "trânsito típico moderado (+~15% estimado)"
    return 1.0, ""


_MANOBRAS = {
    ("depart", None): "Saia", ("arrive", None): "Chegou ao destino",
    ("turn", "left"): "Vire à esquerda", ("turn", "right"): "Vire à direita",
    ("turn", "slight left"): "Mantenha-se à esquerda",
    ("turn", "slight right"): "Mantenha-se à direita",
    ("turn", "sharp left"): "Vire bem à esquerda",
    ("turn", "sharp right"): "Vire bem à direita",
    ("turn", "straight"): "Siga em frente", ("turn", "uturn"): "Faça inversão de marcha",
    ("continue", None): "Continue", ("new name", None): "Continue",
    ("merge", None): "Entre", ("on ramp", None): "Entre na rampa",
    ("off ramp", None): "Saia pela rampa", ("fork", "left"): "Na bifurcação, à esquerda",
    ("fork", "right"): "Na bifurcação, à direita",
    ("end of road", "left"): "No fim da via, à esquerda",
    ("end of road", "right"): "No fim da via, à direita",
    ("roundabout", None): "Na rotunda", ("rotary", None): "Na rotunda",
    ("roundabout turn", None): "Na rotunda",
}


def _instrucao(step: dict) -> str:
    manobra = step.get("maneuver") or {}
    tipo, mod = manobra.get("type"), manobra.get("modifier")
    base = (_MANOBRAS.get((tipo, mod)) or _MANOBRAS.get((tipo, None))
            or ("Continue" if tipo in (None, "continue") else "Siga"))
    if tipo in ("roundabout", "rotary", "roundabout turn") and manobra.get("exit"):
        base += f", saída {manobra['exit']}"
    nome = (step.get("name") or "").strip()
    ref = (step.get("ref") or "").strip()
    via = nome or ref
    if via and tipo != "arrive":
        prep = "para" if base.startswith(("Vire", "Entre", "Saia")) else "em"
        base += f" {prep} {via}"
    return base


def _passos(rota_osrm: dict) -> list[dict]:
    """Instruções passo a passo reais dos steps do OSRM (sem inventar).

    Agrupa trechos curtos de 'continue' na mesma via; mantém manobras."""
    passos = []
    for leg in rota_osrm.get("legs") or []:
        for step in leg.get("steps") or []:
            dist = float(step.get("distance") or 0)
            texto = _instrucao(step)
            if (passos and texto.startswith("Continue")
                    and passos[-1]["instrucao"] == texto):
                passos[-1]["metros"] += round(dist)
                continue
            if dist < 30 and passos and not texto.startswith("Chegou"):
                passos[-1]["metros"] += round(dist)
                continue
            passos.append({"instrucao": texto, "metros": round(dist),
                           "via": (step.get("name") or "").strip()})
    return passos[:60]


def _geometria(rota_osrm: dict) -> list[list[float]]:
    """Polyline [lat, lon] da rota (geojson simplificado), com teto."""
    coords = ((rota_osrm.get("geometry") or {}).get("coordinates") or [])
    pontos = [[float(c[1]), float(c[0])] for c in coords
              if isinstance(c, (list, tuple)) and len(c) >= 2]
    if len(pontos) > 400:
        passo = len(pontos) / 400
        pontos = [pontos[int(i * passo)] for i in range(400)] + [pontos[-1]]
    return pontos


def _coords_validas(coords) -> dict | None:
    """Coordenadas escolhidas numa sugestão do auto-complete (validadas)."""
    if not isinstance(coords, dict):
        return None
    try:
        lat, lon = float(coords["lat"]), float(coords["lon"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    nome = str(coords.get("nome") or "").strip() or f"{lat:.5f},{lon:.5f}"
    return {"nome": nome, "lat": lat, "lon": lon}


def route(origem: str, destino: str, modo: str = "carro",
          settings: dict | None = None, fontes: dict | None = None,
          origem_coords=None, destino_coords=None) -> dict:
    fontes = fontes or {}
    modo = modo if modo in PROFILES else "carro"
    if not str(destino or "").strip() or _norm(destino) in (
            "aqui", "minha localizacao", "onde estou", "localizacao atual",
            "my location"):
        # Destino vazio NÃO é "minha localização": isso gerava rota para
        # a própria posição em silêncio. Origem vazia sim, é a posição.
        raise ValueError("indique o destino da rota")
    resolver = fontes.get("resolve") or (lambda x: resolve_place(x, settings))
    # Sugestão escolhida no auto-complete traz coordenadas exatas: usar
    # essas, não voltar a geocodificar o nome (podia cair noutro lugar).
    a = _coords_validas(origem_coords) or resolver(origem)
    b = _coords_validas(destino_coords) or resolver(destino)
    if abs(a["lat"] - b["lat"]) < 1e-5 and abs(a["lon"] - b["lon"]) < 1e-5:
        raise ValueError("origem e destino são o mesmo lugar — "
                         "indique um destino diferente")
    coords = f"{a['lon']},{a['lat']};{b['lon']},{b['lat']}"
    url = (f"https://routing.openstreetmap.de/{PROFILES[modo]}/route/v1/driving/"
           f"{coords}?overview=full&geometries=geojson"
           f"&alternatives=true&steps=true")
    try:
        dados = (fontes.get("rota") or (lambda: _get_json(url)))()
    except ValueError:
        raise
    except Exception:
        raise ValueError("serviço de rotas (OSRM/OpenStreetMap) "
                         "indisponível agora — verifique a ligação e "
                         "tente outra vez") from None
    rotas = dados.get("routes") or []
    if not rotas:
        raise ValueError("sem rota entre origem e destino "
                         f"({dados.get('code') or 'sem resultado'})")
    out = []
    for r in rotas[:3]:
        vias = []
        for leg in r.get("legs") or []:
            for step in leg.get("steps") or []:
                nome = (step.get("name") or "").strip()
                if nome and nome not in vias and step.get("distance", 0) >= 300:
                    vias.append(nome)
        out.append({"minutos": round(r["duration"] / 60),
                    "km": round(r["distance"] / 1000, 1),
                    "vias": vias[:6],
                    "passos": _passos(r),
                    "geometria": _geometria(r),
                    "resumo": (r.get("legs") or [{}])[0].get("summary", "")})
    return {"origem": a, "destino": b, "modo": modo, "rotas": out,
            "distancia_reta_km": _haversine_km(a, b)}


def weather_along(pontos: list[dict], fontes: dict | None = None) -> list[str]:
    """Clima agora em origem/meio/destino (Open-Meteo), honesto em erro."""
    fontes = fontes or {}
    if len(pontos) > 1:  # 3 consultas Open-Meteo em paralelo
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=3) as ex:
            partes = list(ex.map(lambda rp: weather_along([rp], fontes), pontos))
        return [linha for parte in partes for linha in parte]
    linhas = []
    for rotulo, p in pontos:
        try:
            if fontes.get("clima"):
                dados = fontes["clima"](p)
            else:
                dados = _get_json("https://api.open-meteo.com/v1/forecast?" +
                                  urllib.parse.urlencode({
                                      "latitude": p["lat"], "longitude": p["lon"],
                                      "current": "temperature_2m,weather_code,"
                                                 "wind_speed_10m,precipitation",
                                      "timezone": "auto"}), timeout=15)
            atual = dados.get("current") or {}
            if dados.get("error") or not atual:
                raise ValueError(dados.get("reason") or "sem dados")
            cond = WEATHER_CODES.get(atual.get("weather_code"), "condição variável")
            linhas.append(f"{rotulo}: {atual.get('temperature_2m')}°C, {cond}, "
                          f"vento {atual.get('wind_speed_10m')} km/h"
                          + (f", precipitação {atual.get('precipitation')} mm"
                             if atual.get("precipitation") else ""))
        except Exception:
            linhas.append(f"{rotulo}: clima indisponível agora (fonte gratuita).")
    return linhas


def _eventos_caixa(bbox: str, fontes: dict):
    """(elementos, falhou) de uma caixa Overpass."""
    query = (f"[out:json][timeout:8];("
             f"way[highway=construction]({bbox});"
             f"node[barrier=construction]({bbox});"
             f"way[construction][highway]({bbox});"
             f");out tags center 15;")
    try:
        if fontes.get("eventos"):
            dados = fontes["eventos"](bbox)
        else:
            req = urllib.request.Request(
                "https://overpass-api.de/api/interpreter",
                data=urllib.parse.urlencode({"data": query}).encode(),
                headers=connectors_free.UA)
            with urllib.request.urlopen(req, timeout=10) as response:
                dados = json.loads(response.read().decode("utf-8"))
        return dados.get("elements") or [], False
    except Exception:
        return [], True


def _formatar_eventos(elementos, falhas, total_caixas) -> list[str]:
    if falhas == total_caixas:
        return ["Eventos no caminho: não consegui consultar obras/restrições "
                "do OpenStreetMap agora."]
    linhas, vistos = [], set()
    for el in elementos:
        tags = el.get("tags") or {}
        nome = tags.get("name") or tags.get("ref") or "via sem nome"
        tipo = ("obra/barreira" if tags.get("barrier") == "construction"
                else "via em construção/obras")
        linha = f"⚠ {tipo}: {nome}" + (
            f" ({tags['description']})" if tags.get("description") else "")
        if linha not in vistos:
            vistos.add(linha)
            linhas.append(linha)
        if len(linhas) >= 8:
            break
    return linhas or ["Eventos no caminho: nenhuma obra/restrição registada "
                      "no OpenStreetMap perto da origem/meio/destino "
                      "(não é trânsito ao vivo)."]


def events_along(a: dict, b: dict, fontes: dict | None = None) -> list[str]:
    """Obras/restrições registadas no OSM perto da rota (Overpass).

    Não são incidentes ao vivo: são registos do mapa (obras, vias em
    construção, barreiras). Consulta caixas pequenas na origem, meio e
    destino, em paralelo — o retângulo inteiro de uma rota longa (ex.
    Lisboa-Porto) fazia a consulta falhar por timeout. Sem registos,
    diz isso sem inventar."""
    fontes = fontes or {}
    meio = {"lat": (a["lat"] + b["lat"]) / 2, "lon": (a["lon"] + b["lon"]) / 2}
    margem = 0.04  # ~4 km
    caixas = []
    for p in (a, meio, b):
        bbox = (f"{p['lat']-margem},{p['lon']-margem},"
                f"{p['lat']+margem},{p['lon']+margem}")
        if bbox not in caixas:
            caixas.append(bbox)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=3) as ex:
        partes = list(ex.map(lambda cx: _eventos_caixa(cx, fontes), caixas))
    elementos = [el for els, _ in partes for el in els]
    falhas = sum(1 for _, falhou in partes if falhou)
    return _formatar_eventos(elementos, falhas, len(caixas))

def plan(origem: str, destino: str, modo: str = "carro",
         sair: datetime.datetime | None = None,
         chegar: datetime.datetime | None = None, margem_min: int = 10,
         settings: dict | None = None, fontes: dict | None = None,
         origem_coords=None, destino_coords=None) -> dict:
    """Planeamento completo: rota + trânsito típico + clima + eventos +
    hora de chegada (saindo agora) ou de saída (para chegar a tempo)."""
    agora = sair or datetime.datetime.now()
    r = route(origem, destino, modo, settings, fontes,
              origem_coords=origem_coords, destino_coords=destino_coords)
    principal = r["rotas"][0]
    referencia = chegar or agora
    fator, nota_transito = typical_traffic_factor(referencia, modo)
    minutos = round(principal["minutos"] * fator)
    resultado = {**r, "minutos_base": principal["minutos"],
                 "minutos_estimados": minutos, "nota_transito": nota_transito,
                 "margem_min": margem_min}
    if chegar:
        sair_as = chegar - datetime.timedelta(minutes=minutos + margem_min)
        resultado["chegar_as"] = chegar.strftime("%H:%M")
        resultado["sair_as"] = sair_as.strftime("%H:%M")
        resultado["sair_data"] = sair_as.date().isoformat()
    else:
        chegada = agora + datetime.timedelta(minutes=minutos)
        resultado["sair_as"] = agora.strftime("%H:%M")
        resultado["chegar_as"] = chegada.strftime("%H:%M")
    meio = {"nome": "meio do caminho",
            "lat": (r["origem"]["lat"] + r["destino"]["lat"]) / 2,
            "lon": (r["origem"]["lon"] + r["destino"]["lon"]) / 2}
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=2) as ex:
        f_clima = ex.submit(weather_along,
                            [("Origem", r["origem"]), ("Meio do caminho", meio),
                             ("Destino", r["destino"])], fontes)
        f_eventos = ex.submit(events_along, r["origem"], r["destino"], fontes)
        resultado["clima"] = f_clima.result()
        resultado["eventos"] = f_eventos.result()
    resultado["texto"] = format_plan(resultado)
    return resultado


def _fmt_min(minutos: int) -> str:
    if minutos < 60:
        return f"{minutos} min"
    return f"{minutos // 60}h{minutos % 60:02d}"


def format_plan(p: dict) -> str:
    principal = p["rotas"][0]
    modo = {"carro": "de carro", "bicicleta": "de bicicleta", "pe": "a pé"}[p["modo"]]
    linhas = [f"🧭 {p['origem']['nome'].split(',')[0]} → "
              f"{p['destino']['nome'].split(',')[0]} ({modo}): "
              f"{principal['km']} km de rota "
              f"({p['distancia_reta_km']} km em linha reta).",
              f"⏱ Saindo às {p['sair_as']}, chegada estimada às {p['chegar_as']} "
              f"— cerca de {_fmt_min(p['minutos_estimados'])}"
              + (f" (rota normal {_fmt_min(p['minutos_base'])}; {p['nota_transito']})"
                 if p["nota_transito"] else " em condições normais de rota") + "."]
    if principal["vias"]:
        linhas.append("🛣 Via principal: " + " → ".join(principal["vias"][:4]) + ".")
    for i, alt in enumerate(p["rotas"][1:], 2):
        linhas.append(f"Alternativa {i}: {alt['km']} km, ~{_fmt_min(alt['minutos'])}"
                      + (f" por {', '.join(alt['vias'][:3])}" if alt["vias"] else "") + ".")
    linhas += ["🌦 " + c for c in p["clima"]]
    linhas += p["eventos"]
    linhas.append("Nota: sem fonte paga não tenho congestionamento/incidentes "
                  "ao vivo; uso rota real (OSRM/OpenStreetMap), estimativa "
                  "típica de ponta e obras registadas no mapa.")
    return "\n".join(linhas)



# ------------------------------------------------- controlo do mapa (agente)
# A Myra tem acesso a TUDO o que a aba GPS faz: o estado do mapa vive no
# backend, os pedidos do chat/widget/voz viram comandos aqui, e a UI
# aplica os eventos (polling /gps/events) ao vivo — abrir a aba, mostrar
# lugar, traçar/mudar rota, alternativas, zoom/centrar, favoritos,
# recentes, POIs perto, clima/obras, limpar e responder sobre o estado.
# Favoritos/recentes persistem na pasta de dados do utilizador (fora do
# Git); a localização do aparelho só entra com consentimento (permissão
# do browser/Tauri) e nunca é escrita em respostas/logs.
_MAP_LOCK = threading.Lock()
_MAP_SEQ = 0
_MAP_EVENTS: list[dict] = []
_MAP_STATE: dict = {}
_MAP_LOADED = False


def _estado_padrao() -> dict:
    return {"aberto": False, "centro": {"lat": 39.5, "lon": -8.0, "zoom": 6},
            "origem": None, "destino": None, "plano": None, "rota_atual": 0,
            "modo": "carro", "favoritos": [], "recentes": [],
            "sugestoes": [], "pois": [], "minha_localizacao": None}


def _ficheiro_gps():
    try:
        from tasks import user_data
        return user_data.data_dir() / "gps.json"
    except Exception:
        return None


def _carregar_persistido():
    global _MAP_LOADED
    if _MAP_LOADED:
        return
    _MAP_LOADED = True
    _MAP_STATE.update(_estado_padrao())
    f = _ficheiro_gps()
    if f:
        try:
            dados = json.loads(f.read_text(encoding="utf-8"))
            for chave in ("favoritos", "recentes"):
                if isinstance(dados.get(chave), list):
                    _MAP_STATE[chave] = dados[chave][:12]
        except Exception:
            pass


def _persistir():
    f = _ficheiro_gps()
    if not f:
        return
    try:
        f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(
            {"favoritos": _MAP_STATE.get("favoritos", []),
             "recentes": _MAP_STATE.get("recentes", [])},
            ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(f)
    except Exception:
        pass


def _norm_lugar(item) -> dict | None:
    if isinstance(item, str):
        nome = item.strip()
        return {"nome": nome, "endereco": "", "lat": None, "lon": None} if nome else None
    if not isinstance(item, dict):
        return None
    nome = str(item.get("nome") or "").strip()
    if not nome:
        return None
    lat = lon = None
    try:
        if item.get("lat") is not None and item.get("lon") is not None:
            lat, lon = float(item["lat"]), float(item["lon"])
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                lat = lon = None
    except (TypeError, ValueError):
        lat = lon = None
    return {"nome": nome, "endereco": str(item.get("endereco") or ""),
            "lat": lat, "lon": lon}


def _emitir(acao: str, dados: dict | None = None) -> dict:
    """Regista evento para a UI aplicar ao vivo; devolve o estado."""
    global _MAP_SEQ
    with _MAP_LOCK:
        _carregar_persistido()
        _MAP_SEQ += 1
        evento = {"seq": _MAP_SEQ, "acao": acao, "dados": dados or {},
                  "estado": copy.deepcopy(_MAP_STATE)}
        _MAP_EVENTS.append(evento)
        del _MAP_EVENTS[:-50]
        return copy.deepcopy(_MAP_STATE)


def map_state() -> dict:
    with _MAP_LOCK:
        _carregar_persistido()
        return {**copy.deepcopy(_MAP_STATE), "seq": _MAP_SEQ}


def map_events(desde: int = 0) -> dict:
    with _MAP_LOCK:
        _carregar_persistido()
        return {"seq": _MAP_SEQ,
                "eventos": [copy.deepcopy(e) for e in _MAP_EVENTS
                            if e["seq"] > int(desde or 0)]}


def sync_map_state(payload: dict | None) -> dict:
    """UI sincroniza o que só ela sabe (centro, campos, localização com
    consentimento, favoritos locais antigos). Não emite evento: é a UI
    a contar ao backend, não um comando do agente."""
    payload = payload or {}
    with _MAP_LOCK:
        _carregar_persistido()
        centro = payload.get("centro") or {}
        try:
            if centro.get("lat") is not None and centro.get("lon") is not None:
                _MAP_STATE["centro"] = {
                    "lat": max(-85.0, min(85.0, float(centro["lat"]))),
                    "lon": float(centro["lon"]),
                    "zoom": max(3, min(18, int(centro.get("zoom") or 6)))}
        except (TypeError, ValueError):
            pass
        for chave in ("origem", "destino"):
            if chave in payload:
                _MAP_STATE[chave] = _norm_lugar(payload.get(chave))
        if payload.get("modo") in PROFILES:
            _MAP_STATE["modo"] = payload["modo"]
        if isinstance(payload.get("rota_atual"), int):
            _MAP_STATE["rota_atual"] = max(0, payload["rota_atual"])
        if "minha_localizacao" in payload:
            loc = _norm_lugar({**(payload.get("minha_localizacao") or {}),
                               "nome": "Minha localização"}) \
                if payload.get("minha_localizacao") else None
            _MAP_STATE["minha_localizacao"] = (
                {"lat": loc["lat"], "lon": loc["lon"]}
                if loc and loc["lat"] is not None else None)
        mudou = False
        for chave in ("favoritos", "recentes"):
            if isinstance(payload.get(chave), list):
                novos = [x for x in (_norm_lugar(i) for i in payload[chave]) if x]
                # União sem duplicar: favoritos locais antigos migram.
                vistos = {_norm(f["nome"]) for f in _MAP_STATE[chave]}
                for item in novos:
                    if _norm(item["nome"]) not in vistos:
                        _MAP_STATE[chave].append(item)
                        vistos.add(_norm(item["nome"]))
                        mudou = True
                _MAP_STATE[chave] = _MAP_STATE[chave][-12:]
        if mudou:
            _persistir()
        return {**copy.deepcopy(_MAP_STATE), "seq": _MAP_SEQ}


def _reset_map_state_for_tests():
    global _MAP_SEQ, _MAP_LOADED
    with _MAP_LOCK:
        _MAP_SEQ = 0
        _MAP_EVENTS.clear()
        _MAP_STATE.clear()
        _MAP_STATE.update(_estado_padrao())
        _MAP_LOADED = True


_CATEGORIAS_POI = {
    "restaurante": '["amenity"="restaurant"]', "restaurantes": '["amenity"="restaurant"]',
    "cafe": '["amenity"="cafe"]', "cafes": '["amenity"="cafe"]',
    "farmacia": '["amenity"="pharmacy"]', "farmacias": '["amenity"="pharmacy"]',
    "posto": '["amenity"="fuel"]', "gasolina": '["amenity"="fuel"]',
    "combustivel": '["amenity"="fuel"]',
    "estacionamento": '["amenity"="parking"]',
    "hotel": '["tourism"="hotel"]', "hoteis": '["tourism"="hotel"]',
    "mercado": '["shop"="supermarket"]', "supermercado": '["shop"="supermarket"]',
    "banco": '["amenity"="bank"]', "hospital": '["amenity"="hospital"]',
    "escola": '["amenity"="school"]', "bar": '["amenity"="bar"]',
    "padaria": '["shop"="bakery"]', "oficina": '["shop"="car_repair"]',
}


def nearby_places(centro: dict, categoria: str = "", raio_m: int = 3000,
                  fontes: dict | None = None, limite: int = 8) -> list[dict]:
    """POIs reais do OpenStreetMap (Overpass) perto de um ponto."""
    fontes = fontes or {}
    filtro = _CATEGORIAS_POI.get(_norm(categoria).strip())
    if filtro:
        query = (f"[out:json][timeout:10];(node{filtro}"
                 f"(around:{int(raio_m)},{centro['lat']},{centro['lon']});"
                 f"way{filtro}(around:{int(raio_m)},{centro['lat']},"
                 f"{centro['lon']}););out tags center {limite * 2};")
    else:
        nome = re.escape(str(categoria or "").strip())
        query = (f'[out:json][timeout:10];(node["name"~"{nome}",i]'
                 f"(around:{int(raio_m)},{centro['lat']},{centro['lon']}););"
                 f"out tags center {limite * 2};")
    try:
        if fontes.get("pois"):
            dados = fontes["pois"](query)
        else:
            req = urllib.request.Request(
                "https://overpass-api.de/api/interpreter",
                data=urllib.parse.urlencode({"data": query}).encode(),
                headers=connectors_free.UA)
            with urllib.request.urlopen(req, timeout=12) as response:
                dados = json.loads(response.read().decode("utf-8"))
    except ValueError:
        raise
    except Exception:
        raise ValueError("serviço de lugares (OpenStreetMap) indisponível "
                         "agora — tente outra vez daqui a pouco") from None
    pois = []
    for el in (dados or {}).get("elements") or []:
        tags = el.get("tags") or {}
        nome = (tags.get("name") or "").strip()
        c = el.get("center") or el
        if not nome or c.get("lat") is None or c.get("lon") is None:
            continue
        poi = {"nome": nome, "lat": float(c["lat"]), "lon": float(c["lon"]),
               "endereco": ", ".join(x for x in (
                   tags.get("addr:street"), tags.get("addr:housenumber"),
                   tags.get("addr:city")) if x),
               "tipo": tags.get("amenity") or tags.get("shop")
               or tags.get("tourism") or ""}
        poi["distancia_km"] = _haversine_km(centro, poi)
        pois.append(poi)
    pois.sort(key=lambda p: p["distancia_km"])
    return pois[:limite]


def _resolver_para_mapa(lugar, fontes):
    if isinstance(lugar, dict) and lugar.get("lat") is not None:
        norm = _norm_lugar(lugar)
        if norm and norm["lat"] is not None:
            return norm
    resolver = (fontes or {}).get("resolve") or \
        (lambda x: resolve_place(x, _settings()))
    achado = resolver(str(lugar or "").strip())
    return {"nome": achado["nome"], "endereco": "", "lat": float(achado["lat"]),
            "lon": float(achado["lon"])}


def _centro_atual() -> dict:
    estado = map_state()
    if estado.get("destino") and estado["destino"].get("lat") is not None:
        return estado["destino"]
    if estado.get("minha_localizacao"):
        return estado["minha_localizacao"]
    return estado["centro"]


def executar_comando_mapa(acao: str, fontes: dict | None = None,
                          **kw) -> tuple[dict, str]:
    """Um comando do agente sobre o mapa. Devolve (estado, resposta).

    É a ferramenta completa da Myra sobre a aba GPS: tudo o que a UI faz,
    ela faz por pedido (chat/widget/voz/planner via /gps/command)."""
    fontes = fontes or {}
    acao = _norm(acao).replace(" ", "_")
    with _MAP_LOCK:
        _carregar_persistido()
    estado = map_state()

    def aplicar(mutacao, nome_evento, dados=None):
        with _MAP_LOCK:
            _carregar_persistido()
            mutacao(_MAP_STATE)
            if nome_evento in ("favoritos", "recentes"):
                _persistir()
        return _emitir(nome_evento, dados)

    if acao in ("abrir", "open"):
        novo = aplicar(lambda s: s.update(aberto=True), "abrir")
        return novo, "Abri a aba GPS. Pode pedir-me para mostrar um lugar, traçar uma rota ou o que há perto."
    if acao in ("mostrar", "mostrar_lugar", "centrar_em", "procurar_no_mapa"):
        lugar = _resolver_para_mapa(kw.get("lugar") or kw.get("destino"), fontes)
        def mut(s):
            s.update(aberto=True, destino=lugar,
                     centro={"lat": lugar["lat"], "lon": lugar["lon"],
                             "zoom": max(s["centro"].get("zoom", 6), 14)})
        novo = aplicar(mut, "mostrar", {"lugar": lugar})
        return novo, f"Mostrei {lugar['nome'].split(',')[0]} no mapa."
    if acao in ("pesquisar", "sugestoes", "autocomplete"):
        consulta = str(kw.get("consulta") or kw.get("lugar") or "")
        perto = estado.get("minha_localizacao") or estado["centro"]
        sugestoes = suggest_places(consulta, perto=perto, fontes=fontes)
        novo = aplicar(lambda s: s.update(aberto=True, sugestoes=sugestoes),
                       "sugestoes", {"consulta": consulta})
        if not sugestoes:
            return novo, f"Não encontrei sugestões para “{consulta}” — verifique a ortografia ou acrescente a cidade."
        lista = "; ".join(s["nome"] + (f" ({s['endereco']})" if s.get("endereco") else "")
                          for s in sugestoes[:5])
        return novo, f"Sugestões para “{consulta}”: {lista}. Diga qual quer ver ou para onde traçar a rota."
    if acao in ("rota", "tracar_rota", "mudar_destino", "mudar_origem", "alternativas"):
        if acao == "alternativas" and not kw.get("destino"):
            plano = estado.get("plano")
            if not plano or len(plano.get("rotas") or []) < 2:
                return estado, "Ainda não há alternativas: peça-me primeiro uma rota (ex.: “traça rota até ao aeroporto”)."
            indice = kw.get("indice")
            if indice is None:
                linhas = [f"Rota principal: {plano['rotas'][0]['km']} km, ~{_fmt_min(plano['rotas'][0]['minutos'])}"]
                linhas += [f"Alternativa {i}: {r['km']} km, ~{_fmt_min(r['minutos'])}"
                           for i, r in enumerate(plano["rotas"][1:], 2)]
                return estado, "Alternativas no mapa — " + "; ".join(linhas) + ". Diga “usa a alternativa 2” para trocar."
            indice = max(0, min(len(plano["rotas"]) - 1, int(indice)))
            novo = aplicar(lambda s: s.update(aberto=True, rota_atual=indice),
                           "alternativa", {"indice": indice})
            r = plano["rotas"][indice]
            return novo, f"Troquei para {'a rota principal' if indice == 0 else f'a alternativa {indice + 1}'}: {r['km']} km, cerca de {_fmt_min(r['minutos'])}."
        origem = kw.get("origem")
        destino = kw.get("destino") or kw.get("lugar")
        if acao == "mudar_destino" and estado.get("origem"):
            origem = origem or estado["origem"]["nome"]
        if acao == "mudar_origem" and estado.get("destino"):
            destino = destino or estado["destino"]["nome"]
        modo = kw.get("modo") or estado.get("modo") or "carro"
        origem_coords = estado.get("origem") if acao == "mudar_destino" else None
        destino_coords = estado.get("destino") if acao == "mudar_origem" else None
        if estado.get("minha_localizacao") and not origem:
            origem_coords = {**estado["minha_localizacao"],
                             "nome": "Minha localização"}
            origem = "Minha localização"
        plano = plan(origem or "", destino or "", modo,
                     settings=_settings(), fontes=fontes,
                     origem_coords=origem_coords, destino_coords=destino_coords)
        def mut(s):
            s.update(aberto=True, plano=plano, rota_atual=0, modo=modo,
                     origem=_norm_lugar(plano["origem"]),
                     destino=_norm_lugar(plano["destino"]))
            recente = _norm_lugar(plano["destino"])
            s["recentes"] = [recente] + [r for r in s["recentes"]
                                         if _norm(r["nome"]) != _norm(recente["nome"])][:5]
        novo = aplicar(mut, "plano", {})
        with _MAP_LOCK:
            _persistir()
        return novo, plano["texto"] + "\nMostrei a rota na aba GPS."
    if acao in ("zoom_in", "aproximar", "zoom_out", "afastar", "zoom"):
        delta = 1 if acao in ("zoom_in", "aproximar") else -1 if acao in ("zoom_out", "afastar") else 0
        zoom = int(kw["zoom"]) if kw.get("zoom") is not None else \
            estado["centro"].get("zoom", 6) + delta
        zoom = max(3, min(18, zoom))
        novo = aplicar(lambda s: s.update(
            aberto=True, centro={**s["centro"], "zoom": zoom}), "centro")
        return novo, f"Mapa {'aproximado' if delta > 0 else 'afastado' if delta < 0 else 'ajustado'} (zoom {zoom})."
    if acao in ("centrar", "recentrar", "minha_localizacao", "onde_estou"):
        loc = estado.get("minha_localizacao")
        if loc:
            novo = aplicar(lambda s: s.update(
                aberto=True, centro={"lat": loc["lat"], "lon": loc["lon"],
                                     "zoom": max(s["centro"].get("zoom", 6), 13)}),
                "centro")
            return novo, "Centrei o mapa na sua localização."
        novo = aplicar(lambda s: s.update(aberto=True), "pedir_localizacao")
        return novo, ("Abri a aba GPS e pedi a localização ao aparelho — "
                      "aceite a permissão no ecrã e centro o mapa em si. "
                      "Sem permissão não sei onde está e não invento.")
    if acao in ("favorito_guardar", "guardar_favorito", "favoritar"):
        alvo = kw.get("lugar") or estado.get("destino")
        if not alvo:
            return estado, "Ainda não há destino no mapa para guardar — mostre ou trace rota para um lugar primeiro."
        lugar = _resolver_para_mapa(alvo, fontes) if isinstance(alvo, str) else _norm_lugar(alvo)
        def mut(s):
            if _norm(lugar["nome"]) not in {_norm(f["nome"]) for f in s["favoritos"]}:
                s["favoritos"] = (s["favoritos"] + [lugar])[-12:]
        novo = aplicar(mut, "favoritos")
        return novo, f"Guardei {lugar['nome'].split(',')[0]} nos favoritos do GPS."
    if acao in ("favorito_remover", "remover_favorito"):
        nome = _norm(str(kw.get("lugar") or ""))
        antes = len(estado["favoritos"])
        novo = aplicar(lambda s: s.update(favoritos=[
            f for f in s["favoritos"] if nome not in _norm(f["nome"])]), "favoritos")
        return novo, ("Removi dos favoritos." if len(novo["favoritos"]) < antes
                      else "Não encontrei esse favorito.")
    if acao in ("favoritos", "recentes"):
        itens = estado[acao]
        if not itens:
            return estado, f"Ainda não há {acao} no GPS."
        return estado, f"{acao.capitalize()} do GPS: " + "; ".join(
            i["nome"] for i in itens) + "."
    if acao in ("perto", "pois", "o_que_ha_perto"):
        categoria = str(kw.get("categoria") or kw.get("consulta") or "")
        centro = _centro_atual()
        pois = nearby_places(centro, categoria, fontes=fontes)
        novo = aplicar(lambda s: s.update(aberto=True, pois=pois), "pois")
        if not pois:
            return novo, f"Não encontrei {categoria or 'lugares'} perto daqui no OpenStreetMap."
        lista = "; ".join(f"{p['nome']} ({p['distancia_km']} km)" for p in pois[:5])
        return novo, f"Perto daqui: {lista}. Marquei-os no mapa; diga um nome para traçar a rota."
    if acao in ("clima_obras", "clima", "obras", "tempo_no_caminho"):
        plano = estado.get("plano")
        if plano:
            linhas = ["🌦 " + c for c in plano.get("clima") or []]
            linhas += plano.get("eventos") or []
            return estado, "\n".join(linhas) or "Sem dados de clima/obras para esta rota."
        centro = _centro_atual()
        linhas = weather_along([("Aqui", centro)], fontes)
        return estado, "🌦 " + linhas[0] + " (sem trânsito ao vivo — obras só com rota traçada)."
    if acao in ("passos", "passo_a_passo", "instrucoes"):
        plano = estado.get("plano")
        if not plano:
            return estado, "Ainda não há rota no mapa — peça-me para traçar uma primeiro."
        rota = plano["rotas"][estado.get("rota_atual", 0)]
        linhas = [f"{i}. {p['instrucao']}" + (f" ({p['metros']} m)" if p.get("metros") else "")
                  for i, p in enumerate(rota.get("passos") or [], 1)]
        return estado, "Passo a passo da rota no mapa:\n" + "\n".join(linhas)
    if acao in ("modo", "mudar_modo"):
        modo = _norm(str(kw.get("modo") or ""))
        modo = {"carro": "carro", "bicicleta": "bicicleta", "bike": "bicicleta",
                "pe": "pe", "a pe": "pe"}.get(modo)
        if not modo:
            return estado, "Modos do GPS: carro, bicicleta ou a pé."
        if estado.get("destino"):
            return executar_comando_mapa(
                "rota", fontes=fontes, modo=modo,
                origem=(estado.get("origem") or {}).get("nome", ""),
                destino=estado["destino"]["nome"])
        novo = aplicar(lambda s: s.update(modo=modo), "modo")
        return novo, f"Modo do GPS: {modo}."
    if acao in ("trocar", "inverter"):
        if not estado.get("origem") or not estado.get("destino"):
            return estado, "Preciso de origem e destino no mapa para trocar."
        return executar_comando_mapa(
            "rota", fontes=fontes, modo=estado.get("modo", "carro"),
            origem=estado["destino"]["nome"], destino=estado["origem"]["nome"])
    if acao in ("limpar", "limpar_rota", "fechar_rota"):
        def mut(s):
            s.update(plano=None, rota_atual=0, destino=None, pois=[],
                     sugestoes=[])
        novo = aplicar(mut, "limpar")
        return novo, "Limpei a rota e os marcadores do mapa."
    if acao in ("estado", "o_que_esta_no_mapa", "resumo"):
        partes = []
        if estado.get("destino"):
            partes.append(f"destino {estado['destino']['nome']}")
        if estado.get("origem"):
            partes.append(f"origem {estado['origem']['nome']}")
        plano = estado.get("plano")
        if plano:
            r = plano["rotas"][estado.get("rota_atual", 0)]
            partes.append(f"rota {r['km']} km, cerca de {_fmt_min(r['minutos'])}, "
                          f"{len(plano['rotas'])} alternativa(s) no total")
        partes.append(f"modo {estado.get('modo', 'carro')}, zoom "
                      f"{estado['centro'].get('zoom', 6)}")
        partes.append(f"{len(estado['favoritos'])} favorito(s), "
                      f"{len(estado['recentes'])} recente(s)")
        return estado, "No mapa agora: " + "; ".join(partes) + "."
    raise ValueError(f"ação de mapa desconhecida: {acao}")


# ------------------------------------------------------------------ prompt
def _settings():
    try:
        from tasks import daily_briefing
        return daily_briefing.load_settings()
    except Exception:
        return {}



def _registar_plano_no_mapa(plano: dict) -> None:
    """Rota pedida no chat/voz aparece ao vivo na aba GPS."""
    def mut(s):
        s.update(aberto=True, plano=plano, rota_atual=0, modo=plano["modo"],
                 origem=_norm_lugar(plano["origem"]),
                 destino=_norm_lugar(plano["destino"]))
        recente = _norm_lugar(plano["destino"])
        s["recentes"] = [recente] + [r for r in s["recentes"]
                                     if _norm(r["nome"]) != _norm(recente["nome"])][:5]
    with _MAP_LOCK:
        _carregar_persistido()
        mut(_MAP_STATE)
        _persistir()
    _emitir("plano", {})


def _comando_prompt(acao, fontes, **kw):
    try:
        estado, texto = executar_comando_mapa(acao, fontes=fontes, **kw)
        return estado, texto
    except ValueError as exc:
        return None, f"GPS: {exc}."
    except Exception:
        return None, ("GPS: serviço de mapa indisponível agora — "
                      "tente outra vez daqui a pouco.")


def handle_gps_prompt(texto: str, agora: datetime.datetime | None = None,
                      fontes: dict | None = None):
    """Prompt (plataforma/widget/voz) -> plano de rota ou None.

    Cobre: 'quanto tempo até X saindo agora', 'como chego a X',
    'distância de A a B', 'a que horas saio para chegar a X às 15h',
    'planeja a viagem de A para B de bicicleta/a pé'."""
    t = str(texto or "").strip()
    low = _norm(t)
    agora = agora or datetime.datetime.now()
    if not t:
        return None
    modo = ("bicicleta" if re.search(r"\b(bicicleta|bike|de bike)\b", low)
            else "pe" if re.search(r"\b(a pe|andando|caminhando|walking)\b", low)
            else "carro")

    # ---- controlo do mapa por pedido (chat/widget/voz): a Myra interage
    # na aba GPS ao vivo, não só responde texto.
    if re.fullmatch(r"(?:abre|abrir|mostra|open)(?: a)?(?: aba)? (?:gps|mapa)"
                    r"\s*[.!?]*", low):
        return _comando_prompt("abrir", fontes)
    if re.search(r"\b(limpa|limpar|apaga|remove|fecha)\b.*\b(rota|mapa|marcadores)\b", low):
        return _comando_prompt("limpar", fontes)
    if re.search(r"\b(aproxima|zoom in|aumenta o zoom)\b.*\bmapa\b", low) or "zoom in" in low:
        return _comando_prompt("zoom_in", fontes)
    if re.search(r"\b(afasta|zoom out|diminui o zoom)\b.*\bmapa\b", low) or "zoom out" in low:
        return _comando_prompt("zoom_out", fontes)
    if re.search(r"\b(recentra|centra)\b.*\b(mim|meu|localizacao|onde estou)\b", low) or \
            re.search(r"\bonde estou\b.*\bmapa\b", low):
        return _comando_prompt("recentrar", fontes)
    m = re.search(r"\b(?:mostra|mostrar|centra|centrar)\b\s+(?:o |a |os |as )?(.+?)\s+no mapa\b", t, re.I)
    if m:
        return _comando_prompt("mostrar", fontes, lugar=m.group(1).strip(" .!?"))
    m = re.search(r"\b(?:pesquisa|procura|busca|sugestoes|sugestões)(?: de enderecos| de endereços)?\s+(?:para |de )?(.+)", t, re.I)
    if m and re.search(r"\b(mapa|gps|endereco|endereço|lugar)\b", low):
        return _comando_prompt("pesquisar", fontes, consulta=m.group(1).strip(" .!?"))
    m = re.search(r"\b(?:muda|troca|altera)(?: o)? destino para\s+(.+)", t, re.I)
    if m:
        return _comando_prompt("mudar_destino", fontes,
                               destino=m.group(1).strip(" .!?"), modo=modo)
    m = re.search(r"\b(?:muda|troca|altera)(?: a)? origem para\s+(.+)", t, re.I)
    if m:
        return _comando_prompt("mudar_origem", fontes,
                               origem=m.group(1).strip(" .!?"), modo=modo)
    m = re.search(r"\btra[çc]a(?:r)?(?: a)? rota\b.*\bde\s+(.+?)\s+(?:para|ate|até|ao|a)\s+(.+)", t, re.I)
    if m:
        destino = re.sub(r"\s+(de carro|de bicicleta|a pe|a pé)\b.*$", "",
                         m.group(2), flags=re.I).strip(" .!?")
        return _comando_prompt("rota", fontes, origem=m.group(1).strip(" .!?"),
                               destino=destino, modo=modo)
    m = re.search(r"\btra[çc]a(?:r)?(?: a)? rota\b.*\b(?:ate|até|para|ao|a)\s+(.+)", t, re.I)
    if m:
        destino = re.sub(r"\s+(de carro|de bicicleta|a pe|a pé)\b.*$", "",
                         m.group(1), flags=re.I).strip(" .!?")
        return _comando_prompt("rota", fontes, destino=destino, modo=modo)
    if re.search(r"\b(alternativas|outra rota|rotas alternativas)\b", low):
        return _comando_prompt("alternativas", fontes)
    m = re.search(r"\busa(?:r)? a alternativa\s*(\d)", low)
    if m:
        return _comando_prompt("alternativas", fontes,
                               indice=int(m.group(1)) - 1)
    if re.search(r"\b(guarda|salva|adiciona)\b.*\bfavoritos?\b", low):
        m = re.search(r"\b(?:guarda|salva|adiciona)\s+(.+?)\s+(?:nos|aos|em) favoritos?\b", t, re.I)
        return _comando_prompt("favorito_guardar", fontes,
                               lugar=m.group(1).strip(" .!?") if m else None)
    m = re.search(r"\b(?:remove|apaga|tira)\s+(.+?)\s+(?:dos|de) favoritos?\b", t, re.I)
    if m:
        return _comando_prompt("favorito_remover", fontes,
                               lugar=m.group(1).strip(" .!?"))
    if re.search(r"\b(meus|os) favoritos\b.*\b(gps|mapa)?\b", low) and "gps" in low or \
            re.fullmatch(r".*\bfavoritos do (gps|mapa)\b.*", low):
        return _comando_prompt("favoritos", fontes)
    m = re.search(r"\bo que (?:ha|há|tem) perto\b(?: de mim| daqui| de (.+?))?\s*[?!.]*$", t, re.I)
    if m:
        return _comando_prompt("perto", fontes, categoria="")
    m = re.search(r"\b(?:restaurantes|cafes|cafés|farmacias|farmácias|postos|hoteis|hotéis|mercados|bancos|hospitais|padarias|estacionamentos)\b.*\bperto\b", low)
    if m:
        return _comando_prompt("perto", fontes, categoria=m.group(0).split()[0])
    if re.search(r"\b(clima|tempo|obras)\b.*\b(caminho|rota|trajeto)\b", low):
        return _comando_prompt("clima_obras", fontes)
    if re.search(r"\b(passo a passo|instrucoes|instruções)\b.*\b(rota|mapa|gps)?\b", low) and \
            re.search(r"\b(rota|mapa|gps)\b", low):
        return _comando_prompt("passos", fontes)
    if re.search(r"\bo que (?:esta|está) (?:a ser mostrado )?no mapa\b", low) or \
            re.search(r"\bestado do (gps|mapa)\b", low):
        return _comando_prompt("estado", fontes)
    if re.search(r"\btroca(?:r)? origem e destino\b", low):
        return _comando_prompt("trocar", fontes)
    # chegar a tempo: "a que horas (preciso) sair para chegar a X às 15h"
    m = re.search(r"a que horas.*\b(?:sair|saio|devo sair|preciso sair)\b.*\bchegar\b\s+(?:a|ao|em|no|na)\s+(.+?)"
                  r"\s+(?:as|às)\s+(\d{1,2})(?:[:h](\d{2}))?", t, re.I)
    if m:
        chegar = agora.replace(hour=int(m.group(2)), minute=int(m.group(3) or 0),
                               second=0, microsecond=0)
        if chegar <= agora:
            chegar += datetime.timedelta(days=1)
        try:
            p = plan("", m.group(1).strip(" .!?"), modo, chegar=chegar,
                     settings=_settings(), fontes=fontes)
        except ValueError as exc:
            return None, f"GPS: {exc}."
        except Exception:
            return None, ("GPS: serviço de rotas indisponível agora — "
                          "tente outra vez daqui a pouco.")
        _registar_plano_no_mapa(p)
        return p, (f"Para chegar às {p['chegar_as']}, saia às {p['sair_as']} "
                   f"(já com {p['margem_min']} min de margem).\n" + p["texto"])
    # distância / rota entre dois lugares
    m = re.search(r"\b(?:distancia|distância|rota|caminho|tempo|quanto tempo|"
                  r"como (?:chego|vou|ir)|planeja(?:r)?(?: a)? viagem|"
                  r"how (?:far|long|do i get))\b.*?\b(?:de|from)\s+(.+?)\s+"
                  r"(?:para|a|ao|ate|até|to)\s+(.+)", t, re.I)
    if m:
        destino = re.sub(r"\s+(saindo agora|agora|de carro|de bicicleta|a pe|a pé)\b.*$",
                         "", m.group(2), flags=re.I).strip(" .!?")
        try:
            p = plan(m.group(1).strip(" .!?"), destino, modo,
                     settings=_settings(), fontes=fontes)
        except ValueError as exc:
            return None, f"GPS: {exc}."
        except Exception:
            return None, ("GPS: serviço de rotas indisponível agora — "
                          "tente outra vez daqui a pouco.")
        _registar_plano_no_mapa(p)
        return p, p["texto"] + "\nMostrei a rota na aba GPS."
    # saindo agora / até um lugar (origem = localização/cidade definida)
    m = re.search(r"\b(?:quanto tempo|tempo|como (?:chego|vou)|rota|caminho|"
                  r"transito|trânsito|gps|navega(?:r)?|leva-me|me leva)\b.*?"
                  r"\b(?:ate|até|para|a|ao|em|no|na|to)\s+(.+)", t, re.I)
    if m and re.search(r"\b(tempo|chego|vou|rota|caminho|transito|gps|navega|leva)\b", low):
        destino = re.sub(r"\s+(saindo agora|agora|de carro|de bicicleta|a pe|a pé)\b.*$",
                         "", m.group(1), flags=re.I).strip(" .!?")
        if destino and _norm(destino) not in ("agenda", "casa") and not re.search(
                r"\b(baixar|download|pagina|site|link|arquivo|modelo|video|musica)\b",
                _norm(destino)):
            try:
                p = plan("", destino, modo, settings=_settings(), fontes=fontes)
            except ValueError as exc:
                return None, f"GPS: {exc}."
            except Exception:
                return None, ("GPS: serviço de rotas indisponível agora — "
                              "tente outra vez daqui a pouco.")
            _registar_plano_no_mapa(p)
            return p, p["texto"] + "\nMostrei a rota na aba GPS."
    return None
