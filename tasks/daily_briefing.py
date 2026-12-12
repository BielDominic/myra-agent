# -*- coding: utf-8 -*-
"""Resumo diário configurável da Myra (próximo bloco pós-0.26.42).

Seções ligáveis: e-mails conectados, trânsito da região, clima,
calendário, tarefas e notícias. Horário de aparição e superfícies
(widget/plataforma/voz) configuráveis. Privacidade: e-mails,
calendário e localização (trânsito/clima) só entram com consentimento
explícito guardado localmente; sem consentimento a seção diz isso,
nunca inventa dados. Fontes reais e gratuitas: Gmail IMAP já ligado,
Open-Meteo (clima), OSRM/OpenStreetMap (tempo de rota — sem fingir
congestionamento ao vivo), calendário = Agenda interna da Myra
(eventos/lembretes/reuniões; Google Calendar do utilizador sincroniza
para essa mesma Agenda, .ics antigo importa para ela), tarefas/rotinas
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
    # Regra: uma vez salvo fica ate o utilizador desativar
    # explicitamente. Nunca reset por update/restart/erro: ficheiro
    # corrompido nao e apagado nem sobrescrito na leitura — fica uma
    # copia .corrompido para recuperacao e so um save explicito grava.
    try:
        saved = json.loads(_path().read_text(encoding="utf-8"))
    except FileNotFoundError:
        saved = {}
    except (OSError, ValueError):
        try:
            copia = _path().with_suffix(".json.corrompido")
            if not copia.exists():
                copia.write_bytes(_path().read_bytes())
        except OSError:
            pass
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
    # Campo opcional invalido NUNCA bloqueia permissoes/preferencias
    # (era o "ativo mas continua desativado": um RSS/.ics mau rejeitava
    # o save inteiro em silencio). Mantem o valor anterior e avisa.
    avisos = []
    if current.get("noticias_rss"):
        try:
            connectors_free._url_publica_https(current["noticias_rss"])
        except Exception:
            avisos.append("Feed RSS inválido — mantive o anterior.")
            current["noticias_rss"] = load_settings()["noticias_rss"]
    if current.get("calendario_ics") and not current["calendario_ics"].lower().endswith(".ics"):
        avisos.append("Calendário deve ser um ficheiro .ics — mantive o anterior.")
        current["calendario_ics"] = load_settings()["calendario_ics"]
    _write_settings(current)
    # Read-back da fonte unica: so confirma se o disco devolve o
    # mesmo (sobrevive restart/update; plataforma/widget/resumo leem
    # todos daqui).
    relido = load_settings()
    for chave in ("ativo", "horario", "superficies", "secoes",
                  "consentimento"):
        if relido.get(chave) != current.get(chave):
            raise OSError("não consegui confirmar as preferências guardadas")
    if avisos:
        relido = dict(relido, _avisos=avisos)
    return relido


def _write_settings(current: dict) -> None:
    import os
    import tempfile
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent),
                                    prefix=".daily_briefing-",
                                    suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(current, ensure_ascii=False, indent=2))
            fh.flush()
            os.fsync(fh.fileno())
        try: os.chmod(tmp_name, 0o600)
        except OSError: pass
        os.replace(tmp_name, path)
    except BaseException:
        try: os.unlink(tmp_name)
        except OSError: pass
        raise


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
    # So marca o disparo; nunca toca em permissoes/preferencias.
    s = load_settings()
    s["ultimo_disparo"] = (day or datetime.date.today()).isoformat()
    _write_settings(s)


import threading as _threading
_CLAIM_LOCK = _threading.Lock()


def claim_today(manual: bool = False,
                day: datetime.date | None = None) -> bool:
    """Resumo 1x/dia: automático só na primeira vez do dia.

    Backend é a fonte única (widget + plataforma + voz + reinício não
    repetem nem insistem). Manual (utilizador pediu) mostra sempre e
    marca o dia, para o automático não repetir depois."""
    dia = (day or datetime.date.today()).isoformat()
    with _CLAIM_LOCK:
        s = load_settings()
        if not manual and s.get("ultimo_disparo") == dia:
            return False
        if s.get("ultimo_disparo") != dia:
            s["ultimo_disparo"] = dia
            _write_settings(s)
        return True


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


def _calendario(caminho_ics: str = "", hoje: datetime.date | None = None) -> str:
    """Calendário do resumo = Agenda da própria interface (fonte única).

    Eventos, lembretes, agendamentos/reuniões e trabalhos pendentes de
    hoje vêm da Agenda interna. Google Calendar conectado sincroniza
    para essa Agenda antes da leitura (sem duplicar); um .ics antigo
    configurado importa para a Agenda e deixa de ser fonte paralela.
    """
    from tasks import agenda, google_calendar
    hoje = hoje or datetime.date.today()
    notas = []
    if caminho_ics:
        path = Path(caminho_ics).expanduser()
        if path.suffix.lower() == ".ics" and path.is_file() \
                and path.stat().st_size <= 2_000_000:
            try:
                agenda.import_ics_text(
                    path.read_text(encoding="utf-8", errors="ignore"))
            except Exception:
                notas.append("Não consegui importar o .ics antigo para a Agenda.")
        else:
            notas.append("Ficheiro .ics antigo não encontrado; uso só a Agenda da Myra.")
    gstatus = google_calendar.status()
    if gstatus["conectado"]:
        sync = google_calendar.sync()
        if sync.get("status") != "ok":
            notas.append("Google Calendar: " + str(sync.get("result") or
                                                   "sincronização falhou") +
                         " Mostro a Agenda como está.")
    itens = agenda.items_do_dia(hoje.isoformat())
    rotulos = {"evento": "evento", "lembrete": "lembrete",
               "agendamento": "reunião/agendamento", "trabalho": "trabalho"}
    if not itens:
        texto = "Agenda de hoje: nada marcado na Agenda da Myra."
    else:
        linhas = []
        for i in itens[:10]:
            quando = (i["hora"] + " ") if i.get("hora") else ""
            linha = f"- {quando}{i['titulo']} ({rotulos.get(i['tipo'], i['tipo'])})"
            if i.get("local"):
                linha += f" · {i['local']}"
            if i.get("link"):
                linha += f" · entrar: {i['link']}"
            if i.get("origem") == "google_calendar":
                linha += " · Google"
            linhas.append(linha)
        if len(itens) > 10:
            linhas.append(f"- …e mais {len(itens) - 10} item(ns) na Agenda.")
        texto = "Agenda de hoje (calendário da Myra):\n" + "\n".join(linhas)
    if gstatus["conectado"]:
        texto += ("\nGoogle Calendar conectado"
                  + (f" ({gstatus['conta']})" if gstatus.get("conta") else "")
                  + ", sincronizado com esta Agenda.")
    else:
        texto += ("\nGoogle Calendar desconectado — conecte nas "
                  "configurações do resumo ou na Agenda para os eventos "
                  "do Google entrarem aqui.")
    if notas:
        texto += "\n" + "\n".join(notas)
    return texto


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
