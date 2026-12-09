# -*- coding: utf-8 -*-
"""Objetivos persistentes de longo prazo (autonomia multi-dia).

Um objetivo sobrevive a reinícios: fica em SQLite na pasta de dados do
usuário (mesmo padrão de tasks/structured_memory.py), com checkpoints de
progresso com evidência, bloqueios com motivo, prazo opcional e vínculo
com task_ids já existentes (ex.: tasks do tasks/task_store.py — aqui só
se guarda o id, sem validar existência noutro banco; quem integra decide).

Regras que este módulo garante, sem rede nem LLM:
- estados: ativo / pausado / concluido / cancelado, com transições válidas;
- checkpoint exige evidência textual e percentual entre 0 e 100;
- concluir exige evidência: ou um checkpoint final a 100%, ou evidência
  textual na conclusão (que fica registada como checkpoint final a 100%);
- bloquear exige motivo; o histórico de bloqueios fica guardado;
- relatório de progresso determinístico em pt-BR/en (relógio injetável
  via ``agora`` para testes e simulação de vários dias).

O banco pode ser redirecionado por MYRA_GOALS_DB (usado nos testes).
"""
from __future__ import annotations

import json
import math
import os
import sqlite3
import threading
import time
from datetime import datetime, time as _hora
from pathlib import Path

ESTADO_ATIVO = "ativo"
ESTADO_PAUSADO = "pausado"
ESTADO_CONCLUIDO = "concluido"
ESTADO_CANCELADO = "cancelado"
ESTADOS = (ESTADO_ATIVO, ESTADO_PAUSADO, ESTADO_CONCLUIDO, ESTADO_CANCELADO)
ESTADOS_FINAIS = (ESTADO_CONCLUIDO, ESTADO_CANCELADO)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS goals (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo              TEXT NOT NULL,
    descricao           TEXT NOT NULL DEFAULT '',
    criterios_sucesso   TEXT NOT NULL DEFAULT '[]',
    estado              TEXT NOT NULL DEFAULT 'ativo',
    prazo               REAL,
    progresso_atual     REAL NOT NULL DEFAULT 0,
    bloqueado           INTEGER NOT NULL DEFAULT 0,
    bloqueio_motivo     TEXT,
    bloqueado_em        REAL,
    motivo_encerramento TEXT,
    evidencia_conclusao TEXT,
    criado_em           REAL NOT NULL,
    atualizado_em       REAL NOT NULL,
    concluido_em        REAL,
    cancelado_em        REAL
);
CREATE TABLE IF NOT EXISTS goal_checkpoints (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_id       INTEGER NOT NULL REFERENCES goals(id),
    progresso     REAL NOT NULL,
    evidencia     TEXT NOT NULL,
    proximo_passo TEXT NOT NULL DEFAULT '',
    criado_em     REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS goal_tasks (
    goal_id      INTEGER NOT NULL REFERENCES goals(id),
    task_id      TEXT NOT NULL,
    vinculado_em REAL NOT NULL,
    PRIMARY KEY (goal_id, task_id)
);
CREATE TABLE IF NOT EXISTS goal_blocks (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    goal_id        INTEGER NOT NULL REFERENCES goals(id),
    motivo         TEXT NOT NULL,
    bloqueado_em   REAL NOT NULL,
    desbloqueado_em REAL
);
CREATE INDEX IF NOT EXISTS idx_goals_estado ON goals (estado);
CREATE INDEX IF NOT EXISTS idx_checkpoints_goal ON goal_checkpoints (goal_id);
CREATE INDEX IF NOT EXISTS idx_blocks_goal ON goal_blocks (goal_id);
"""

_lock = threading.RLock()
_initialized_paths: set[str] = set()


class ObjetivoNaoEncontrado(ValueError):
    """goal_id válido em formato, mas sem objetivo correspondente."""


class TransicaoInvalida(ValueError):
    """Mudança de estado/bloqueio não permitida a partir do estado atual."""


# ---------------------------------------------------------------
# Conexão (padrão de tasks/structured_memory.py)
# ---------------------------------------------------------------

def _path() -> Path:
    configured = os.environ.get("MYRA_GOALS_DB", "").strip()
    if configured:
        return Path(configured).expanduser()
    base = os.environ.get("LOCALAPPDATA", "").strip()
    return (Path(base) / "Myra" if base
            else Path.home() / ".local" / "share" / "myra") / "goals.sqlite3"


def db_path() -> str:
    """Caminho do banco em uso (útil para diagnóstico e testes)."""
    return str(_path())


def _connect() -> sqlite3.Connection:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 10000")
    conn.execute("PRAGMA foreign_keys = ON")
    caminho = str(path)
    if caminho not in _initialized_paths:
        with _lock:
            if caminho not in _initialized_paths:
                conn.executescript(_SCHEMA)
                conn.commit()
                _initialized_paths.add(caminho)
    return conn


# ---------------------------------------------------------------
# Validação de entrada
# ---------------------------------------------------------------

def _agora(agora) -> float:
    if agora is None:
        return time.time()
    if isinstance(agora, bool) or not isinstance(agora, (int, float)):
        raise ValueError("agora deve ser timestamp numérico")
    valor = float(agora)
    if not math.isfinite(valor) or valor <= 0:
        raise ValueError("agora deve ser timestamp positivo")
    return valor


def _texto(valor, campo, *, obrigatorio=False, maximo=4000) -> str:
    if valor is None:
        texto = ""
    elif isinstance(valor, str):
        texto = valor.strip()
    else:
        raise ValueError(f"{campo} deve ser texto")
    if obrigatorio and not texto:
        raise ValueError(f"{campo} é obrigatório")
    if len(texto) > maximo:
        raise ValueError(f"{campo} excede {maximo} caracteres")
    return texto


def _goal_id(valor) -> int:
    if isinstance(valor, bool):
        raise ValueError("goal_id inválido")
    try:
        numero = int(valor)
    except (TypeError, ValueError):
        raise ValueError("goal_id inválido") from None
    if isinstance(valor, float) and not valor.is_integer():
        raise ValueError("goal_id inválido")
    if numero <= 0:
        raise ValueError("goal_id inválido")
    return numero


def _progresso(valor) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValueError("progresso deve ser número entre 0 e 100")
    numero = float(valor)
    if not math.isfinite(numero) or not 0 <= numero <= 100:
        raise ValueError("progresso deve estar entre 0 e 100")
    return numero


def _criterios(valor) -> list[str]:
    if valor is None:
        return []
    if isinstance(valor, str):
        valor = [valor] if valor.strip() else []
    if not isinstance(valor, (list, tuple)):
        raise ValueError("criterios_sucesso deve ser lista de textos")
    if len(valor) > 50:
        raise ValueError("criterios_sucesso aceita no máximo 50 itens")
    return [_texto(item, "critério de sucesso", obrigatorio=True, maximo=500)
            for item in valor]


def _task_ids(valor) -> list[str]:
    if valor is None:
        return []
    if isinstance(valor, str):
        valor = [valor]
    if not isinstance(valor, (list, tuple)):
        raise ValueError("task_ids deve ser lista de textos")
    resultado: list[str] = []
    for item in valor:
        task_id = _texto(item, "task_id", obrigatorio=True, maximo=200)
        if task_id not in resultado:
            resultado.append(task_id)
    return resultado


def _prazo(valor) -> float | None:
    """Aceita timestamp, data ISO (fim do dia local) ou datetime ISO."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    if isinstance(valor, bool):
        raise ValueError("prazo inválido")
    if isinstance(valor, (int, float)):
        numero = float(valor)
        if not math.isfinite(numero) or numero <= 0:
            raise ValueError("prazo inválido")
        return numero
    if isinstance(valor, str):
        texto = valor.strip()
        try:
            if len(texto) == 10:  # só a data: prazo até ao fim desse dia
                dia = datetime.fromisoformat(texto).date()
                momento = datetime.combine(dia, _hora(23, 59, 59))
            else:
                momento = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        except ValueError:
            raise ValueError(
                "prazo deve ser timestamp ou data/datetime ISO") from None
        if momento.tzinfo is None:  # sem fuso: hora local do usuário
            momento = momento.astimezone()
        return momento.timestamp()
    raise ValueError("prazo deve ser timestamp ou data/datetime ISO")


def _numero(valor):
    numero = float(valor)
    return int(numero) if numero.is_integer() else numero


# ---------------------------------------------------------------
# Leitura
# ---------------------------------------------------------------

def _checkpoints(conn, goal_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM goal_checkpoints WHERE goal_id=? ORDER BY id",
        (goal_id,))
    return [{"id": r["id"], "goal_id": r["goal_id"],
             "progresso": _numero(r["progresso"]),
             "evidencia": r["evidencia"],
             "proximo_passo": r["proximo_passo"],
             "criado_em": r["criado_em"]} for r in rows]


def _bloqueios(conn, goal_id: int) -> list[dict]:
    rows = conn.execute(
        "SELECT * FROM goal_blocks WHERE goal_id=? ORDER BY id", (goal_id,))
    return [{"id": r["id"], "goal_id": r["goal_id"], "motivo": r["motivo"],
             "bloqueado_em": r["bloqueado_em"],
             "desbloqueado_em": r["desbloqueado_em"]} for r in rows]


def _goal_dict(conn, row, *, com_checkpoints: bool) -> dict:
    checkpoints = _checkpoints(conn, row["id"])
    ultimo = checkpoints[-1] if checkpoints else None
    dados = {
        "id": row["id"],
        "titulo": row["titulo"],
        "descricao": row["descricao"],
        "criterios_sucesso": json.loads(row["criterios_sucesso"] or "[]"),
        "estado": row["estado"],
        "prazo": row["prazo"],
        "progresso_atual": _numero(row["progresso_atual"]),
        "bloqueado": bool(row["bloqueado"]),
        "bloqueio_motivo": row["bloqueio_motivo"],
        "bloqueado_em": row["bloqueado_em"],
        "motivo_encerramento": row["motivo_encerramento"],
        "evidencia_conclusao": row["evidencia_conclusao"],
        "task_ids": [r["task_id"] for r in conn.execute(
            "SELECT task_id FROM goal_tasks WHERE goal_id=? "
            "ORDER BY vinculado_em, task_id", (row["id"],))],
        "total_checkpoints": len(checkpoints),
        "proximo_passo": ultimo["proximo_passo"] if ultimo else "",
        "ultima_evidencia": ultimo["evidencia"] if ultimo else None,
        "criado_em": row["criado_em"],
        "atualizado_em": row["atualizado_em"],
        "concluido_em": row["concluido_em"],
        "cancelado_em": row["cancelado_em"],
    }
    if com_checkpoints:
        dados["checkpoints"] = checkpoints
        dados["bloqueios"] = _bloqueios(conn, row["id"])
    return dados


def _row_obrigatorio(conn, goal_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM goals WHERE id=?", (goal_id,)).fetchone()
    if row is None:
        raise ObjetivoNaoEncontrado(f"objetivo {goal_id} não encontrado")
    return row


def obter_objetivo(goal_id) -> dict | None:
    """Objetivo completo (com checkpoints e bloqueios) ou None."""
    gid = _goal_id(goal_id)
    conn = _connect()
    try:
        row = conn.execute("SELECT * FROM goals WHERE id=?", (gid,)).fetchone()
        return _goal_dict(conn, row, com_checkpoints=True) if row else None
    finally:
        conn.close()


def listar_objetivos(estado=None, limite=100) -> list[dict]:
    """Objetivos mais recentes primeiro; ``estado`` filtra se dado."""
    if estado is not None:
        estado = str(estado).strip().lower()
        if estado not in ESTADOS:
            raise ValueError(f"estado inválido: {estado}")
    if isinstance(limite, bool) or not isinstance(limite, (int, float)):
        raise ValueError("limite deve ser número")
    limite = max(1, min(int(limite), 500))
    conn = _connect()
    try:
        sql = "SELECT * FROM goals"
        args: list = []
        if estado:
            sql += " WHERE estado=?"
            args.append(estado)
        sql += " ORDER BY atualizado_em DESC, id DESC LIMIT ?"
        args.append(limite)
        return [_goal_dict(conn, row, com_checkpoints=False)
                for row in conn.execute(sql, args)]
    finally:
        conn.close()


# ---------------------------------------------------------------
# Criação e vínculo com tasks
# ---------------------------------------------------------------

def criar_objetivo(titulo, descricao="", criterios_sucesso=None, prazo=None,
                   task_ids=None, *, agora=None) -> dict:
    titulo = _texto(titulo, "titulo", obrigatorio=True, maximo=200)
    descricao = _texto(descricao, "descricao", maximo=4000)
    criterios = _criterios(criterios_sucesso)
    prazo_ts = _prazo(prazo)
    vinculadas = _task_ids(task_ids)
    ts = _agora(agora)
    with _lock:
        conn = _connect()
        try:
            cur = conn.execute(
                "INSERT INTO goals(titulo,descricao,criterios_sucesso,estado,"
                "prazo,criado_em,atualizado_em) VALUES(?,?,?,?,?,?,?)",
                (titulo, descricao, json.dumps(criterios, ensure_ascii=False),
                 ESTADO_ATIVO, prazo_ts, ts, ts))
            gid = cur.lastrowid
            for task_id in vinculadas:
                conn.execute(
                    "INSERT OR IGNORE INTO goal_tasks(goal_id,task_id,"
                    "vinculado_em) VALUES(?,?,?)", (gid, task_id, ts))
            conn.commit()
            return _goal_dict(conn, _row_obrigatorio(conn, gid),
                              com_checkpoints=True)
        finally:
            conn.close()


def vincular_task(goal_id, task_id, *, agora=None) -> dict:
    """Vincula um task_id existente ao objetivo (idempotente)."""
    gid = _goal_id(goal_id)
    task_id = _texto(task_id, "task_id", obrigatorio=True, maximo=200)
    ts = _agora(agora)
    with _lock:
        conn = _connect()
        try:
            _row_obrigatorio(conn, gid)
            conn.execute(
                "INSERT OR IGNORE INTO goal_tasks(goal_id,task_id,"
                "vinculado_em) VALUES(?,?,?)", (gid, task_id, ts))
            conn.execute("UPDATE goals SET atualizado_em=? WHERE id=?",
                         (ts, gid))
            conn.commit()
            return _goal_dict(conn, _row_obrigatorio(conn, gid),
                              com_checkpoints=True)
        finally:
            conn.close()


def desvincular_task(goal_id, task_id, *, agora=None) -> dict:
    gid = _goal_id(goal_id)
    task_id = _texto(task_id, "task_id", obrigatorio=True, maximo=200)
    ts = _agora(agora)
    with _lock:
        conn = _connect()
        try:
            _row_obrigatorio(conn, gid)
            conn.execute("DELETE FROM goal_tasks WHERE goal_id=? AND task_id=?",
                         (gid, task_id))
            conn.execute("UPDATE goals SET atualizado_em=? WHERE id=?",
                         (ts, gid))
            conn.commit()
            return _goal_dict(conn, _row_obrigatorio(conn, gid),
                              com_checkpoints=True)
        finally:
            conn.close()


# ---------------------------------------------------------------
# Checkpoints e estados
# ---------------------------------------------------------------

def registrar_checkpoint(goal_id, progresso, evidencia, proximo_passo="",
                         *, agora=None) -> dict:
    """Regista progresso com evidência; devolve o checkpoint criado.

    O percentual pode recuar (regressão honesta conta como progresso
    atual). Objetivos concluídos/cancelados não aceitam checkpoints.
    """
    gid = _goal_id(goal_id)
    percentual = _progresso(progresso)
    evidencia = _texto(evidencia, "evidencia", obrigatorio=True)
    proximo_passo = _texto(proximo_passo, "proximo_passo", maximo=1000)
    ts = _agora(agora)
    with _lock:
        conn = _connect()
        try:
            row = _row_obrigatorio(conn, gid)
            if row["estado"] in ESTADOS_FINAIS:
                raise TransicaoInvalida(
                    f"objetivo {row['estado']} não aceita checkpoint")
            cur = conn.execute(
                "INSERT INTO goal_checkpoints(goal_id,progresso,evidencia,"
                "proximo_passo,criado_em) VALUES(?,?,?,?,?)",
                (gid, percentual, evidencia, proximo_passo, ts))
            conn.execute(
                "UPDATE goals SET progresso_atual=?, atualizado_em=? WHERE id=?",
                (percentual, ts, gid))
            conn.commit()
            criado = [c for c in _checkpoints(conn, gid)
                      if c["id"] == cur.lastrowid][0]
            return criado
        finally:
            conn.close()


def _mudar_estado(goal_id, de, para, *, agora=None, extra_sql="",
                  extra_args=()) -> dict:
    gid = _goal_id(goal_id)
    ts = _agora(agora)
    with _lock:
        conn = _connect()
        try:
            row = _row_obrigatorio(conn, gid)
            if row["estado"] not in de:
                raise TransicaoInvalida(
                    f"objetivo {row['estado']} não pode passar a {para}")
            conn.execute(
                f"UPDATE goals SET estado=?, atualizado_em=?{extra_sql} "
                "WHERE id=?", (para, ts, *extra_args, gid))
            conn.commit()
            return _goal_dict(conn, _row_obrigatorio(conn, gid),
                              com_checkpoints=True)
        finally:
            conn.close()


def pausar_objetivo(goal_id, *, agora=None) -> dict:
    return _mudar_estado(goal_id, (ESTADO_ATIVO,), ESTADO_PAUSADO, agora=agora)


def retomar_objetivo(goal_id, *, agora=None) -> dict:
    return _mudar_estado(goal_id, (ESTADO_PAUSADO,), ESTADO_ATIVO, agora=agora)


def cancelar_objetivo(goal_id, motivo="", *, agora=None) -> dict:
    motivo = _texto(motivo, "motivo", maximo=1000) or None
    ts = _agora(agora)
    return _mudar_estado(
        goal_id, (ESTADO_ATIVO, ESTADO_PAUSADO), ESTADO_CANCELADO, agora=ts,
        extra_sql=", cancelado_em=?, motivo_encerramento=?",
        extra_args=(ts, motivo))


def concluir_objetivo(goal_id, evidencia=None, *, agora=None) -> dict:
    """Conclui só com evidência.

    Aceita evidência textual (registada como checkpoint final a 100%) ou,
    sem texto, um checkpoint já existente a 100% com evidência. Sem
    nenhuma das duas, levanta ValueError e nada muda.
    """
    gid = _goal_id(goal_id)
    evidencia = _texto(evidencia, "evidencia")
    ts = _agora(agora)
    with _lock:
        conn = _connect()
        try:
            row = _row_obrigatorio(conn, gid)
            if row["estado"] in ESTADOS_FINAIS:
                raise TransicaoInvalida(
                    f"objetivo {row['estado']} não pode ser concluído")
            checkpoints = _checkpoints(conn, gid)
            final = next((c for c in reversed(checkpoints)
                          if c["progresso"] == 100 and c["evidencia"]), None)
            if not evidencia and final is None:
                raise ValueError(
                    "concluir exige evidência: checkpoint final a 100% "
                    "ou evidência textual")
            evidencia_final = evidencia or final["evidencia"]
            if evidencia and final is None:
                conn.execute(
                    "INSERT INTO goal_checkpoints(goal_id,progresso,evidencia,"
                    "proximo_passo,criado_em) VALUES(?,100,?,'',?)",
                    (gid, evidencia, ts))
            # Concluir fecha um bloqueio aberto: o histórico fica registado.
            conn.execute(
                "UPDATE goal_blocks SET desbloqueado_em=? "
                "WHERE goal_id=? AND desbloqueado_em IS NULL", (ts, gid))
            conn.execute(
                "UPDATE goals SET estado=?, progresso_atual=100, bloqueado=0,"
                "bloqueio_motivo=NULL, bloqueado_em=NULL, concluido_em=?,"
                "evidencia_conclusao=?, atualizado_em=? WHERE id=?",
                (ESTADO_CONCLUIDO, ts, evidencia_final, ts, gid))
            conn.commit()
            return _goal_dict(conn, _row_obrigatorio(conn, gid),
                              com_checkpoints=True)
        finally:
            conn.close()


# ---------------------------------------------------------------
# Bloqueios
# ---------------------------------------------------------------

def bloquear_objetivo(goal_id, motivo, *, agora=None) -> dict:
    gid = _goal_id(goal_id)
    motivo = _texto(motivo, "motivo", obrigatorio=True, maximo=1000)
    ts = _agora(agora)
    with _lock:
        conn = _connect()
        try:
            row = _row_obrigatorio(conn, gid)
            if row["estado"] in ESTADOS_FINAIS:
                raise TransicaoInvalida(
                    f"objetivo {row['estado']} não pode ser bloqueado")
            if row["bloqueado"]:
                raise TransicaoInvalida(
                    f"objetivo já bloqueado: {row['bloqueio_motivo']}")
            conn.execute(
                "INSERT INTO goal_blocks(goal_id,motivo,bloqueado_em) "
                "VALUES(?,?,?)", (gid, motivo, ts))
            conn.execute(
                "UPDATE goals SET bloqueado=1, bloqueio_motivo=?,"
                "bloqueado_em=?, atualizado_em=? WHERE id=?",
                (motivo, ts, ts, gid))
            conn.commit()
            return _goal_dict(conn, _row_obrigatorio(conn, gid),
                              com_checkpoints=True)
        finally:
            conn.close()


def desbloquear_objetivo(goal_id, *, agora=None) -> dict:
    gid = _goal_id(goal_id)
    ts = _agora(agora)
    with _lock:
        conn = _connect()
        try:
            row = _row_obrigatorio(conn, gid)
            if not row["bloqueado"]:
                raise TransicaoInvalida("objetivo não está bloqueado")
            conn.execute(
                "UPDATE goal_blocks SET desbloqueado_em=? "
                "WHERE goal_id=? AND desbloqueado_em IS NULL", (ts, gid))
            conn.execute(
                "UPDATE goals SET bloqueado=0, bloqueio_motivo=NULL,"
                "bloqueado_em=NULL, atualizado_em=? WHERE id=?", (ts, gid))
            conn.commit()
            return _goal_dict(conn, _row_obrigatorio(conn, gid),
                              com_checkpoints=True)
        finally:
            conn.close()


# ---------------------------------------------------------------
# Relatório de progresso (determinístico, pt-BR/en)
# ---------------------------------------------------------------

def _norm_lang(lang) -> str:
    return "en" if str(lang or "").strip().lower().startswith("en") else "pt-BR"


def _duracao(segundos: float) -> str:
    total = int(max(0, segundos))
    dias, resto = divmod(total, 86400)
    horas, resto = divmod(resto, 3600)
    minutos, segs = divmod(resto, 60)
    if dias:
        return f"{dias}d {horas}h"
    if horas:
        return f"{horas}h {minutos}m"
    if minutos:
        return f"{minutos}m"
    return f"{segs}s"


_ROTULOS = {
    "pt-BR": {
        "objetivo": "Objetivo", "estado": "Estado", "progresso": "Progresso",
        "checkpoints": "checkpoint(s)", "decorrido": "Tempo decorrido",
        "prazo": "Prazo", "restam": "restam", "vencido": "vencido há",
        "sem_prazo": "sem prazo", "bloqueado": "Bloqueado",
        "bloqueios": "bloqueio(s) registado(s)",
        "proximo": "Próximo passo", "evidencia": "Última evidência",
        "tasks": "Tasks vinculadas", "nenhum": "nenhum",
        "estados": {"ativo": "ativo", "pausado": "pausado",
                    "concluido": "concluído", "cancelado": "cancelado"},
    },
    "en": {
        "objetivo": "Goal", "estado": "Status", "progresso": "Progress",
        "checkpoints": "checkpoint(s)", "decorrido": "Elapsed",
        "prazo": "Deadline", "restam": "remaining", "vencido": "overdue by",
        "sem_prazo": "no deadline", "bloqueado": "Blocked",
        "bloqueios": "recorded block(s)",
        "proximo": "Next step", "evidencia": "Latest evidence",
        "tasks": "Linked tasks", "nenhum": "none",
        "estados": {"ativo": "active", "pausado": "paused",
                    "concluido": "completed", "cancelado": "cancelled"},
    },
}


def relatorio_progresso(goal_id, lang="pt-BR", *, agora=None) -> dict:
    """Resumo determinístico do objetivo: checkpoints, tempo e bloqueios."""
    gid = _goal_id(goal_id)
    lang = _norm_lang(lang)
    ts = _agora(agora)
    conn = _connect()
    try:
        row = _row_obrigatorio(conn, gid)
        objetivo = _goal_dict(conn, row, com_checkpoints=True)
    finally:
        conn.close()

    fim = objetivo["concluido_em"] or objetivo["cancelado_em"] or ts
    decorrido = max(0.0, fim - objetivo["criado_em"])
    prazo = objetivo["prazo"]
    restante = (prazo - ts) if prazo is not None else None
    vencido = bool(prazo is not None and restante < 0
                   and objetivo["estado"] not in ESTADOS_FINAIS)
    bloqueios = objetivo["bloqueios"]
    rot = _ROTULOS[lang]

    linhas = [
        f"{rot['objetivo']}: {objetivo['titulo']}",
        f"{rot['estado']}: {rot['estados'][objetivo['estado']]}",
        f"{rot['progresso']}: {objetivo['progresso_atual']}% "
        f"({objetivo['total_checkpoints']} {rot['checkpoints']})",
        f"{rot['decorrido']}: {_duracao(decorrido)}",
    ]
    if prazo is None:
        linhas.append(f"{rot['prazo']}: {rot['sem_prazo']}")
    elif vencido:
        linhas.append(f"{rot['prazo']}: {rot['vencido']} {_duracao(-restante)}")
    elif objetivo["estado"] in ESTADOS_FINAIS:
        linhas.append(f"{rot['prazo']}: "
                      f"{datetime.fromtimestamp(prazo).date().isoformat()}")
    else:
        linhas.append(f"{rot['prazo']}: {rot['restam']} {_duracao(restante)}")
    if objetivo["bloqueado"]:
        linhas.append(f"{rot['bloqueado']}: {objetivo['bloqueio_motivo']}")
    linhas.append(f"{len(bloqueios)} {rot['bloqueios']}")
    linhas.append(f"{rot['proximo']}: "
                  f"{objetivo['proximo_passo'] or rot['nenhum']}")
    linhas.append(f"{rot['evidencia']}: "
                  f"{objetivo['ultima_evidencia'] or rot['nenhum']}")
    linhas.append(f"{rot['tasks']}: "
                  f"{', '.join(objetivo['task_ids']) or rot['nenhum']}")

    return {
        "objetivo_id": gid,
        "titulo": objetivo["titulo"],
        "estado": objetivo["estado"],
        "progresso_atual": objetivo["progresso_atual"],
        "criterios_sucesso": objetivo["criterios_sucesso"],
        "checkpoints": objetivo["checkpoints"],
        "total_checkpoints": objetivo["total_checkpoints"],
        "proximo_passo": objetivo["proximo_passo"],
        "ultima_evidencia": objetivo["ultima_evidencia"],
        "criado_em": objetivo["criado_em"],
        "atualizado_em": objetivo["atualizado_em"],
        "prazo": prazo,
        "tempo_decorrido_segundos": decorrido,
        "tempo_restante_segundos": restante,
        "vencido": vencido,
        "bloqueado": objetivo["bloqueado"],
        "bloqueio_motivo": objetivo["bloqueio_motivo"],
        "bloqueios": bloqueios,
        "task_ids": objetivo["task_ids"],
        "lang": lang,
        "resumo": "\n".join(linhas),
    }
