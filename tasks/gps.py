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

import datetime
import json
import math
import re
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


def route(origem: str, destino: str, modo: str = "carro",
          settings: dict | None = None, fontes: dict | None = None) -> dict:
    fontes = fontes or {}
    modo = modo if modo in PROFILES else "carro"
    if not str(destino or "").strip() or _norm(destino) in (
            "aqui", "minha localizacao", "onde estou", "localizacao atual",
            "my location"):
        # Destino vazio NÃO é "minha localização": isso gerava rota para
        # a própria posição em silêncio. Origem vazia sim, é a posição.
        raise ValueError("indique o destino da rota")
    resolver = fontes.get("resolve") or (lambda x: resolve_place(x, settings))
    a = resolver(origem)
    b = resolver(destino)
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
         settings: dict | None = None, fontes: dict | None = None) -> dict:
    """Planeamento completo: rota + trânsito típico + clima + eventos +
    hora de chegada (saindo agora) ou de saída (para chegar a tempo)."""
    agora = sair or datetime.datetime.now()
    r = route(origem, destino, modo, settings, fontes)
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


# ------------------------------------------------------------------ prompt
def _settings():
    try:
        from tasks import daily_briefing
        return daily_briefing.load_settings()
    except Exception:
        return {}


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
        return p, p["texto"]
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
            return p, p["texto"]
    return None
