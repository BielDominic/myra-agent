# -*- coding: utf-8 -*-
"""Agenda/planner local da Myra: calendário, lembretes, agendamentos e
trabalhos divididos entre "a Myra faz" e "você faz". Histórico completo:
consulta qualquer mês/ano, passado ou futuro. Dados só locais."""
from __future__ import annotations
import calendar as _cal
import datetime, json, re, uuid
from tasks import user_data

KINDS = ("evento", "lembrete", "agendamento", "trabalho")
OWNERS = ("myra", "usuario")
STATUSES = ("pendente", "feito", "cancelado")

def _path(): return user_data.data_dir() / "agenda.json"
def _load():
    try: data = json.loads(_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        try:  # preserva corrompido em vez de apagar histórico no próximo save
            p = _path()
            if p.is_file() and p.stat().st_size:
                p.replace(p.with_suffix(".corrompido.json"))
        except OSError: pass
        data = {}
    return data.get("itens", []) if isinstance(data, dict) else []
def _save(itens):
    p = _path(); p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"itens": itens}, ensure_ascii=False, indent=2), encoding="utf-8")
    try: tmp.chmod(0o600)
    except OSError: pass
    tmp.replace(p)

def _valid_date(v):
    v = str(v or "").strip()
    datetime.date.fromisoformat(v)  # levanta ValueError se inválida
    return v

def _valid_link(v):
    link = str(v or "").strip()[:500]
    if not link:
        return ""
    if not re.fullmatch(r"https://[^\s'\"<>]+", link):
        raise ValueError("link deve ser https válido")
    return link

def _valid_contatos(v):
    from email.utils import parseaddr
    bruto = v if isinstance(v, list) else re.split(r"[,;\s]+", str(v or ""))
    out = []
    for c in bruto:
        c = str(c).strip()
        if not c:
            continue
        nome, addr = parseaddr(c)
        if nome or not re.fullmatch(r"[\w.+-]+@[\w-]+\.[\w.-]+", addr):
            raise ValueError(f"contato inválido: {c[:60]}")
        out.append(addr)
    if len(out) > 20:
        raise ValueError("máximo de 20 contatos por reunião")
    return out

def create(payload: dict) -> dict:
    payload = payload or {}
    titulo = str(payload.get("titulo") or "").strip()[:200]
    if not titulo: raise ValueError("título é obrigatório")
    kind = payload.get("tipo") if payload.get("tipo") in KINDS else "evento"
    owner = payload.get("responsavel") if payload.get("responsavel") in OWNERS else "usuario"
    hora = str(payload.get("hora") or "").strip()
    if hora and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", hora):
        raise ValueError("hora inválida, use HH:MM")
    item = {"id": uuid.uuid4().hex[:12], "titulo": titulo, "tipo": kind,
            "responsavel": owner, "data": _valid_date(payload.get("data")),
            "hora": hora, "notas": str(payload.get("notas") or "")[:500],
            "estado": "pendente",
            "link": _valid_link(payload.get("link")),
            "local": str(payload.get("local") or "").strip()[:200],
            "origem": str(payload.get("origem") or "local")[:40],
            "external_id": str(payload.get("external_id") or "")[:200],
            "criado_em": datetime.datetime.now().isoformat(timespec="seconds"),
            "editado_em": "", "edicoes": []}
    itens = _load(); itens.append(item); _save(itens); return item

def update(item_id: str, payload: dict) -> dict:
    itens = _load()
    for item in itens:
        if item["id"] != item_id: continue
        p = payload or {}
        if "titulo" in p and str(p["titulo"]).strip(): item["titulo"] = str(p["titulo"]).strip()[:200]
        if p.get("tipo") in KINDS: item["tipo"] = p["tipo"]
        if p.get("responsavel") in OWNERS: item["responsavel"] = p["responsavel"]
        if p.get("estado") in STATUSES: item["estado"] = p["estado"]
        if "data" in p: item["data"] = _valid_date(p["data"])
        if "hora" in p:
            hora = str(p["hora"] or "").strip()
            if hora and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", hora):
                raise ValueError("hora inválida, use HH:MM")
            item["hora"] = hora
        if "notas" in p: item["notas"] = str(p["notas"] or "")[:500]
        if "link" in p: item["link"] = _valid_link(p["link"])
        if "local" in p: item["local"] = str(p["local"] or "").strip()[:200]
        # Registo para a Myra reconhecer a edição depois (o quê/quando).
        agora = datetime.datetime.now().isoformat(timespec="seconds")
        item["editado_em"] = agora
        item.setdefault("edicoes", []).append(
            {"em": agora, "campos": sorted(k for k in p if k != "apagar")})
        item["edicoes"] = item["edicoes"][-20:]
        _save(itens); return item
    raise ValueError("item não encontrado")

def delete(item_id: str) -> bool:
    itens = _load(); rest = [i for i in itens if i["id"] != item_id]
    if len(rest) == len(itens): return False
    _save(rest); return True

def month(year: int, month_: int) -> dict:
    """Calendário de qualquer mês/ano (histórico e futuro) + itens dele."""
    year, month_ = int(year), int(month_)
    if not 1 <= month_ <= 12: raise ValueError("mês inválido")
    if not 1970 <= year <= 2100: raise ValueError("ano fora do intervalo suportado")
    weeks = _cal.Calendar(firstweekday=0).monthdatescalendar(year, month_)
    prefix = f"{year:04d}-{month_:02d}-"
    itens = sorted((i for i in _load() if i["data"].startswith(prefix)),
                   key=lambda i: (i["data"], i["hora"] or "99:99"))
    return {"ano": year, "mes": month_,
            "semanas": [[d.isoformat() for d in w] for w in weeks],
            "itens": itens,
            "anterior": {"ano": year - (month_ == 1), "mes": 12 if month_ == 1 else month_ - 1},
            "seguinte": {"ano": year + (month_ == 12), "mes": 1 if month_ == 12 else month_ + 1}}

def history(antes_de: str = "", depois_de: str = "") -> dict:
    """Histórico completo ordenado; filtros opcionais por data ISO."""
    itens = sorted(_load(), key=lambda i: (i["data"], i["hora"] or "99:99"))
    if antes_de: itens = [i for i in itens if i["data"] < antes_de]
    if depois_de: itens = [i for i in itens if i["data"] > depois_de]
    hoje = datetime.date.today().isoformat()
    return {"itens": itens,
            "passados": [i for i in itens if i["data"] < hoje],
            "hoje": [i for i in itens if i["data"] == hoje],
            "futuros": [i for i in itens if i["data"] > hoje],
            "myra_faz": [i for i in itens if i["responsavel"] == "myra" and i["estado"] == "pendente"],
            "voce_faz": [i for i in itens if i["responsavel"] == "usuario" and i["estado"] == "pendente"],
            "editados_recentes": sorted(
                (i for i in itens if i.get("editado_em")),
                key=lambda i: i["editado_em"], reverse=True)[:10]}

def items_do_dia(data: str | None = None) -> list:
    """Itens pendentes de um dia (fonte única do resumo diário)."""
    dia = data or datetime.date.today().isoformat()
    return sorted((i for i in _load()
                   if i["data"] == dia and i["estado"] == "pendente"),
                  key=lambda i: (i["hora"] or "99:99", i["titulo"].lower()))

def upsert_external(novos: list, origem: str, janela: tuple) -> dict:
    """Sincroniza itens externos (Google/.ics) sem duplicar.

    Mesmo (origem, external_id) atualiza; evento igual já criado à
    mão (título+data+hora) não ganha cópia; itens da origem dentro da
    janela que sumiram na fonte são removidos (cancelados lá)."""
    itens = _load()
    por_ext = {(i.get("origem"), i.get("external_id")): i
               for i in itens if i.get("external_id")}
    manuais = {(i["titulo"].strip().lower(), i["data"], i["hora"])
               for i in itens if i.get("origem", "local") == "local"}
    criados = atualizados = duplicados = 0
    vistos = set()
    for novo in novos or []:
        ext = str(novo.get("external_id") or "")
        if not ext:
            continue
        vistos.add(ext)
        atual = por_ext.get((origem, ext))
        if atual is not None:
            for campo in ("titulo", "tipo", "data", "hora", "local",
                          "notas", "link"):
                if campo in novo:
                    atual[campo] = novo[campo]
            atualizados += 1
            continue
        chave = (str(novo.get("titulo") or "").strip().lower(),
                 novo.get("data"), novo.get("hora") or "")
        if chave in manuais:
            duplicados += 1
            continue
        item = {"id": uuid.uuid4().hex[:12],
                "titulo": str(novo.get("titulo") or "Evento")[:200],
                "tipo": novo.get("tipo") if novo.get("tipo") in KINDS else "evento",
                "responsavel": "usuario", "data": _valid_date(novo.get("data")),
                "hora": novo.get("hora") or "",
                "notas": str(novo.get("notas") or "")[:500],
                "estado": "pendente", "link": _valid_link(novo.get("link")),
                "local": str(novo.get("local") or "")[:200],
                "origem": origem, "external_id": ext,
                "criado_em": datetime.datetime.now().isoformat(timespec="seconds"),
                "editado_em": "", "edicoes": []}
        itens.append(item)
        por_ext[(origem, ext)] = item
        criados += 1
    antes = len(itens)
    itens = [i for i in itens if not (
        i.get("origem") == origem and i.get("external_id")
        and janela[0] <= i["data"] <= janela[1]
        and i["external_id"] not in vistos)]
    _save(itens)
    return {"criados": criados, "atualizados": atualizados,
            "duplicados_evitados": duplicados,
            "removidos": antes - len(itens), "total_fonte": len(vistos)}

def import_ics_text(texto: str) -> dict:
    """Importa .ics para a Agenda (origem ics), sem duplicar."""
    import hashlib as _h
    novos, datas = [], []
    for bloco in (texto or "").split("BEGIN:VEVENT")[1:]:
        inicio = re.search(r"DTSTART[^:\n]*:(\d{8})(?:T(\d{2})(\d{2}))?", bloco)
        titulo = re.search(r"SUMMARY[^:\n]*:(.+)", bloco)
        if not inicio or not titulo:
            continue
        dia = datetime.datetime.strptime(inicio.group(1), "%Y%m%d").date()
        uid = re.search(r"UID[^:\n]*:(.+)", bloco)
        ext = (uid.group(1).strip() if uid else
               _h.sha256((titulo.group(1) + inicio.group(0)).encode()).hexdigest()[:24])
        datas.append(dia)
        novos.append({"titulo": titulo.group(1).strip()[:200],
                      "tipo": "agendamento", "data": dia.isoformat(),
                      "hora": f"{inicio.group(2)}:{inicio.group(3)}" if inicio.group(2) else "",
                      "external_id": ext + "@" + dia.isoformat()})
    if not novos:
        return {"criados": 0, "atualizados": 0, "duplicados_evitados": 0,
                "removidos": 0, "total_fonte": 0}
    return upsert_external(novos, origem="ics",
                           janela=(min(datas).isoformat(), max(datas).isoformat()))

# ------------------------------------------------------- reuniões / convites
import secrets as _secrets
import unicodedata as _ud

MEETING_LINK_RE = re.compile(
    r"https?://(?:[a-z0-9-]+\.)?(?:zoom\.us|meet\.google\.com|"
    r"teams\.microsoft\.com|teams\.live\.com|webex\.com|meet\.jit\.si|"
    r"whereby\.com|gotomeet\.me|chime\.aws)/[^\s<>\"')]+", re.I)

def _slug(texto):
    t = _ud.normalize("NFKD", texto or "reuniao").encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-")[:40] or "reuniao"

def create_meeting(payload: dict) -> dict:
    """Cria reunião na Agenda com link real e partilhável (sala Jitsi
    gratuita, sem conta) para o usuário mandar aos contatos."""
    payload = dict(payload or {})
    payload.setdefault("tipo", "agendamento")
    payload.setdefault("responsavel", "usuario")
    link = str(payload.get("link") or "").strip()
    if not link:
        link = (f"https://meet.jit.si/Myra-{_slug(payload.get('titulo'))}-"
                f"{_secrets.token_hex(16)}")
    payload["link"] = link
    item = create(payload)
    contatos = _valid_contatos(payload.get("contatos"))
    item["contatos"] = contatos
    itens = _load()
    for i in itens:
        if i["id"] == item["id"]: i["contatos"] = contatos
    _save(itens)
    convite = (f"Convite para reunião: {item['titulo']}\n"
               f"Quando: {item['data']}" + (f" às {item['hora']}" if item["hora"] else "") +
               f"\nEntrar na reunião: {link}\n\nCriado com a Myra.")
    return {"item": item, "link": link, "contatos": contatos, "convite": convite}

def parse_email_invite(texto: str, assunto: str = "") -> dict | None:
    """Identifica convite de reunião num e-mail: link + data/hora/título."""
    texto = texto or ""
    m = MEETING_LINK_RE.search(texto)
    ics = "BEGIN:VEVENT" in texto or "text/calendar" in texto.lower()
    if not m and not ics:
        return None
    link = m.group(0).rstrip(".,") if m else ""
    data = hora = ""
    dt = re.search(r"DTSTART[^:\n]*:(\d{4})(\d{2})(\d{2})(?:T(\d{2})(\d{2}))?", texto)
    if dt:
        data = f"{dt.group(1)}-{dt.group(2)}-{dt.group(3)}"
        if dt.group(4): hora = f"{dt.group(4)}:{dt.group(5)}"
    if not data:
        d = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b(?:[^\d]{0,12}(\d{1,2}):(\d{2}))?", texto)
        if d:
            data = f"{d.group(1)}-{d.group(2)}-{d.group(3)}"
            if d.group(4): hora = f"{int(d.group(4)):02d}:{d.group(5)}"
    if not data:
        d = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b(?:[^\d]{0,12}(\d{1,2}):(\d{2}))?", texto)
        if d:
            data = f"{d.group(3)}-{int(d.group(2)):02d}-{int(d.group(1)):02d}"
            if d.group(4): hora = f"{int(d.group(4)):02d}:{d.group(5)}"
    titulo = assunto.strip()
    sm = re.search(r"SUMMARY[^:\n]*:(.+)", texto)
    if sm: titulo = sm.group(1).strip()
    titulo = re.sub(r"^(convite|invite|reuni[aã]o|meeting)[:\-]\s*", "", titulo, flags=re.I)
    return {"titulo": titulo or "Reunião", "data": data, "hora": hora, "link": link}

def import_email_invites(emails: list) -> dict:
    """emails: [{assunto, corpo}] -> cria itens na Agenda sem duplicar."""
    existentes = {(i.get("link"), i["data"]) for i in _load() if i.get("link")}
    criados, ignorados = [], 0
    for em in emails or []:
        convite = parse_email_invite(em.get("corpo", ""), em.get("assunto", ""))
        if not convite or not convite["data"]:
            ignorados += 1; continue
        if (convite["link"], convite["data"]) in existentes:
            ignorados += 1; continue
        item = create({**convite, "tipo": "agendamento", "responsavel": "usuario",
                       "notas": "Convite identificado no seu e-mail."})
        existentes.add((convite["link"], convite["data"]))
        criados.append(item)
    return {"criados": criados, "ignorados": ignorados}

# --- Lembrete pedido por prompt (plataforma, widget, voz) -----------------
_DIAS = {"segunda": 0, "terca": 1, "terça": 1, "quarta": 2, "quinta": 3,
         "sexta": 4, "sabado": 5, "sábado": 5, "domingo": 6}
_MESES = {"janeiro": 1, "fevereiro": 2, "marco": 3, "março": 3, "abril": 4,
          "maio": 5, "junho": 6, "julho": 7, "agosto": 8, "setembro": 9,
          "outubro": 10, "novembro": 11, "dezembro": 12}

def parse_reminder_request(texto, agora=None):
    """'me lembra de ligar à mãe amanhã às 18h' -> payload de lembrete.

    Só pedidos de criar (não rouba perguntas/listas nem 'lembra do que
    eu disse'). Devolve None quando não é pedido de lembrete."""
    t = " " + str(texto or "").strip() + " "
    low = t.lower()
    if re.search(r"\b(quais|lista|listar|mostra|mostrar|apaga|apagar|remove|remover|"
                 r"do que|da conversa|o que eu (disse|falei))\b", low):
        return None
    m = re.search(r"\b(?:me\s+lembra|lembra-?me|lembre-?me|remind\s+me)\b\s*(?:de\s+|to\s+)?(.+)",
                  t, re.I | re.S)
    if not m:
        m = re.search(r"\b(?:cria|criar|crie|adiciona|adicionar|adicione|coloca|colocar|"
                      r"agenda|agendar|add|create|set)\b[^.]*?\blembrete\b\s*"
                      r"(?:para\s+|de\s+|to\s+|:\s*)?(.+)", t, re.I | re.S)
    if not m:
        return None
    resto = m.group(1).strip(" .!?")
    agora = agora or datetime.datetime.now()
    data, hora = agora.date(), ""
    # relativo: daqui a / em N minutos|horas|dias
    rel = re.search(r"\b(?:daqui\s+a|em)\s+(\d+)\s*(minutos?|min|horas?|h|dias?)\b", resto, re.I)
    if rel:
        n, un = int(rel.group(1)), rel.group(2).lower()
        delta = (datetime.timedelta(minutes=n) if un.startswith(("min",))
                 else datetime.timedelta(hours=n) if un.startswith("h")
                 else datetime.timedelta(days=n))
        quando = agora + delta
        data, hora = quando.date(), quando.strftime("%H:%M")
        resto = (resto[:rel.start()] + resto[rel.end():]).strip()
    # datas nomeadas
    for padrao, dias in ((r"\bdepois\s+de\s+amanh[ãa]\b", 2), (r"\bamanh[ãa]\b", 1),
                         (r"\bhoje\b", 0), (r"\btomorrow\b", 1), (r"\btoday\b", 0)):
        mm = re.search(padrao, resto, re.I)
        if mm:
            data = agora.date() + datetime.timedelta(days=dias)
            resto = (resto[:mm.start()] + resto[mm.end():]).strip()
            break
    # dia DD de MES [de AAAA] / DD/MM[/AAAA] / AAAA-MM-DD
    mm = re.search(r"\b(?:dia\s+)?(\d{1,2})\s+de\s+(" + "|".join(_MESES) +
                   r")(?:\s+de\s+(\d{4}))?\b", resto, re.I)
    if mm:
        ano = int(mm.group(3) or agora.year)
        try:
            data = datetime.date(ano, _MESES[mm.group(2).lower()], int(mm.group(1)))
        except ValueError:
            return None  # data invalida: nao cria nem quebra
        if not mm.group(3) and data < agora.date():
            data = datetime.date(ano + 1, data.month, data.day)
        resto = (resto[:mm.start()] + resto[mm.end():]).strip()
    else:
        mm = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b|\b(?:dia\s+)?(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b",
                       resto)
        if mm:
            try:
                if mm.group(1):
                    data = datetime.date(int(mm.group(1)), int(mm.group(2)), int(mm.group(3)))
                else:
                    ano = int(mm.group(6) or agora.year)
                    if ano < 100: ano += 2000
                    data = datetime.date(ano, int(mm.group(5)), int(mm.group(4)))
            except ValueError:
                return None  # data invalida: nao cria nem quebra
                if not mm.group(6) and data < agora.date():
                    data = datetime.date(ano + 1, data.month, data.day)
            resto = (resto[:mm.start()] + resto[mm.end():]).strip()
        else:  # dia da semana (próxima ocorrência)
            mm = re.search(r"\b(?:na|no|nesta|neste|pr[óo]xima|pr[óo]ximo)?\s*(" +
                           "|".join(_DIAS) + r")(?:-feira)?\b", resto, re.I)
            if mm:
                delta = (_DIAS[mm.group(1).lower()] - agora.weekday()) % 7 or 7
                data = agora.date() + datetime.timedelta(days=delta)
                resto = (resto[:mm.start()] + resto[mm.end():]).strip()
    # hora: às 18h30 / 18:30 / 6 da tarde / meio-dia / at 6pm
    mm = re.search(r"\bmeio-?dia\b", resto, re.I)
    if mm:
        hora = "12:00"; resto = (resto[:mm.start()] + resto[mm.end():]).strip()
    else:
        mm = re.search(r"\b(?:[àa]s\s+|at\s+)?(\d{1,2})(?:[:h](\d{2}))?\s*"
                       r"(h|horas?|am|pm|da\s+manh[ãa]|da\s+tarde|da\s+noite)?\b", resto, re.I)
        # só aceita se houver marcador de hora (evita roubar números do título)
        if mm and (mm.group(2) or mm.group(3) or re.search(r"[àa]s\s*$|at\s*$",
                   resto[:mm.start()].lower())):
            h, mi = int(mm.group(1)), int(mm.group(2) or 0)
            suf = (mm.group(3) or "").lower()
            if ("tarde" in suf or "noite" in suf or suf == "pm") and h < 12: h += 12
            if suf == "am" and h == 12: h = 0
            if h <= 23 and mi <= 59:
                hora = f"{h:02d}:{mi:02d}"
                resto = (resto[:mm.start()] + resto[mm.end():]).strip()
    titulo = re.sub(r"\s+", " ", resto).strip(" ,.-")
    titulo = re.sub(r"^(?:de|para|que|to)\s+", "", titulo, flags=re.I).strip()
    if not titulo:
        return None
    return {"titulo": titulo[:200], "data": data.isoformat(), "hora": hora,
            "tipo": "lembrete", "responsavel": "usuario"}

def create_reminder_from_prompt(texto, agora=None):
    """Cria o lembrete na Agenda; devolve (item, confirmação) ou None."""
    payload = parse_reminder_request(texto, agora=agora)
    if not payload:
        return None
    item = create(payload)
    quando = item["data"] + (f" às {item['hora']}" if item["hora"] else "")
    return item, (f"Lembrete criado na Agenda: “{item['titulo']}” — {quando}. "
                  "Está na seção Lembretes da aba Agenda.")

# --- Tudo da Agenda por prompt: calendário, reuniões, etc. ---------------
def _norm(t):
    return _ud.normalize("NFKD", str(t or "").lower()).encode("ascii", "ignore").decode()

def _achar(termo):
    termo = _norm(termo).strip(" .!?\"'«»")
    termo = re.sub(r"^(o|a|os|as|um|uma)\s+", "", termo)
    if not termo:
        return []
    return [i for i in _load() if i["estado"] == "pendente"
            and termo in _norm(i["titulo"])]

def _fmt(i):
    return (f"• {i['titulo']} — {i['data']}" + (f" às {i['hora']}" if i["hora"] else "")
            + f" ({i['tipo']}, {'a Myra faz' if i['responsavel'] == 'myra' else 'você faz'})"
            + (f"\n  Local: {i['local']}" if i.get("local") else "")
            + (f"\n  Entrar: {i['link']}" if i.get("link") else ""))

def handle_agenda_prompt(texto, agora=None):
    """Prompt (plataforma/widget/voz) -> ação real na Agenda ou None.

    Cobre: lembretes, eventos/compromissos do calendário, agendamentos,
    reuniões com link (e contatos), trabalhos 'a Myra faz / você faz',
    consulta (hoje/amanhã/semana/tudo), concluir, cancelar/apagar e
    remarcar — sempre na mesma Agenda/seções da aba."""
    t = str(texto or "").strip()
    low = _norm(t)
    agora = agora or datetime.datetime.now()
    if not t:
        return None
    # consultar
    if re.search(r"\b(o que (eu )?tenho|quais (sao )?(os |as )?(meus|minhas)?\s*"
                 r"(lembretes|reunioes|compromissos|eventos|agendamentos|tarefas)|"
                 r"mostra(r)? (a )?(minha )?agenda|agenda de (hoje|amanha)|"
                 r"what do i have|show (my )?agenda)\b", low):
        itens = [i for i in _load() if i["estado"] == "pendente"]
        tipo = next((k for k in ("lembrete", "agendamento", "evento", "trabalho")
                     if k in low or (k == "agendamento" and "reuniao" in low)), None)
        if tipo:
            itens = [i for i in itens if i["tipo"] == tipo]
        if "amanha" in low:
            dia = (agora.date() + datetime.timedelta(days=1)).isoformat()
            itens = [i for i in itens if i["data"] == dia]; rotulo = "amanhã"
        elif "semana" in low:
            fim = (agora.date() + datetime.timedelta(days=7)).isoformat()
            itens = [i for i in itens if agora.date().isoformat() <= i["data"] <= fim]
            rotulo = "nos próximos 7 dias"
        elif "tudo" in low or "todos" in low or (tipo and "hoje" not in low):
            rotulo = "na Agenda"
        else:
            itens = [i for i in itens if i["data"] == agora.date().isoformat()]
            rotulo = "hoje"
        itens.sort(key=lambda i: (i["data"], i["hora"] or ""))
        if not itens:
            return None, f"Não tens nada {rotulo} na Agenda."
        return None, f"Na Agenda, {rotulo}:\n" + "\n".join(_fmt(i) for i in itens[:20])
    # concluir / cancelar / apagar
    m = re.search(r"\b(?:marca|marcar|conclui|concluir|termina|feito)\b\s+(.+?)\s+como\s+feito\b", t, re.I) \
        or re.search(r"\b(?:conclui|concluir)\b\s+(?:o|a)?\s*(.+)", t, re.I)
    acao = "feito" if m else None
    if not m:
        m = re.search(r"\b(?:cancela|cancelar|apaga|apagar|remove|remover|exclui|excluir)\b\s+"
                      r"(?:o|a)?\s*(?:lembrete|evento|compromisso|agendamento|reuni[aã]o|tarefa|trabalho)?\s*(?:de\s+|do\s+|da\s+)?(.+)",
                      t, re.I)
        acao = "apagar" if m else None
    if m and acao:
        achados = _achar(m.group(1))
        if not achados:
            if not re.search(r"\b(lembrete|evento|compromisso|agendamento|reuniao|agenda|calendario)\b", low):
                return None  # "cancela a música/arquivo/tarefa" não é Agenda
            return None, f"Não encontrei “{m.group(1).strip()}” pendente na Agenda."
        if len(achados) > 1:
            return None, ("Encontrei mais de um item parecido; diz o título exato:\n"
                          + "\n".join(_fmt(i) for i in achados[:10]))
        item = achados[0]
        if acao == "feito":
            update(item["id"], {"estado": "feito"})
            return item, f"Feito ✓ “{item['titulo']}” marcado como concluído na Agenda."
        delete(item["id"])
        return item, f"Apagado da Agenda: “{item['titulo']}”."
    # remarcar / mudar data-hora
    m = re.search(r"\b(?:remarca|remarcar|reagenda|reagendar|muda|mudar|altera|alterar)\b\s+"
                  r"(?:o|a)?\s*(?:lembrete|evento|compromisso|agendamento|reuni[aã]o|tarefa)?\s*(.+?)\s+para\s+(.+)",
                  t, re.I)
    if m:
        achados = _achar(m.group(1))
        quando = parse_reminder_request("me lembra de item " + m.group(2), agora=agora)
        if not achados:
            if not re.search(r"\b(remarca|reagenda|lembrete|evento|compromisso|agendamento|reuniao|agenda)\b", low):
                return None  # "muda o volume/idioma para X" não é Agenda
            return None, f"Não encontrei “{m.group(1).strip()}” pendente na Agenda."
        if len(achados) > 1:
            return None, ("Encontrei mais de um item parecido; diz o título exato:\n"
                          + "\n".join(_fmt(i) for i in achados[:10]))
        item = update(achados[0]["id"], {"data": quando["data"], "hora": quando["hora"]})
        return item, (f"Remarcado: “{item['titulo']}” agora é {item['data']}"
                      + (f" às {item['hora']}" if item["hora"] else "") + " na Agenda.")
    # reunião com link (+ contatos por e-mail no pedido)
    m = re.search(r"\b(?:marca|marcar|cria|criar|crie|agenda|agendar|organiza|organizar|"
                  r"schedule|create)\b\s+(?:uma\s+|a\s+)?(?:reuni[aã]o|meeting|videochamada)\b\s*(.*)",
                  t, re.I | re.S)
    if m:
        resto = m.group(1).strip(" .!?")
        contatos = re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", resto)
        for c in contatos:
            resto = resto.replace(c, " ")
        base = parse_reminder_request("me lembra de " + (resto or "reunião"), agora=agora) \
            or {"titulo": "Reunião", "data": agora.date().isoformat(), "hora": ""}
        titulo = base["titulo"]
        if not re.search(r"reuni", _norm(titulo)):
            titulo = "Reunião " + titulo if titulo else "Reunião"
        r = create_meeting({"titulo": titulo[:200], "data": base["data"],
                            "hora": base["hora"], "contatos": ", ".join(contatos)})
        item = r["item"]
        return item, (f"Reunião criada na Agenda: “{item['titulo']}” — {item['data']}"
                      + (f" às {item['hora']}" if item["hora"] else "")
                      + f".\nLink para mandar aos contatos: {r['link']}")
    # lembrete (caminho já existente)
    lem = create_reminder_from_prompt(t, agora=agora)
    if lem:
        return lem
    # evento / compromisso / agendamento / tarefa / trabalho / na agenda
    m = re.search(r"\b(?:cria|criar|crie|adiciona|adicionar|adicione|coloca|colocar|"
                  r"agenda|agendar|marca|marcar|add|create|schedule)\b\s+"
                  r"(?:um\s+|uma\s+|o\s+|a\s+)?"
                  r"(evento|compromisso|agendamento|tarefa|trabalho|item)?\s*"
                  r"(?:na\s+agenda\s+|no\s+calend[aá]rio\s+)?(?:para\s+|de\s+|:\s*)?(.+)",
                  t, re.I | re.S)
    if m and (m.group(1) or re.search(r"\b(na agenda|no calendario)\b", low)
              or re.match(r"\s*(agenda|agendar|marca|marcar)\b", low)):
        tipo_palavra = _norm(m.group(1) or "")
        tipo = {"evento": "evento", "compromisso": "evento",
                "agendamento": "agendamento", "tarefa": "trabalho",
                "trabalho": "trabalho"}.get(tipo_palavra, "agendamento")
        resto = m.group(2).strip(" .!?")
        responsavel = "usuario"
        if re.search(r"\b(para (voce|ti|a myra)|a myra faz|voce faz)\b", _norm(resto)) \
                or re.match(r"\s*(você|voce|ti|a\s+myra)\b", resto, re.I):
            responsavel = "myra"
            resto = re.sub(r"^\s*(?:para\s+)?(você|voce|ti|a\s+myra)\s+", "", resto, flags=re.I)
            resto = re.sub(r"\bpara\s+(você|voce|ti|a\s+myra)\b", "", resto, flags=re.I)
        base = parse_reminder_request("me lembra de " + resto, agora=agora)
        if not base or not base["titulo"]:
            return None
        item = create({**base, "tipo": tipo, "responsavel": responsavel})
        secao = {"evento": "calendário", "agendamento": "calendário",
                 "trabalho": "“A Myra faz”" if responsavel == "myra" else "“Você faz”"}[tipo]
        return item, (f"Adicionado à Agenda ({secao}): “{item['titulo']}” — {item['data']}"
                      + (f" às {item['hora']}" if item["hora"] else "") + ".")
    return None

# --- Evento percebido na conversa, sem comando: sugerir adicionar -------
def _pending_path(): return user_data.data_dir() / "agenda_sugestao.json"

_EVENTO_RE = re.compile(
    r"\b(tenho|temos|vou|vamos|preciso|consulta|dentista|medico|reuniao|"
    r"aniversario|prova|exame|entrevista|aula|compromisso|festa|casamento|"
    r"viagem|voo|pagar|vencimento|entrega|prazo|apresentacao|treino|jogo|"
    r"appointment|meeting|dentist|doctor|birthday|exam|interview|flight)\b")
_DATA_RE = re.compile(
    r"\b(hoje|amanha|depois de amanha|segunda|terca|quarta|quinta|sexta|"
    r"sabado|domingo|today|tomorrow|monday|tuesday|wednesday|thursday|"
    r"friday|saturday|sunday)\b|\b\d{1,2}/\d{1,2}(/\d{2,4})?\b|"
    r"\bdia \d{1,2} de (janeiro|fevereiro|marco|abril|maio|junho|julho|"
    r"agosto|setembro|outubro|novembro|dezembro)\b")

def detect_event_suggestion(texto, agora=None):
    """Frase de conversa que descreve um evento futuro, sem comando:
    'tenho dentista amanhã às 15h' -> payload + pergunta de sugestão.
    Não rouba perguntas, pedidos de ajuda, passado nem hipóteses."""
    t = str(texto or "").strip()
    low = _norm(t)
    if not t or "?" in t or len(t) > 300:
        return None
    if re.search(r"\b(ontem|tive|foi|era|aconteceu|talvez|queria|gostaria|"
                 r"se eu|ajuda|ajudar|explica|resume|traduz|pesquisa|busca|"
                 r"cria|adiciona|agenda|marca|lembra|apaga|cancela)\b", low):
        return None
    if not (_EVENTO_RE.search(low) and _DATA_RE.search(low)):
        return None
    limpo = re.sub(r"^\s*(eu\s+)?(tenho|temos|vou\s+(?:a|ao|para)?|vamos|"
                   r"preciso\s+(?:de\s+)?(?:ir\s+(?:a|ao)\s+)?)\s*", "", t, flags=re.I)
    base = parse_reminder_request("me lembra de " + limpo, agora=agora)
    if not base or not base["titulo"]:
        return None
    agora = agora or datetime.datetime.now()
    if base["data"] < agora.date().isoformat():
        return None
    # já existe igual pendente? não sugerir duplicado
    for i in _load():
        if (i["estado"] == "pendente" and i["data"] == base["data"]
                and _norm(i["titulo"]) == _norm(base["titulo"])):
            return None
    tipo = "lembrete" if re.search(r"aniversario|pagar|vencimento|prazo|entrega",
                                   _norm(base["titulo"])) else "evento"
    payload = {**base, "tipo": tipo, "responsavel": "usuario"}
    p = _pending_path(); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"payload": payload,
                             "em": agora.isoformat(timespec="seconds")},
                            ensure_ascii=False), encoding="utf-8")
    quando = payload["data"] + (f" às {payload['hora']}" if payload["hora"] else "")
    return payload, (f"Percebi um compromisso: “{payload['titulo']}” — {quando}. "
                     "Quer que eu adicione à Agenda?")

def handle_event_suggestion_reply(texto, agora=None):
    """'Sim'/'Não' depois da sugestão: cria na Agenda ou descarta."""
    low = _norm(texto).strip(" .!?")
    if low not in ("sim", "pode", "pode adicionar", "adiciona", "adicionar",
                   "yes", "ok", "claro", "nao", "no", "deixa", "agora nao"):
        return None
    try:
        pend = json.loads(_pending_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    agora = agora or datetime.datetime.now()
    try:
        idade = agora - datetime.datetime.fromisoformat(pend["em"])
    except (KeyError, ValueError):
        idade = datetime.timedelta(days=1)
    _pending_path().unlink(missing_ok=True)
    if idade > datetime.timedelta(minutes=30):
        return None
    if low in ("nao", "no", "deixa", "agora nao"):
        return None, "Tudo bem, não adicionei à Agenda."
    item = create(pend["payload"])
    quando = item["data"] + (f" às {item['hora']}" if item["hora"] else "")
    return item, f"Adicionado à Agenda: “{item['titulo']}” — {quando}."
