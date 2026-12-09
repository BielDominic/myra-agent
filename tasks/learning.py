"""Aprendizagem com consentimento + registo de skills da Myra.

Assenta em ``tasks.structured_memory``: uma preferência aprendida e
confirmada é gravada lá (kind='preferencia'), por isso aparece na
pesquisa e no contexto como qualquer outra memória. Este módulo guarda,
num SQLite próprio (env ``MYRA_LEARNING_DB``; por omissão
``learning.sqlite3`` na mesma pasta de dados da memória estruturada):

- o consentimento explícito para aprender preferências (ligado/desligado,
  persistido, DESLIGADO por omissão);
- os metadados de cada preferência aprendida (fonte, confiança, datas);
- propostas em conflito com uma preferência existente do mesmo título,
  pendentes de confirmação (nunca sobrescrevem silenciosamente);
- o registo de skills criadas (nome, descrição, passos, ferramentas),
  com validação e teste em modo seco (dry-run determinístico que não
  executa ferramenta nenhuma).

Nota de integração: ``structured_memory`` não expõe apagar/atualizar, por
isso ``esquecer`` e a confirmação de um conflito removem a linha antiga
diretamente da base SQLite dela (caminho via ``structured_memory._path``).
Sem isso, "esquecer" seria fictício: a memória continuaria pesquisável.

API principal (nomes pt-BR; erros bilingues pt-BR/en onde indicado):
    consentimento() / definir_consentimento(ativo)
    aprender(titulo, conteudo, fonte=..., confianca=...)
    listar_preferencias() / listar_pendentes()
    confirmar_pendente(id) / rejeitar_pendente(id)
    esquecer(memory_id) / explicar(memory_id)
    criar_skill(nome, descricao, passos, ferramentas, ferramentas_permitidas=...)
    validar_skill(nome_ou_id, ferramentas_permitidas=...)
    testar_skill(nome_ou_id_ou_definicao, ferramentas_permitidas=...)
    listar_skills() / obter_skill(nome_ou_id) / remover_skill(nome_ou_id)
"""
from __future__ import annotations

import json
import math
import os
import sqlite3
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from tasks import structured_memory


class ConsentimentoNecessarioError(PermissionError):
    """aprender() foi chamado com a aprendizagem desligada."""


class NaoEncontradoError(LookupError):
    """Memória, pendente ou skill inexistente."""


class SkillDuplicadaError(ValueError):
    """Já existe uma skill com esse nome (comparação sem caixa/acentos)."""


# --------------------------------------------------------------------------
# Infraestrutura
# --------------------------------------------------------------------------

def _norm(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").strip().lower())
    return " ".join(
        "".join(c for c in text if not unicodedata.combining(c)).split())


def _iso(ts) -> str | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(float(ts), tz=timezone.utc).isoformat()


def _path() -> Path:
    configured = os.environ.get("MYRA_LEARNING_DB", "").strip()
    if configured:
        path = Path(configured).expanduser()
        # Aceita também uma pasta de dados, não só o ficheiro.
        if path.is_dir() or configured.endswith(("/", os.sep)):
            return path / "learning.sqlite3"
        return path
    base = os.environ.get("LOCALAPPDATA", "").strip()
    root = Path(base) / "Myra" if base else Path.home() / ".local" / "share" / "myra"
    return root / "learning.sqlite3"


def _connect() -> sqlite3.Connection:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS settings(
            key TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS preference_meta(
            memory_id INTEGER PRIMARY KEY, titulo_norm TEXT NOT NULL,
            fonte TEXT NOT NULL, confianca REAL NOT NULL,
            created_at REAL NOT NULL, updated_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS pending_preferences(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            titulo TEXT NOT NULL, titulo_norm TEXT NOT NULL,
            conteudo TEXT NOT NULL, fonte TEXT NOT NULL,
            confianca REAL NOT NULL, conflito_memory_id INTEGER,
            status TEXT NOT NULL DEFAULT 'pendente',
            resultado_memory_id INTEGER,
            created_at REAL NOT NULL, resolved_at REAL);
        CREATE TABLE IF NOT EXISTS skills(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL, nome_norm TEXT NOT NULL UNIQUE,
            descricao TEXT NOT NULL, passos_json TEXT NOT NULL,
            ferramentas_json TEXT NOT NULL, permitidas_json TEXT,
            created_at REAL NOT NULL, updated_at REAL NOT NULL);
        """
    )
    return conn


def _structured_preferences() -> list[dict]:
    """Todas as preferências da memória estruturada (search() limita a 100)."""
    path = structured_memory._path()
    if not path.exists():
        return []
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT * FROM memories WHERE kind='preferencia' ORDER BY id"
        ).fetchall()
        return [dict(r) for r in rows]
    except sqlite3.OperationalError:
        return []  # tabela ainda não criada
    finally:
        conn.close()


def _structured_delete(memory_id: int) -> bool:
    path = structured_memory._path()
    if not path.exists():
        return False
    conn = sqlite3.connect(path, timeout=10)
    try:
        cur = conn.execute("DELETE FROM memories WHERE id=?", (int(memory_id),))
        conn.commit()
        return cur.rowcount > 0
    except sqlite3.OperationalError:
        return False
    finally:
        conn.close()


# --------------------------------------------------------------------------
# 1) Consentimento
# --------------------------------------------------------------------------

_CONSENT_KEY = "aprender_preferencias"


def estado_consentimento() -> dict:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT value, updated_at FROM settings WHERE key=?",
            (_CONSENT_KEY,)).fetchone()
    finally:
        conn.close()
    if row is None:
        # Nunca definido = desligado. Aprender exige opt-in explícito.
        return {"consentimento": False, "definido": False, "atualizado_em": None}
    return {"consentimento": row["value"] == "1", "definido": True,
            "atualizado_em": _iso(row["updated_at"])}


def consentimento() -> bool:
    return estado_consentimento()["consentimento"]


def definir_consentimento(ativo: bool) -> dict:
    """Liga/desliga a aprendizagem. Desligar não apaga o já aprendido
    (para isso existe esquecer()); só impede aprender coisas novas."""
    if not isinstance(ativo, bool):
        raise ValueError("ativo deve ser True ou False / ativo must be True or False")
    now = time.time()
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO settings(key,value,updated_at) VALUES(?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, "
            "updated_at=excluded.updated_at",
            (_CONSENT_KEY, "1" if ativo else "0", now))
        conn.commit()
    finally:
        conn.close()
    return estado_consentimento()


def _exigir_consentimento() -> None:
    if not consentimento():
        raise ConsentimentoNecessarioError(
            "Aprendizagem desligada: não aprendi nada. Ativa o consentimento "
            "para aprender preferências primeiro. / Learning is off: nothing "
            "was learned. Turn on consent to learn preferences first.")


# --------------------------------------------------------------------------
# 2) Aprender / conflito / esquecer / explicar
# --------------------------------------------------------------------------

def _validar_confianca(confianca) -> float:
    if isinstance(confianca, bool) or not isinstance(confianca, (int, float)):
        raise ValueError("confianca deve ser um número entre 0 e 1 / "
                         "confidence must be a number between 0 and 1")
    valor = float(confianca)
    if not math.isfinite(valor) or not 0.0 <= valor <= 1.0:
        raise ValueError("confianca deve estar entre 0 e 1 / "
                         "confidence must be between 0 and 1")
    return valor


def _meta(memory_id: int) -> dict | None:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM preference_meta WHERE memory_id=?",
            (int(memory_id),)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def _preference_view(memory: dict, meta: dict | None) -> dict:
    return {
        "id": memory["id"],
        "titulo": memory["title"],
        "conteudo": memory["content"],
        "fonte": meta["fonte"] if meta else memory["source"],
        "confianca": meta["confianca"] if meta else None,
        "status": "confirmada",
        "aprendida": meta is not None,
        "criado_em": _iso(memory["created_at"]),
        "atualizado_em": _iso(memory["updated_at"]),
    }


def _pending_view(row: dict) -> dict:
    return {
        "pendente_id": row["id"],
        "titulo": row["titulo"],
        "conteudo": row["conteudo"],
        "fonte": row["fonte"],
        "confianca": row["confianca"],
        "status": row["status"],
        "conflito_com_id": row["conflito_memory_id"],
        "resultado_id": row["resultado_memory_id"],
        "criado_em": _iso(row["created_at"]),
        "resolvido_em": _iso(row["resolved_at"]),
    }


def listar_preferencias() -> list[dict]:
    """Preferências confirmadas, incluindo as gravadas manualmente fora
    da aprendizagem (confianca=None, aprendida=False)."""
    conn = _connect()
    try:
        metas = {r["memory_id"]: dict(r) for r in conn.execute(
            "SELECT * FROM preference_meta")}
    finally:
        conn.close()
    return [_preference_view(m, metas.get(m["id"]))
            for m in _structured_preferences()]


def listar_pendentes() -> list[dict]:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM pending_preferences WHERE status='pendente' "
            "ORDER BY id").fetchall()
        return [_pending_view(dict(r)) for r in rows]
    finally:
        conn.close()


def _gravar_confirmada(titulo, conteudo, fonte, confianca) -> dict:
    memory = structured_memory.remember("preferencia", titulo, conteudo, fonte)
    now = time.time()
    conn = _connect()
    try:
        conn.execute(
            "INSERT INTO preference_meta(memory_id,titulo_norm,fonte,confianca,"
            "created_at,updated_at) VALUES(?,?,?,?,?,?)",
            (memory["id"], _norm(titulo), fonte, confianca, now, now))
        conn.commit()
    finally:
        conn.close()
    return _preference_view(memory, _meta(memory["id"]))


def aprender(titulo, conteudo, fonte="conversa", confianca=1.0) -> dict:
    """Aprende uma preferência, se houver consentimento.

    - Sem consentimento: ConsentimentoNecessarioError, nada é gravado.
    - Título novo: grava e devolve status='confirmada'.
    - Mesmo título e mesmo conteúdo: idempotente, devolve a existente
      (atualiza fonte/confiança dos metadados, se já era aprendida).
    - Mesmo título, conteúdo diferente: NÃO sobrescreve. Cria uma
      proposta pendente (status='pendente_confirmacao') para
      confirmar_pendente()/rejeitar_pendente().
    """
    _exigir_consentimento()
    titulo = str(titulo or "").strip()
    conteudo = str(conteudo or "").strip()
    fonte = str(fonte or "").strip() or "conversa"
    if not titulo or not conteudo:
        raise ValueError("titulo e conteudo são obrigatórios / "
                         "title and content are required")
    confianca = _validar_confianca(confianca)
    titulo_norm = _norm(titulo)

    existente = next(
        (m for m in _structured_preferences() if _norm(m["title"]) == titulo_norm),
        None)

    if existente is not None and _norm(existente["content"]) == _norm(conteudo):
        meta = _meta(existente["id"])
        if meta is not None:
            conn = _connect()
            try:
                conn.execute(
                    "UPDATE preference_meta SET fonte=?, confianca=?, "
                    "updated_at=? WHERE memory_id=?",
                    (fonte, confianca, time.time(), existente["id"]))
                conn.commit()
            finally:
                conn.close()
            meta = _meta(existente["id"])
        view = _preference_view(existente, meta)
        view["resultado"] = "ja_existia"
        return view

    if existente is not None:
        now = time.time()
        conn = _connect()
        try:
            # Uma proposta pendente por título: a nova substitui a antiga
            # (marcada 'substituida', nunca aplicada em silêncio).
            conn.execute(
                "UPDATE pending_preferences SET status='substituida', "
                "resolved_at=? WHERE titulo_norm=? AND status='pendente'",
                (now, titulo_norm))
            cur = conn.execute(
                "INSERT INTO pending_preferences(titulo,titulo_norm,conteudo,"
                "fonte,confianca,conflito_memory_id,created_at) "
                "VALUES(?,?,?,?,?,?,?)",
                (titulo, titulo_norm, conteudo, fonte, confianca,
                 existente["id"], now))
            conn.commit()
            row = dict(conn.execute(
                "SELECT * FROM pending_preferences WHERE id=?",
                (cur.lastrowid,)).fetchone())
        finally:
            conn.close()
        return {
            "status": "pendente_confirmacao",
            "pendente_id": row["id"],
            "proposta": _pending_view(row),
            "conflito_com": _preference_view(existente, _meta(existente["id"])),
            "mensagem": (
                f"Já sei «{existente['title']}: {existente['content']}». "
                f"Não substituí por «{conteudo}» sem confirmação. / "
                f"I already know '{existente['title']}: {existente['content']}'. "
                f"I did not replace it with '{conteudo}' without confirmation."),
        }

    view = _gravar_confirmada(titulo, conteudo, fonte, confianca)
    view["resultado"] = "aprendida"
    return view


def _obter_pendente(pendente_id) -> dict:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM pending_preferences WHERE id=?",
            (int(pendente_id),)).fetchone()
    finally:
        conn.close()
    if row is None:
        raise NaoEncontradoError(
            f"Proposta pendente {pendente_id} não existe / "
            f"Pending proposal {pendente_id} does not exist")
    return dict(row)


def confirmar_pendente(pendente_id) -> dict:
    """Aplica a proposta: apaga a preferência antiga do mesmo título e
    grava a nova. É uma ação explícita do utilizador, por isso não exige
    o consentimento de aprendizagem estar ligado."""
    pendente = _obter_pendente(pendente_id)
    if pendente["status"] != "pendente":
        raise ValueError(
            f"Proposta {pendente_id} já foi resolvida ({pendente['status']}) / "
            f"Proposal {pendente_id} was already resolved ({pendente['status']})")
    # Reconfere o conflito agora (pode ter mudado desde a proposta).
    antiga = next(
        (m for m in _structured_preferences()
         if _norm(m["title"]) == pendente["titulo_norm"]), None)
    if antiga is not None:
        _structured_delete(antiga["id"])
        conn = _connect()
        try:
            conn.execute("DELETE FROM preference_meta WHERE memory_id=?",
                         (antiga["id"],))
            conn.commit()
        finally:
            conn.close()
    view = _gravar_confirmada(pendente["titulo"], pendente["conteudo"],
                              pendente["fonte"], pendente["confianca"])
    conn = _connect()
    try:
        conn.execute(
            "UPDATE pending_preferences SET status='confirmada', "
            "resultado_memory_id=?, resolved_at=? WHERE id=?",
            (view["id"], time.time(), pendente["id"]))
        conn.commit()
    finally:
        conn.close()
    view["resultado"] = "confirmada"
    view["substituiu_id"] = antiga["id"] if antiga else None
    return view


def rejeitar_pendente(pendente_id) -> dict:
    pendente = _obter_pendente(pendente_id)
    if pendente["status"] != "pendente":
        raise ValueError(
            f"Proposta {pendente_id} já foi resolvida ({pendente['status']}) / "
            f"Proposal {pendente_id} was already resolved ({pendente['status']})")
    conn = _connect()
    try:
        conn.execute(
            "UPDATE pending_preferences SET status='rejeitada', resolved_at=? "
            "WHERE id=?", (time.time(), pendente["id"]))
        conn.commit()
    finally:
        conn.close()
    return _pending_view(_obter_pendente(pendente_id))


def esquecer(memory_id) -> dict:
    """Apaga mesmo a memória (linha da memória estruturada + metadados),
    para deixar de aparecer em pesquisa/contexto."""
    try:
        mid = int(memory_id)
    except (TypeError, ValueError):
        raise NaoEncontradoError(
            f"Memória {memory_id!r} não existe / Memory {memory_id!r} does not exist")
    memory = structured_memory.get(mid)
    if memory is None:
        raise NaoEncontradoError(
            f"Memória {mid} não existe / Memory {mid} does not exist")
    apagada = _structured_delete(mid)
    conn = _connect()
    try:
        conn.execute("DELETE FROM preference_meta WHERE memory_id=?", (mid,))
        conn.commit()
    finally:
        conn.close()
    return {"id": mid, "titulo": memory["title"], "apagada": apagada}


def explicar(memory_id, idioma="pt-BR") -> dict:
    """'Porque sabes isto?': fonte, data e confiança da memória."""
    try:
        mid = int(memory_id)
    except (TypeError, ValueError):
        raise NaoEncontradoError(
            f"Memória {memory_id!r} não existe / Memory {memory_id!r} does not exist")
    memory = structured_memory.get(mid)
    if memory is None:
        raise NaoEncontradoError(
            f"Memória {mid} não existe / Memory {mid} does not exist")
    meta = _meta(mid)
    view = _preference_view(memory, meta)
    data = view["criado_em"][:10] if view["criado_em"] else "?"
    if str(idioma).lower().startswith("en"):
        if meta:
            texto = (f"I know '{view['titulo']}: {view['conteudo']}' because it "
                     f"was learned from {view['fonte']} on {data}, with "
                     f"{round(view['confianca'] * 100)}% confidence.")
        else:
            texto = (f"I know '{view['titulo']}: {view['conteudo']}' because it "
                     f"was saved manually (source: {view['fonte']}) on {data}; "
                     f"it was not learned automatically, so there is no "
                     f"confidence score.")
    else:
        if meta:
            texto = (f"Sei «{view['titulo']}: {view['conteudo']}» porque foi "
                     f"aprendido de {view['fonte']} em {data}, com "
                     f"{round(view['confianca'] * 100)}% de confiança.")
        else:
            texto = (f"Sei «{view['titulo']}: {view['conteudo']}» porque foi "
                     f"gravado manualmente (fonte: {view['fonte']}) em {data}; "
                     f"não foi aprendido automaticamente, por isso não tem "
                     f"confiança registada.")
    view["explicacao"] = texto
    return view


# --------------------------------------------------------------------------
# 3) Skills: registo, validação, dry-run
# --------------------------------------------------------------------------

def _validar_definicao_skill(nome, descricao, passos, ferramentas,
                            ferramentas_permitidas) -> tuple[list, list, list]:
    """Devolve (passos_limpos, ferramentas_canonicas, permitidas|None).
    Levanta ValueError com todos os problemas encontrados."""
    erros: list[str] = []
    if not str(nome or "").strip():
        erros.append("nome é obrigatório / name is required")
    if not str(descricao or "").strip():
        erros.append("descricao é obrigatória / description is required")

    passos_limpos: list[str] = []
    if isinstance(passos, (str, bytes)) or not isinstance(passos, (list, tuple)):
        erros.append("passos deve ser uma lista de textos / "
                     "steps must be a list of strings")
    else:
        for i, passo in enumerate(passos, 1):
            texto = str(passo or "").strip()
            if not texto:
                erros.append(f"passo {i} está vazio / step {i} is empty")
            else:
                passos_limpos.append(texto)
        if not passos:
            erros.append("passos não pode estar vazio / steps must not be empty")

    ferramentas_canonicas: list[str] = []
    if isinstance(ferramentas, (str, bytes)) or not isinstance(
            ferramentas, (list, tuple)):
        erros.append("ferramentas deve ser uma lista de textos / "
                     "tools must be a list of strings")
        ferramentas = []
    permitidas = None
    mapa_permitidas: dict[str, str] = {}
    if ferramentas_permitidas is not None:
        permitidas = []
        for ferramenta in ferramentas_permitidas:
            nome_f = str(ferramenta or "").strip()
            if nome_f and _norm(nome_f) not in mapa_permitidas:
                mapa_permitidas[_norm(nome_f)] = nome_f
                permitidas.append(nome_f)
    for ferramenta in ferramentas or []:
        nome_f = str(ferramenta or "").strip()
        if not nome_f:
            erros.append("ferramenta vazia na lista / empty tool in list")
            continue
        if permitidas is not None:
            canonica = mapa_permitidas.get(_norm(nome_f))
            if canonica is None:
                erros.append(
                    f"ferramenta desconhecida: {nome_f} / unknown tool: {nome_f}")
                continue
            nome_f = canonica
        if _norm(nome_f) not in {_norm(f) for f in ferramentas_canonicas}:
            ferramentas_canonicas.append(nome_f)

    if erros:
        raise ValueError("; ".join(erros))
    return passos_limpos, ferramentas_canonicas, permitidas


def _skill_view(row: dict) -> dict:
    return {
        "id": row["id"],
        "nome": row["nome"],
        "descricao": row["descricao"],
        "passos": json.loads(row["passos_json"]),
        "ferramentas": json.loads(row["ferramentas_json"]),
        "ferramentas_permitidas": (
            json.loads(row["permitidas_json"]) if row["permitidas_json"] else None),
        "criado_em": _iso(row["created_at"]),
        "atualizado_em": _iso(row["updated_at"]),
    }


def criar_skill(nome, descricao, passos, ferramentas=(),
                ferramentas_permitidas=None) -> dict:
    """Cria uma skill. Se ``ferramentas_permitidas`` for passada, cada
    ferramenta da skill tem de constar dela (guardamos essa lista como
    retrato para validações/dry-runs futuros). Nome único sem caixa/acentos."""
    passos_limpos, ferramentas_ok, permitidas = _validar_definicao_skill(
        nome, descricao, passos, ferramentas, ferramentas_permitidas)
    nome = str(nome).strip()
    now = time.time()
    conn = _connect()
    try:
        existe = conn.execute(
            "SELECT id FROM skills WHERE nome_norm=?", (_norm(nome),)).fetchone()
        if existe is not None:
            raise SkillDuplicadaError(
                f"Já existe uma skill chamada «{nome}» / "
                f"A skill named '{nome}' already exists")
        cur = conn.execute(
            "INSERT INTO skills(nome,nome_norm,descricao,passos_json,"
            "ferramentas_json,permitidas_json,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (nome, _norm(nome), str(descricao).strip(),
             json.dumps(passos_limpos, ensure_ascii=False),
             json.dumps(ferramentas_ok, ensure_ascii=False),
             json.dumps(permitidas, ensure_ascii=False)
             if permitidas is not None else None,
             now, now))
        conn.commit()
        row = dict(conn.execute("SELECT * FROM skills WHERE id=?",
                                (cur.lastrowid,)).fetchone())
    finally:
        conn.close()
    return _skill_view(row)


def _obter_skill_row(nome_ou_id) -> dict:
    conn = _connect()
    try:
        if isinstance(nome_ou_id, int) or (
                isinstance(nome_ou_id, str) and nome_ou_id.strip().isdigit()):
            row = conn.execute("SELECT * FROM skills WHERE id=?",
                               (int(nome_ou_id),)).fetchone()
        else:
            row = conn.execute("SELECT * FROM skills WHERE nome_norm=?",
                               (_norm(nome_ou_id),)).fetchone()
    finally:
        conn.close()
    if row is None:
        raise NaoEncontradoError(
            f"Skill {nome_ou_id!r} não existe / Skill {nome_ou_id!r} does not exist")
    return dict(row)


def obter_skill(nome_ou_id) -> dict:
    return _skill_view(_obter_skill_row(nome_ou_id))


def listar_skills() -> list[dict]:
    conn = _connect()
    try:
        rows = conn.execute("SELECT * FROM skills ORDER BY nome_norm").fetchall()
        return [_skill_view(dict(r)) for r in rows]
    finally:
        conn.close()


def remover_skill(nome_ou_id) -> dict:
    skill = obter_skill(nome_ou_id)
    conn = _connect()
    try:
        conn.execute("DELETE FROM skills WHERE id=?", (skill["id"],))
        conn.commit()
    finally:
        conn.close()
    return {"id": skill["id"], "nome": skill["nome"], "removida": True}


def validar_skill(nome_ou_id, ferramentas_permitidas=None) -> dict:
    """Valida uma skill gravada. Sem lista passada, usa o retrato guardado
    na criação; sem nenhum dos dois, avisa que as ferramentas não puderam
    ser conferidas contra uma lista conhecida."""
    skill = obter_skill(nome_ou_id)
    permitidas = (ferramentas_permitidas if ferramentas_permitidas is not None
                  else skill["ferramentas_permitidas"])
    erros: list[str] = []
    avisos: list[str] = []
    try:
        _validar_definicao_skill(skill["nome"], skill["descricao"],
                                 skill["passos"], skill["ferramentas"],
                                 permitidas)
    except ValueError as exc:
        erros = [e.strip() for e in str(exc).split(";") if e.strip()]
    if permitidas is None and skill["ferramentas"]:
        avisos.append(
            "sem lista de ferramentas permitidas para conferir / "
            "no allowed-tools list to check against")
    vistos: set[str] = set()
    for passo in skill["passos"]:
        if _norm(passo) in vistos:
            avisos.append(f"passo repetido: {passo} / repeated step: {passo}")
        vistos.add(_norm(passo))
    return {"nome": skill["nome"], "valida": not erros,
            "erros": erros, "avisos": avisos}


def testar_skill(nome_ou_id_ou_definicao, ferramentas_permitidas=None) -> dict:
    """Dry-run determinístico: percorre os passos e confere ferramentas
    contra a lista permitida, sem executar nada (nenhuma ferramenta é
    chamada, nada destrutivo acontece). Aceita o nome/id de uma skill
    gravada ou um dict de definição ainda não gravada."""
    if isinstance(nome_ou_id_ou_definicao, dict):
        definicao = nome_ou_id_ou_definicao
        nome = str(definicao.get("nome") or "").strip() or "(sem nome)"
        descricao = definicao.get("descricao", "")
        passos = definicao.get("passos", [])
        ferramentas = definicao.get("ferramentas", [])
        if ferramentas_permitidas is None:
            ferramentas_permitidas = definicao.get("ferramentas_permitidas")
    else:
        skill = obter_skill(nome_ou_id_ou_definicao)
        nome, descricao = skill["nome"], skill["descricao"]
        passos, ferramentas = skill["passos"], skill["ferramentas"]
        if ferramentas_permitidas is None:
            ferramentas_permitidas = skill["ferramentas_permitidas"]

    erros: list[str] = []
    try:
        passos_ok, ferramentas_ok, _ = _validar_definicao_skill(
            nome if nome != "(sem nome)" else "", descricao, passos,
            ferramentas, ferramentas_permitidas)
    except ValueError as exc:
        erros = [e.strip() for e in str(exc).split(";") if e.strip()]
        passos_ok = [str(p).strip() for p in passos
                     if isinstance(passos, (list, tuple)) and str(p or "").strip()]
        ferramentas_ok = [str(f).strip() for f in ferramentas
                          if isinstance(ferramentas, (list, tuple))
                          and str(f or "").strip()]

    return {
        "nome": nome,
        "dry_run": True,
        "executado": False,
        "status": "ok" if not erros else "falhou",
        "erros": erros,
        "ferramentas_verificadas": ferramentas_ok,
        "passos": [
            {"ordem": i, "passo": passo,
             "verificacao": "ok" if not erros else "verificar_erros",
             "executado": False}
            for i, passo in enumerate(passos_ok, 1)
        ],
        "mensagem": (
            "Modo seco: nada foi executado, só validado. / "
            "Dry run: nothing was executed, only validated."),
    }
