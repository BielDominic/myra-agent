# -*- coding: utf-8 -*-
"""Resumo diário configurável da Myra (próximo bloco pós-0.26.42).

Seções ligáveis: e-mails conectados, trânsito da região, clima,
calendário, tarefas e notícias. Horário de aparição e superfícies
(widget/plataforma/voz) configuráveis. Privacidade: e-mails,
calendário e localização (trânsito/clima) só entram com consentimento
explícito guardado localmente; sem consentimento a seção diz isso,
nunca inventa dados. Fontes reais e gratuitas: Gmail IMAP já ligado,
Open-Meteo (clima), OSRM/OpenStreetMap (tempo de rota — sem fingir
congestionamento ao vivo), calendário local .ics (Google Calendar
ainda sem OAuth nesta instalação, dito honestamente), tarefas/rotinas
locais e notícias RSS/Hacker News.
"""
from __future__ import annotations

import datetime
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

from tasks import connectors_free, new_features, user_data

SECTIONS = ("emails", "transito", "clima", "calendario", "tarefas", "noticias")
SURFACES = ("widget", "plataforma", "voz")
# Seções que exigem consentimento explícito antes de ler dados.
CONSENT_SECTIONS = ("emails", "calendario", "transito", "clima")

DEFAULTS = {
    "ativo": True,
    "horario": "08:00",
    "superficies": {"widget": True, "plataforma": True, "voz": False},
    "secoes": {"emails": True, "transito": True, "clima": True,
               "calendario": True, "tarefas": True, "noticias": True},
    "consentimento": {"emails": False, "calendario": False,
                      "transito": False, "clima": False},
    "cidade": "",
    "cidade_modo": "manual",  # manual | localizacao (ambos disponíveis)
    "latitude": None, "longitude": None, "cidade_detectada": "",
    "origem": "",
    "destino": "",
    "calendario_ics": "",
    "noticias_tema": "",
    "noticias_rss": "",
    "ultimo_disparo": "",
}


def _path() -> Path:
    return user_data.data_dir() / "daily_briefing.json"


def load_settings() -> dict:
    try:
        saved = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = {}
    out = json.loads(json.dumps(DEFAULTS))
    for key, value in (saved or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key].update({k: v for k, v in value.items() if k in out[key]})
        elif key in out:
            out[key] = value
    return out


def save_settings(patch: dict) -> dict:
    current = load_settings()
    patch = patch or {}
    if "horario" in patch:
        horario = str(patch["horario"]).strip()
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", horario):
            raise ValueError("horário inválido, use HH:MM")
        current["horario"] = horario
    if "ativo" in patch:
        current["ativo"] = bool(patch["ativo"])
    for group, allowed in (("superficies", SURFACES), ("secoes", SECTIONS),
                           ("consentimento", CONSENT_SECTIONS)):
        grupo = patch.get(group) or {}
        if not isinstance(grupo, dict):
            raise ValueError(group + " deve ser um objeto")
        for key, value in grupo.items():
            if key in allowed:
                current[group][key] = bool(value)
    for key in ("cidade", "origem", "destino", "calendario_ics",
                "noticias_tema", "noticias_rss", "cidade_detectada"):
        if key in patch:
            current[key] = str(patch[key] or "").strip()[:300]
    if patch.get("cidade_modo") in ("manual", "localizacao"):
        current["cidade_modo"] = patch["cidade_modo"]
    for key, lo, hi in (("latitude", -90, 90), ("longitude", -180, 180)):
        if key in patch:
            v = patch[key]
            if v is None or v == "":
                current[key] = None
            else:
                v = float(v)
                if not lo <= v <= hi: raise ValueError(key + " fora do intervalo")
                current[key] = round(v, 5)
    if current.get("noticias_rss"):
        connectors_free._url_publica_https(current["noticias_rss"])
    if current.get("calendario_ics") and not current["calendario_ics"].lower().endswith(".ics"):
        raise ValueError("calendário deve ser um ficheiro .ics")
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(current, ensure_ascii=False, indent=2),
                   encoding="utf-8")
    try: tmp.chmod(0o600)
    except OSError: pass
    tmp.replace(path)
    return current


def due(now: datetime.datetime | None = None, settings: dict | None = None) -> bool:
    """True quando chegou o horário de hoje e ainda não disparou."""
    s = settings or load_settings()
    if not s["ativo"] or not any(s["superficies"].values()):
        return False
    now = now or datetime.datetime.now()
    if s.get("ultimo_disparo") == now.date().isoformat():
        return False
    hora, minuto = (int(p) for p in s["horario"].split(":"))
    return (now.hour, now.minute) >= (hora, minuto)


def mark_fired(day: datetime.date | None = None) -> None:
    s = load_settings()
    s["ultimo_disparo"] = (day or datetime.date.today()).isoformat()
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")


# ------------------------------------------------------------------ seções
def _emails() -> str:
    from tasks import routes_email
    if not routes_email._gmail_user() or not routes_email._gmail_app_password():
        return "E-mails: nenhuma conta conectada. Conecte o Gmail nas Integrações."
    result = routes_email.email_list(routes_email.EmailList(quantidade=5))
    if result.get("status") != "ok":
        return "E-mails: não consegui ler agora (" + str(result.get("result"))[:120] + ")."
    linhas = [l for l in str(result.get("result") or "").splitlines() if l.strip()]
    if not linhas:
        return "E-mails: caixa de entrada vazia."
    return "E-mails recentes:\n" + "\n".join("- " + l for l in linhas[:5])


def _clima(cidade: str, s: dict | None = None) -> str:
    s = s or {}
    if s.get("cidade_modo") == "localizacao":
        if s.get("latitude") is None or s.get("longitude") is None:
            return ("Clima: localização ainda não detectada — use "
                    "“Usar minha localização” ou selecione a cidade manualmente.")
        dados = connectors_free.clima_coords(round(s["latitude"], 2), round(s["longitude"], 2),
                                             s.get("cidade_detectada") or "sua localização")
    elif not cidade:
        return ("Clima: selecione a cidade manualmente ou use a sua "
                "localização nas configurações do resumo.")
    else:
        dados = connectors_free.clima(cidade)
    if dados.get("erro"):
        return f"Clima: {dados['erro']} para “{cidade}”."
    agora = dados.get("agora") or {}
    dias = dados.get("dias") or {}
    maxima = (dias.get("temperature_2m_max") or [None])[0]
    minima = (dias.get("temperature_2m_min") or [None])[0]
    chuva = (dias.get("precipitation_probability_max") or [None])[0]
    return (f"Clima em {dados.get('cidade')}: {agora.get('temperature_2m')}°C agora, "
            f"hoje entre {minima}°C e {maxima}°C, chuva até {chuva}%.")



def _transito(origem: str, destino: str, s: dict | None = None) -> str:
    s = s or {}
    if s.get("cidade_modo") == "localizacao" and s.get("latitude") is not None:
        origem = origem or f"{s['latitude']},{s['longitude']}"
    if not origem or not destino:
        return ("Trânsito: defina origem e destino nas configurações do resumo "
                "para eu estimar o tempo de rota na sua região.")
    from tasks import gps
    plano = gps.plan(origem, destino, "carro", settings=s)
    return "Trânsito/GPS (saindo no horário do resumo):\n" + plano["texto"]


def _calendario(caminho_ics: str, hoje: datetime.date | None = None) -> str:
    if not caminho_ics:
        return ("Calendário: nenhum calendário ligado. Aponte um ficheiro .ics "
                "local nas configurações (Google Calendar ainda sem OAuth "
                "nesta instalação).")
    path = Path(caminho_ics).expanduser()
    if path.suffix.lower() != ".ics" or not path.is_file():
        return "Calendário: ficheiro .ics não encontrado no caminho definido."
    if path.stat().st_size > 2_000_000:
        return "Calendário: ficheiro .ics grande demais (limite 2 MB)."
    hoje = hoje or datetime.date.today()
    texto = path.read_text(encoding="utf-8", errors="ignore")
    eventos = []
    for bloco in texto.split("BEGIN:VEVENT")[1:]:
        inicio = re.search(r"DTSTART[^:\n]*:(\d{8})", bloco)
        titulo = re.search(r"SUMMARY[^:\n]*:(.+)", bloco)
        if not inicio or not titulo:
            continue
        dia = datetime.datetime.strptime(inicio.group(1), "%Y%m%d").date()
        if dia == hoje:
            hora = re.search(r"DTSTART[^:\n]*:\d{8}T(\d{2})(\d{2})", bloco)
            quando = f"{hora.group(1)}:{hora.group(2)} " if hora else ""
            eventos.append(f"- {quando}{titulo.group(1).strip()}")
    if not eventos:
        return "Calendário: sem eventos hoje."
    return "Calendário de hoje:\n" + "\n".join(eventos[:8])


def _noticias(tema: str, rss: str) -> str:
    if rss:
        itens = connectors_free.rss_read(rss, limit=5)
        titulos = [i["titulo"] for i in itens if i.get("titulo")]
    else:
        titulos = [n["titulo"] for n in
                   connectors_free.noticias_tech(tema, limite=5) if n.get("titulo")]
    if not titulos:
        return "Notícias: nada encontrado agora."
    rotulo = f"Notícias ({tema})" if tema and not rss else "Notícias"
    return rotulo + ":\n" + "\n".join("- " + t for t in titulos[:5])


def build(settings: dict | None = None, pending_tasks: int = 0,
          fontes: dict | None = None) -> dict:
    """Monta o resumo só com seções ligadas e consentidas.

    ``fontes`` permite injetar leituras em testes; por omissão usa as
    fontes reais. Erro numa seção não derruba as outras.
    """
    s = settings or load_settings()
    fontes = fontes or {}
    construtores = {
        "emails": lambda: _emails(),
        "transito": lambda: _transito(s["origem"], s["destino"], s),
        "clima": lambda: _clima(s["cidade"], s),
        "calendario": lambda: _calendario(s["calendario_ics"]),
        "tarefas": lambda: new_features.daily_summary(pending_tasks),
        "noticias": lambda: _noticias(s["noticias_tema"], s["noticias_rss"]),
    }
    secoes = {}
    for nome in SECTIONS:
        if not s["secoes"].get(nome):
            continue
        if nome in CONSENT_SECTIONS and not s["consentimento"].get(nome):
            secoes[nome] = ("Secção desligada por privacidade: autorize nas "
                            "configurações do resumo diário para eu ler isto.")
            continue
        try:
            secoes[nome] = (fontes.get(nome) or construtores[nome])()
        except Exception as exc:  # honesto, sem derrubar o resumo
            secoes[nome] = f"Não consegui obter agora ({type(exc).__name__})."
    texto = "\n\n".join(secoes[n] for n in SECTIONS if n in secoes)
    return {"ativo": s["ativo"], "horario": s["horario"],
            "superficies": s["superficies"], "secoes": secoes,
            "texto": texto or "Resumo diário sem seções ligadas."}
