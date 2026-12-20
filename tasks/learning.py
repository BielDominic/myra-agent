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
    consolidar_memoria(limiar_similaridade=..., dry_run=...)
    listar_conflitos_consolidacao() / resolver_conflito_consolidacao(id, acao)
    listar_consolidacoes() / relatorio_consolidacao(id)
    desfazer_consolidacao(id)
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
import time
import unicodedata
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

from tasks import structured_memory


class ConsentimentoNecessarioError(PermissionError):
    """aprender() foi chamado com a aprendizagem desligada."""


class NaoEncontradoError(LookupError):
    """Memória, pendente ou skill inexistente."""


class SkillDuplicadaError(ValueError):
    """Já existe uma skill com esse nome (comparação sem caixa/acentos)."""


class ConsolidacaoConflitoError(RuntimeError):
    """O estado atual já não corresponde ao retrato de uma consolidação,
    por isso desfazê-la/aplicá-la sobrescreveria alterações posteriores."""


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
        CREATE TABLE IF NOT EXISTS consolidation_runs(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            tipo TEXT NOT NULL, status TEXT NOT NULL,
            report_json TEXT NOT NULL, snapshot_json TEXT NOT NULL,
            created_at REAL NOT NULL, undone_at REAL);
        CREATE TABLE IF NOT EXISTS consolidation_conflicts(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            fingerprint TEXT NOT NULL UNIQUE,
            memory_id_a INTEGER NOT NULL, memory_id_b INTEGER NOT NULL,
            motivo TEXT NOT NULL, similaridade_titulo REAL NOT NULL,
            similaridade_conteudo REAL NOT NULL, detalhes_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pendente',
            origem_consolidacao_id INTEGER, resolucao TEXT,
            created_at REAL NOT NULL, updated_at REAL NOT NULL,
            resolved_at REAL);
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


def corrigir(memory_id, titulo, conteudo, fonte="correcao-explicita") -> dict:
    """Correção explícita do usuário substitui a memória antiga.

    Grava a nova primeiro (se falhar, a antiga fica intacta) e só depois
    apaga a antiga: nunca coexistem duas versões nem se perde a memória.
    Ação explícita dispensa o consentimento de aprendizagem automática.
    """
    titulo = str(titulo or "").strip(); conteudo = str(conteudo or "").strip()
    if not titulo or not conteudo:
        raise ValueError("titulo/conteudo obrigatórios")
    if structured_memory.get(int(memory_id)) is None:
        raise NaoEncontradoError(f"Memória {memory_id} não existe")
    nova = _gravar_confirmada(titulo, conteudo, fonte, 1.0)
    esquecer(memory_id)
    return nova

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


# --------------------------------------------------------------------------
# 4) Consolidação automática de memória (só com consentimento)
# --------------------------------------------------------------------------
# Funde duplicatas exatas/quase-duplicatas e preferências repetidas de
# TODOS os kinds da memória estruturada. Regras de segurança:
# - Sem consentimento ativo: no-op honesto (não lê para fundir, não grava,
#   nem sequer cria pendentes). Desfazer/resolver/listar são ações
#   explícitas do utilizador e funcionam mesmo com o consentimento
#   desligado depois — a reversibilidade nunca fica refém do opt-in.
# - Conflito (mesmo título, conteúdo diferente; ou títulos muito
#   semelhantes com conteúdos diferentes) NUNCA é resolvido em silêncio:
#   vira um pendente em consolidation_conflicts para decisão humana.
# - Cada execução que altera algo grava um retrato antes/depois
#   (memórias + metadados de preferência) em consolidation_runs:
#   trilha auditável e desfazer_consolidacao() restaura ids, fontes,
#   datas e confiança originais. Se o estado atual já divergir do
#   retrato "depois", desfazer recusa em vez de sobrescrever.
# - A canónica é a memória mais antiga do grupo; fontes são unidas,
#   confiança é o máximo conhecido, criado_em o mais antigo e
#   atualizado_em o mais recente. O relatório preserva cada membro.
# - Similaridade é lexical (sem acentos/caixa): SequenceMatcher +
#   Jaccard de tokens. Não há embeddings/LLM, por isso sinónimos sem
#   semelhança lexical (ex.: "Idioma"/"Língua") não são fundidos.
# - Agrupamento por ligação completa (cada membro tem de ser duplicata
#   de todos os outros) para uma cadeia A~B~C não fundir A com C em
#   conflito. Custo O(n²) por kind: pensado para a memória local.

_LIMIAR_PADRAO = 0.85


def _similaridade(a: str, b: str) -> float:
    a, b = _norm(a), _norm(b)
    if a == b:
        return 1.0
    if not a or not b:
        return 0.0
    tokens_a, tokens_b = set(a.split()), set(b.split())
    jaccard = len(tokens_a & tokens_b) / len(tokens_a | tokens_b)
    return max(SequenceMatcher(None, a, b, autojunk=False).ratio(), jaccard)


def _classificar_par(a: dict, b: dict, limiar: float):
    """('duplicata'|'conflito'|None, motivo, sim_titulo, sim_conteudo)."""
    if a["kind"] != b["kind"]:
        return None, None, 0.0, 0.0
    sim_t = _similaridade(a["title"], b["title"])
    sim_c = _similaridade(a["content"], b["content"])
    titulo_igual = _norm(a["title"]) == _norm(b["title"])
    conteudo_igual = _norm(a["content"]) == _norm(b["content"])
    if titulo_igual and conteudo_igual:
        return "duplicata", "duplicata_exata", sim_t, sim_c
    if sim_t >= limiar and sim_c >= limiar:
        return "duplicata", "quase_duplicata", sim_t, sim_c
    if a["kind"] == "preferencia" and conteudo_igual:
        tokens_a = set(_norm(a["title"]).split())
        tokens_b = set(_norm(b["title"]).split())
        if tokens_a and tokens_b and (tokens_a <= tokens_b
                                      or tokens_b <= tokens_a):
            return "duplicata", "preferencia_repetida", sim_t, sim_c
    if titulo_igual or sim_t >= max(limiar, 0.90):
        return "conflito", "mesmo_titulo_conteudo_diferente", sim_t, sim_c
    return None, None, sim_t, sim_c


def _todas_memorias() -> list[dict]:
    path = structured_memory._path()
    if not path.exists():
        return []
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM memories ORDER BY created_at, id")]
    except sqlite3.OperationalError:
        return []
    finally:
        conn.close()


def _todos_metas() -> dict[int, dict]:
    conn = _connect()
    try:
        return {r["memory_id"]: dict(r) for r in conn.execute(
            "SELECT * FROM preference_meta")}
    finally:
        conn.close()


def _membro_view(memory: dict, meta: dict | None) -> dict:
    return {
        "id": memory["id"], "kind": memory["kind"],
        "titulo": memory["title"], "conteudo": memory["content"],
        "fonte": meta["fonte"] if meta else memory["source"],
        "confianca": meta["confianca"] if meta else None,
        "criado_em": _iso(memory["created_at"]),
        "atualizado_em": _iso(memory["updated_at"]),
    }


def _connect_both() -> sqlite3.Connection:
    """Conexão de aprendizagem com a memória estruturada anexada, para
    aplicar/desfazer numa só transação sobre as duas bases."""
    conn = _connect()
    path = structured_memory._path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn.execute("ATTACH DATABASE ? AS structured", (str(path),))
    conn.execute(
        "CREATE TABLE IF NOT EXISTS structured.memories("
        "id INTEGER PRIMARY KEY AUTOINCREMENT,kind TEXT NOT NULL,"
        "title TEXT NOT NULL,content TEXT NOT NULL,source TEXT NOT NULL,"
        "created_at REAL NOT NULL,updated_at REAL NOT NULL)")
    return conn


def _fechar_both(conn: sqlite3.Connection) -> None:
    try:
        conn.execute("DETACH DATABASE structured")
    except sqlite3.Error:
        pass
    conn.close()


def _snapshot(memories: list[dict], metas: dict[int, dict]) -> dict:
    ids = [m["id"] for m in memories]
    return {
        "memorias": memories,
        "metas": [metas[i] for i in ids if i in metas],
    }


def _estado_atual(conn, ids: list[int]) -> dict:
    if not ids:
        return {"memorias": [], "metas": []}
    marks = ",".join("?" * len(ids))
    memories = [dict(r) for r in conn.execute(
        f"SELECT * FROM structured.memories WHERE id IN ({marks}) "
        "ORDER BY id", ids)]
    metas = [dict(r) for r in conn.execute(
        f"SELECT * FROM preference_meta WHERE memory_id IN ({marks}) "
        "ORDER BY memory_id", ids)]
    return {"memorias": memories, "metas": metas}


def _canonica_e_depois(grupo: list[dict], metas: dict[int, dict]):
    """(canónica_antes, canónica_depois, meta_depois|None, fontes)."""
    canonica = grupo[0]  # grupo ordenado por created_at, id: a mais antiga
    fontes: list[str] = []
    for m in grupo:
        fonte = metas[m["id"]]["fonte"] if m["id"] in metas else m["source"]
        for parte in str(fonte).split(";"):
            parte = parte.strip()
            if parte and parte not in fontes:
                fontes.append(parte)
    depois = dict(canonica)
    depois["source"] = "; ".join(fontes)
    depois["created_at"] = min(m["created_at"] for m in grupo)
    depois["updated_at"] = max(m["updated_at"] for m in grupo)
    meta_depois = None
    metas_grupo = [metas[m["id"]] for m in grupo if m["id"] in metas]
    if metas_grupo:
        meta_depois = {
            "memory_id": canonica["id"],
            "titulo_norm": _norm(canonica["title"]),
            "fonte": "; ".join(fontes),
            "confianca": max(m["confianca"] for m in metas_grupo),
            "created_at": min([m["created_at"] for m in metas_grupo]
                              + [depois["created_at"]]),
            "updated_at": max([m["updated_at"] for m in metas_grupo]
                              + [depois["updated_at"]]),
        }
    return canonica, depois, meta_depois, fontes


def _plano_consolidacao(limiar: float) -> dict:
    memories = _todas_memorias()
    metas = _todos_metas()
    pares: dict[tuple[int, int], tuple] = {}
    for i, a in enumerate(memories):
        for b in memories[i + 1:]:
            pares[(a["id"], b["id"])] = _classificar_par(a, b, limiar)

    def par(a_id, b_id):
        return pares[(a_id, b_id)] if a_id < b_id else pares[(b_id, a_id)]

    # Ligação completa: só entra no grupo quem é duplicata de todos.
    grupos: list[list[dict]] = []
    for memory in memories:
        for grupo in grupos:
            if all(par(memory["id"], m["id"])[0] == "duplicata"
                   for m in grupo):
                grupo.append(memory)
                break
        else:
            grupos.append([memory])
    grupos = [g for g in grupos if len(g) > 1]
    representante = {}
    for grupo in grupos:
        for m in grupo:
            representante[m["id"]] = grupo[0]["id"]
    por_id = {m["id"]: m for m in memories}

    conflitos: dict[tuple[int, int], dict] = {}
    for (a_id, b_id), (tipo, motivo, sim_t, sim_c) in pares.items():
        if tipo != "conflito":
            continue
        rep_a = representante.get(a_id, a_id)
        rep_b = representante.get(b_id, b_id)
        if rep_a == rep_b:
            continue
        chave = (min(rep_a, rep_b), max(rep_a, rep_b))
        if chave in conflitos:
            continue
        a, b = por_id[chave[0]], por_id[chave[1]]
        # Recalcula sobre as representantes (as que ficam vivas).
        _, _, sim_t, sim_c = _classificar_par(a, b, limiar)
        conflitos[chave] = {
            "memoria_a": _membro_view(a, metas.get(a["id"])),
            "memoria_b": _membro_view(b, metas.get(b["id"])),
            "motivo": motivo,
            "similaridade_titulo": round(sim_t, 4),
            "similaridade_conteudo": round(sim_c, 4),
            "_a": a, "_b": b,
        }
    return {"memorias": memories, "metas": metas, "grupos": grupos,
            "conflitos": list(conflitos.values()), "pares": pares}


def _fingerprint_conflito(a: dict, b: dict) -> str:
    base = "|".join([a["kind"], str(a["id"]), str(b["id"]),
                     _norm(a["title"]), _norm(a["content"]),
                     _norm(b["title"]), _norm(b["content"])])
    return hashlib.sha256(base.encode("utf-8")).hexdigest()


def _conflito_view(row: dict) -> dict:
    detalhes = json.loads(row["detalhes_json"])
    return {
        "conflito_id": row["id"],
        "status": row["status"],
        "motivo": row["motivo"],
        "similaridade_titulo": row["similaridade_titulo"],
        "similaridade_conteudo": row["similaridade_conteudo"],
        "memoria_a": detalhes["memoria_a"],
        "memoria_b": detalhes["memoria_b"],
        "origem_consolidacao_id": row["origem_consolidacao_id"],
        "resolucao": row["resolucao"],
        "criado_em": _iso(row["created_at"]),
        "atualizado_em": _iso(row["updated_at"]),
        "resolvido_em": _iso(row["resolved_at"]),
    }


def listar_conflitos_consolidacao(apenas_pendentes: bool = True) -> list[dict]:
    conn = _connect()
    try:
        sql = "SELECT * FROM consolidation_conflicts"
        if apenas_pendentes:
            sql += " WHERE status='pendente'"
        rows = conn.execute(sql + " ORDER BY id").fetchall()
        return [_conflito_view(dict(r)) for r in rows]
    finally:
        conn.close()


def _grupo_report(grupo, metas, pares) -> dict:
    canonica, depois, meta_depois, fontes = _canonica_e_depois(grupo, metas)
    motivos = set()
    sim_min = 1.0
    for i, a in enumerate(grupo):
        for b in grupo[i + 1:]:
            chave = (a["id"], b["id"]) if a["id"] < b["id"] else (b["id"], a["id"])
            _, motivo, _, sim_c = pares[chave]
            motivos.add(motivo)
            sim_min = min(sim_min, sim_c)
    return {
        "canonica_id": canonica["id"],
        "kind": canonica["kind"],
        "titulo": canonica["title"],
        "conteudo": canonica["content"],
        "removidas_ids": [m["id"] for m in grupo[1:]],
        "motivo": (next(iter(motivos)) if len(motivos) == 1
                   else "quase_duplicata"),
        "similaridade_minima_conteudo": round(sim_min, 4),
        "fontes_preservadas": fontes,
        "confianca_resultante": meta_depois["confianca"] if meta_depois else None,
        "criado_em": _iso(depois["created_at"]),
        "atualizado_em": _iso(depois["updated_at"]),
        "membros": [_membro_view(m, metas.get(m["id"])) for m in grupo],
    }


def consolidar_memoria(limiar_similaridade: float = _LIMIAR_PADRAO,
                       dry_run: bool = False) -> dict:
    """Consolida duplicatas/quase-duplicatas, só com consentimento ativo.

    Sem consentimento: devolve status='sem_consentimento' sem tocar em
    nada (no-op honesto, também em dry_run). Com consentimento e
    dry_run=True: só o relatório do que faria, sem gravar. Conflitos
    viram pendentes (listar_conflitos_consolidacao), nunca fundidos.
    Idempotente: repetir sem alterações novas devolve
    status='sem_alteracoes' e não duplica pendentes. Se alterou algo,
    o relatório traz consolidacao_id para desfazer_consolidacao().
    """
    if isinstance(limiar_similaridade, bool) or not isinstance(
            limiar_similaridade, (int, float)) \
            or not math.isfinite(float(limiar_similaridade)) \
            or not 0.5 <= float(limiar_similaridade) <= 1.0:
        raise ValueError(
            "limiar_similaridade deve estar entre 0.5 e 1.0 / "
            "similarity threshold must be between 0.5 and 1.0")
    limiar = float(limiar_similaridade)
    base = {"executado": False, "dry_run": bool(dry_run),
            "consentimento": consentimento(), "consolidacao_id": None,
            "limiar_similaridade": limiar, "analisadas": 0,
            "grupos_consolidados": 0, "memorias_removidas": 0,
            "memorias_restantes": None, "criado_em": None,
            "grupos": [], "conflitos": [], "conflitos_novos": 0,
            "conflitos_existentes": 0}
    if not base["consentimento"]:
        base.update(status="sem_consentimento", mensagem=(
            "Consolidação desligada: consentimento de aprendizagem "
            "inativo, nada foi analisado nem alterado. / Consolidation "
            "is off: learning consent is inactive, nothing was "
            "analyzed or changed."))
        return base

    plano = _plano_consolidacao(limiar)
    memories, metas = plano["memorias"], plano["metas"]
    grupos_report = [_grupo_report(g, metas, plano["pares"])
                     for g in plano["grupos"]]
    removidas = sum(len(g) - 1 for g in plano["grupos"])
    base.update(analisadas=len(memories), grupos=grupos_report,
                grupos_consolidados=len(grupos_report),
                memorias_removidas=removidas,
                memorias_restantes=len(memories) - removidas)

    if dry_run:
        base.update(status="simulacao", conflitos=[
            {k: v for k, v in c.items() if not k.startswith("_")}
            | {"conflito_id": None, "status": "pendente_simulado"}
            for c in plano["conflitos"]],
            mensagem=("Simulação: nada foi gravado. / "
                      "Dry run: nothing was written."))
        return base

    # Retrato antes/depois de tudo o que a fusão toca.
    afetadas = [m for g in plano["grupos"] for m in g]
    antes = _snapshot(sorted(afetadas, key=lambda m: m["id"]), metas)
    depois_memorias, depois_metas = [], []
    for grupo in plano["grupos"]:
        _, depois, meta_depois, _ = _canonica_e_depois(grupo, metas)
        depois_memorias.append(depois)
        if meta_depois:
            depois_metas.append(meta_depois)
    snapshot = {"antes": antes,
                "depois": {"memorias": sorted(
                    depois_memorias, key=lambda m: m["id"]),
                    "metas": sorted(depois_metas,
                                    key=lambda m: m["memory_id"])},
                "conflitos_criados_ids": [],
                "conflito_resolvido_id": None}

    now = time.time()
    conn = _connect_both()
    try:
        conn.execute("BEGIN IMMEDIATE")
        # Revalida: se algo mudou desde o plano, aborta sem tocar.
        atual = _estado_atual(conn, [m["id"] for m in afetadas])
        if atual != {"memorias": antes["memorias"],
                     "metas": sorted(antes["metas"],
                                     key=lambda m: m["memory_id"])}:
            raise ConsolidacaoConflitoError(
                "A memória mudou durante a consolidação; nada foi "
                "aplicado. / Memory changed during consolidation; "
                "nothing was applied.")

        conflitos_report, novos, existentes = [], 0, 0
        pendentes_conflitos = []
        for conflito in plano["conflitos"]:
            a, b = conflito["_a"], conflito["_b"]
            fingerprint = _fingerprint_conflito(a, b)
            row = conn.execute(
                "SELECT * FROM consolidation_conflicts WHERE fingerprint=?",
                (fingerprint,)).fetchone()
            pendentes_conflitos.append((conflito, fingerprint,
                                        dict(row) if row else None))
            if row is None or row["status"] == "retirado":
                novos += 1
            else:
                existentes += 1

        if not plano["grupos"] and novos == 0:
            conn.rollback()
            base.update(status="sem_alteracoes",
                        conflitos_existentes=existentes,
                        conflitos=[_conflito_view(r) for _, _, r
                                   in pendentes_conflitos if r],
                        mensagem=("Nada para consolidar. / "
                                  "Nothing to consolidate."))
            return base

        cur = conn.execute(
            "INSERT INTO consolidation_runs(tipo,status,report_json,"
            "snapshot_json,created_at) VALUES('automatica','aplicada',"
            "'{}',?,?)", (json.dumps(snapshot, ensure_ascii=False), now))
        run_id = cur.lastrowid

        for grupo in plano["grupos"]:
            canonica, depois, meta_depois, _ = _canonica_e_depois(grupo, metas)
            conn.execute(
                "UPDATE structured.memories SET source=?, created_at=?, "
                "updated_at=? WHERE id=?",
                (depois["source"], depois["created_at"],
                 depois["updated_at"], canonica["id"]))
            for m in grupo[1:]:
                conn.execute("DELETE FROM structured.memories WHERE id=?",
                             (m["id"],))
                conn.execute("DELETE FROM preference_meta WHERE memory_id=?",
                             (m["id"],))
            if meta_depois:
                conn.execute(
                    "INSERT INTO preference_meta(memory_id,titulo_norm,"
                    "fonte,confianca,created_at,updated_at) "
                    "VALUES(?,?,?,?,?,?) ON CONFLICT(memory_id) DO UPDATE "
                    "SET titulo_norm=excluded.titulo_norm, "
                    "fonte=excluded.fonte, confianca=excluded.confianca, "
                    "created_at=excluded.created_at, "
                    "updated_at=excluded.updated_at",
                    (meta_depois["memory_id"], meta_depois["titulo_norm"],
                     meta_depois["fonte"], meta_depois["confianca"],
                     meta_depois["created_at"], meta_depois["updated_at"]))

        for conflito, fingerprint, row in pendentes_conflitos:
            a, b = conflito["_a"], conflito["_b"]
            detalhes = {"memoria_a": conflito["memoria_a"],
                        "memoria_b": conflito["memoria_b"]}
            if row is None:
                # Pendente antigo do mesmo par com conteúdo já mudado
                # fica obsoleto em vez de enganar quem decide.
                conn.execute(
                    "UPDATE consolidation_conflicts SET status='obsoleto',"
                    "updated_at=? WHERE status='pendente' AND "
                    "memory_id_a=? AND memory_id_b=?",
                    (now, a["id"], b["id"]))
                cur = conn.execute(
                    "INSERT INTO consolidation_conflicts(fingerprint,"
                    "memory_id_a,memory_id_b,motivo,similaridade_titulo,"
                    "similaridade_conteudo,detalhes_json,status,"
                    "origem_consolidacao_id,created_at,updated_at) "
                    "VALUES(?,?,?,?,?,?,?,'pendente',?,?,?)",
                    (fingerprint, a["id"], b["id"], conflito["motivo"],
                     conflito["similaridade_titulo"],
                     conflito["similaridade_conteudo"],
                     json.dumps(detalhes, ensure_ascii=False),
                     run_id, now, now))
                conflito_id = cur.lastrowid
                snapshot["conflitos_criados_ids"].append(conflito_id)
            elif row["status"] == "retirado":
                conn.execute(
                    "UPDATE consolidation_conflicts SET status='pendente',"
                    "origem_consolidacao_id=?, resolucao=NULL, "
                    "resolved_at=NULL, updated_at=? WHERE id=?",
                    (run_id, now, row["id"]))
                conflito_id = row["id"]
                snapshot["conflitos_criados_ids"].append(conflito_id)
            else:
                conflito_id = row["id"]  # pendente ou já resolvido: respeita
            conflitos_report.append(_conflito_view(dict(conn.execute(
                "SELECT * FROM consolidation_conflicts WHERE id=?",
                (conflito_id,)).fetchone())))

        base.update(status="aplicada", executado=True,
                    consolidacao_id=run_id, conflitos=conflitos_report,
                    conflitos_novos=novos, conflitos_existentes=existentes,
                    criado_em=_iso(now),
                    mensagem=(
                        f"Consolidei {len(grupos_report)} grupo(s), "
                        f"removi {removidas} duplicata(s) e deixei "
                        f"{novos} conflito(s) novo(s) pendente(s) de "
                        f"decisão. / Consolidated {len(grupos_report)} "
                        f"group(s), removed {removidas} duplicate(s) and "
                        f"left {novos} new conflict(s) pending a decision."))
        conn.execute(
            "UPDATE consolidation_runs SET report_json=?, snapshot_json=? "
            "WHERE id=?",
            (json.dumps(base, ensure_ascii=False),
             json.dumps(snapshot, ensure_ascii=False), run_id))
        conn.commit()
        return base
    except BaseException:
        conn.rollback()
        raise
    finally:
        _fechar_both(conn)


def _obter_run(consolidacao_id) -> dict:
    try:
        rid = int(consolidacao_id)
    except (TypeError, ValueError):
        raise NaoEncontradoError(
            f"Consolidação {consolidacao_id!r} não existe / "
            f"Consolidation {consolidacao_id!r} does not exist")
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM consolidation_runs WHERE id=?",
                           (rid,)).fetchone()
    finally:
        conn.close()
    if row is None:
        raise NaoEncontradoError(
            f"Consolidação {rid} não existe / Consolidation {rid} "
            "does not exist")
    return dict(row)


def relatorio_consolidacao(consolidacao_id) -> dict:
    """Relatório auditável gravado de uma execução (ou resolução)."""
    run = _obter_run(consolidacao_id)
    report = json.loads(run["report_json"])
    report.update(consolidacao_id=run["id"], tipo=run["tipo"],
                  estado=run["status"], criado_em=_iso(run["created_at"]),
                  desfeita_em=_iso(run["undone_at"]))
    return report


def listar_consolidacoes(limit: int = 20) -> list[dict]:
    limit = max(1, min(int(limit), 100))
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM consolidation_runs ORDER BY id DESC LIMIT ?",
            (limit,)).fetchall()
    finally:
        conn.close()
    resultado = []
    for row in rows:
        report = json.loads(row["report_json"])
        resultado.append({
            "consolidacao_id": row["id"], "tipo": row["tipo"],
            "estado": row["status"],
            "grupos_consolidados": report.get("grupos_consolidados", 0),
            "memorias_removidas": report.get("memorias_removidas", 0),
            "conflitos_novos": report.get("conflitos_novos", 0),
            "criado_em": _iso(row["created_at"]),
            "desfeita_em": _iso(row["undone_at"]),
        })
    return resultado


def desfazer_consolidacao(consolidacao_id) -> dict:
    """Restaura o retrato anterior (ids/fontes/datas/confiança) e retira
    os pendentes de conflito criados por essa execução. Recusa se o
    estado atual já divergiu do retrato posterior. Idempotente."""
    run = _obter_run(consolidacao_id)
    if run["status"] == "desfeita":
        return {"consolidacao_id": run["id"], "status": "ja_desfeita",
                "executado": False,
                "mensagem": ("Esta consolidação já tinha sido desfeita. / "
                             "This consolidation was already undone.")}
    snapshot = json.loads(run["snapshot_json"])
    antes, depois = snapshot["antes"], snapshot["depois"]
    ids = sorted({m["id"] for m in antes["memorias"]}
                 | {m["id"] for m in depois["memorias"]})
    now = time.time()
    conn = _connect_both()
    try:
        conn.execute("BEGIN IMMEDIATE")
        atual = _estado_atual(conn, ids)
        esperado = {"memorias": sorted(depois["memorias"],
                                       key=lambda m: m["id"]),
                    "metas": sorted(depois["metas"],
                                    key=lambda m: m["memory_id"])}
        if atual != esperado:
            raise ConsolidacaoConflitoError(
                "A memória afetada mudou desde a consolidação; desfazer "
                "sobrescreveria alterações posteriores, por isso não "
                "desfiz nada. / Affected memory changed since the "
                "consolidation; undoing would overwrite later changes, "
                "so nothing was undone.")
        marks = ",".join("?" * len(ids)) if ids else "NULL"
        if ids:
            conn.execute(
                f"DELETE FROM structured.memories WHERE id IN ({marks})", ids)
            conn.execute(
                f"DELETE FROM preference_meta WHERE memory_id IN ({marks})",
                ids)
        for m in antes["memorias"]:
            conn.execute(
                "INSERT INTO structured.memories(id,kind,title,content,"
                "source,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                (m["id"], m["kind"], m["title"], m["content"], m["source"],
                 m["created_at"], m["updated_at"]))
        for meta in antes["metas"]:
            conn.execute(
                "INSERT INTO preference_meta(memory_id,titulo_norm,fonte,"
                "confianca,created_at,updated_at) VALUES(?,?,?,?,?,?)",
                (meta["memory_id"], meta["titulo_norm"], meta["fonte"],
                 meta["confianca"], meta["created_at"], meta["updated_at"]))
        for conflito_id in snapshot.get("conflitos_criados_ids", []):
            conn.execute(
                "UPDATE consolidation_conflicts SET status='retirado',"
                "updated_at=? WHERE id=? AND status='pendente'",
                (now, conflito_id))
        if snapshot.get("conflito_resolvido_id"):
            conn.execute(
                "UPDATE consolidation_conflicts SET status='pendente',"
                "resolucao=NULL, resolved_at=NULL, updated_at=? WHERE id=?",
                (now, snapshot["conflito_resolvido_id"]))
        conn.execute(
            "UPDATE consolidation_runs SET status='desfeita', undone_at=? "
            "WHERE id=?", (now, run["id"]))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        _fechar_both(conn)
    return {"consolidacao_id": run["id"], "status": "desfeita",
            "executado": True,
            "memorias_restauradas": len(antes["memorias"]),
            "desfeita_em": _iso(now),
            "mensagem": ("Consolidação desfeita: memória restaurada como "
                         "estava. / Consolidation undone: memory restored "
                         "as it was.")}


def resolver_conflito_consolidacao(conflito_id, acao: str) -> dict:
    """Decisão humana sobre um conflito pendente: 'manter_ambos',
    'manter_a' ou 'manter_b'. Também fica registada como consolidação
    desfazível. É ação explícita: não exige consentimento ativo."""
    if acao not in ("manter_ambos", "manter_a", "manter_b"):
        raise ValueError(
            "acao deve ser manter_ambos, manter_a ou manter_b / action "
            "must be manter_ambos, manter_a or manter_b")
    try:
        cid = int(conflito_id)
    except (TypeError, ValueError):
        raise NaoEncontradoError(
            f"Conflito {conflito_id!r} não existe / Conflict "
            f"{conflito_id!r} does not exist")
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM consolidation_conflicts WHERE id=?",
            (cid,)).fetchone()
    finally:
        conn.close()
    if row is None:
        raise NaoEncontradoError(
            f"Conflito {cid} não existe / Conflict {cid} does not exist")
    row = dict(row)
    if row["status"] != "pendente":
        raise ValueError(
            f"Conflito {cid} já foi resolvido ({row['status']}) / "
            f"Conflict {cid} was already resolved ({row['status']})")
    memories = {m["id"]: m for m in _todas_memorias()}
    metas = _todos_metas()
    a = memories.get(row["memory_id_a"])
    b = memories.get(row["memory_id_b"])
    if a is None or b is None:
        conn = _connect()
        try:
            conn.execute(
                "UPDATE consolidation_conflicts SET status='obsoleto',"
                "updated_at=? WHERE id=?", (time.time(), cid))
            conn.commit()
        finally:
            conn.close()
        raise NaoEncontradoError(
            f"Uma das memórias do conflito {cid} já não existe; marquei "
            f"o conflito como obsoleto. / One memory in conflict {cid} "
            "no longer exists; the conflict was marked obsolete.")
    manter = {"manter_ambos": [a, b], "manter_a": [a], "manter_b": [b]}[acao]
    remover = [m for m in (a, b) if m not in manter]
    antes = _snapshot(sorted([a, b], key=lambda m: m["id"]), metas)
    depois = _snapshot(sorted(manter, key=lambda m: m["id"]), metas)
    snapshot = {"antes": antes, "depois": depois,
                "conflitos_criados_ids": [],
                "conflito_resolvido_id": cid}
    now = time.time()
    report = {
        "status": "aplicada", "executado": True, "dry_run": False,
        "consentimento": consentimento(), "analisadas": 2,
        "grupos_consolidados": 1 if remover else 0,
        "memorias_removidas": len(remover),
        "grupos": ([{"canonica_id": manter[0]["id"],
                     "kind": manter[0]["kind"],
                     "titulo": manter[0]["title"],
                     "conteudo": manter[0]["content"],
                     "removidas_ids": [m["id"] for m in remover],
                     "motivo": "resolucao_manual_conflito",
                     "fontes_preservadas": [
                         _membro_view(m, metas.get(m["id"]))["fonte"]
                         for m in (a, b)],
                     "membros": [_membro_view(m, metas.get(m["id"]))
                                 for m in (a, b)]}] if remover else []),
        "conflitos": [], "conflitos_novos": 0, "conflitos_existentes": 0,
        "conflito_id": cid, "acao": acao,
        "mensagem": (f"Conflito resolvido: {acao}. / "
                     f"Conflict resolved: {acao}."),
    }
    conn = _connect_both()
    try:
        conn.execute("BEGIN IMMEDIATE")
        atual = _estado_atual(conn, [a["id"], b["id"]])
        if atual != {"memorias": antes["memorias"],
                     "metas": sorted(antes["metas"],
                                     key=lambda m: m["memory_id"])}:
            raise ConsolidacaoConflitoError(
                "A memória do conflito mudou; nada foi resolvido. / "
                "Conflict memory changed; nothing was resolved.")
        cur = conn.execute(
            "INSERT INTO consolidation_runs(tipo,status,report_json,"
            "snapshot_json,created_at) VALUES('resolucao_conflito',"
            "'aplicada','{}',?,?)",
            (json.dumps(snapshot, ensure_ascii=False), now))
        run_id = cur.lastrowid
        for m in remover:
            conn.execute("DELETE FROM structured.memories WHERE id=?",
                         (m["id"],))
            conn.execute("DELETE FROM preference_meta WHERE memory_id=?",
                         (m["id"],))
        conn.execute(
            "UPDATE consolidation_conflicts SET status='resolvido',"
            "resolucao=?, resolved_at=?, updated_at=? WHERE id=?",
            (acao, now, now, cid))
        report["consolidacao_id"] = run_id
        report["criado_em"] = _iso(now)
        conn.execute(
            "UPDATE consolidation_runs SET report_json=? WHERE id=?",
            (json.dumps(report, ensure_ascii=False), run_id))
        conn.commit()
        return report
    except BaseException:
        conn.rollback()
        raise
    finally:
        _fechar_both(conn)
