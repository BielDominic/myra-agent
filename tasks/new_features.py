# -*- coding: utf-8 -*-
"""Novas funções locais da Myra (auditoria/evolução 2026-12-09).

Tudo local e testável, sem conta externa: rotinas/lembretes, caixa de
aprovações + undo de arquivo, busca de conhecimento com fontes,
notificações/resumo diário, backup sem segredos, plugins com escopos,
notas de reunião, área de transferência e roteamento multi-modelo.
Persistência em SQLite próprio (MYRA_FEATURES_DB).
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import time
import unicodedata
from datetime import datetime, timedelta
from pathlib import Path

SCOPES = {"read", "write", "execute", "pc"}
_SECRET_KEY = re.compile(r"token|password|senha|secret|api[_-]?key|credential", re.I)


def _norm(value) -> str:
    text = unicodedata.normalize("NFKD", str(value or "").lower())
    return "".join(c for c in text if not unicodedata.combining(c))


def _path() -> Path:
    configured = os.environ.get("MYRA_FEATURES_DB", "").strip()
    if configured:
        return Path(configured).expanduser()
    base = os.environ.get("LOCALAPPDATA", "").strip()
    return (Path(base) / "Myra" if base else Path.home() / ".local" / "share" / "myra") / "features.sqlite3"


def _connect() -> sqlite3.Connection:
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS routines(
          id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
          objective TEXT NOT NULL, schedule TEXT NOT NULL, next_run REAL NOT NULL,
          enabled INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS approvals(
          id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
          payload TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pendente',
          created_at REAL NOT NULL, decided_at REAL);
        CREATE TABLE IF NOT EXISTS undo_stack(
          id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,
          payload TEXT NOT NULL, created_at REAL NOT NULL, undone_at REAL);
        CREATE TABLE IF NOT EXISTS notifications(
          id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
          body TEXT NOT NULL DEFAULT '', read INTEGER NOT NULL DEFAULT 0,
          created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS plugins(
          name TEXT PRIMARY KEY, manifest TEXT NOT NULL,
          enabled INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS model_stats(
          model TEXT PRIMARY KEY, calls INTEGER NOT NULL DEFAULT 0,
          total_latency REAL NOT NULL DEFAULT 0, quality REAL NOT NULL DEFAULT 0,
          failures INTEGER NOT NULL DEFAULT 0);
        """
    )
    return conn


def _rows(sql, args=()):
    conn = _connect()
    try:
        return [dict(r) for r in conn.execute(sql, args)]
    finally:
        conn.close()


def _exec(sql, args=()):
    conn = _connect()
    try:
        cur = conn.execute(sql, args)
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


# ---------------------------------------------------------------- rotinas
def next_run(schedule: str, now: float | None = None) -> float:
    """schedule: 'daily HH:MM' | 'weekly D HH:MM' (D=0 seg) | 'every Nm|Nh'."""
    now = time.time() if now is None else now
    value = str(schedule).strip().lower()
    m = re.fullmatch(r"every\s+(\d+)\s*([mh])", value)
    if m:
        return now + int(m.group(1)) * (60 if m.group(2) == "m" else 3600)
    m = re.fullmatch(r"daily\s+(\d{1,2}):(\d{2})", value)
    if m:
        base = datetime.fromtimestamp(now).replace(
            hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
        if base.timestamp() <= now:
            base += timedelta(days=1)
        return base.timestamp()
    m = re.fullmatch(r"weekly\s+([0-6])\s+(\d{1,2}):(\d{2})", value)
    if m:
        base = datetime.fromtimestamp(now).replace(
            hour=int(m.group(2)), minute=int(m.group(3)), second=0, microsecond=0)
        delta = (int(m.group(1)) - base.weekday()) % 7
        base += timedelta(days=delta)
        if base.timestamp() <= now:
            base += timedelta(days=7)
        return base.timestamp()
    raise ValueError("schedule inválido; use 'daily HH:MM', 'weekly D HH:MM' ou 'every Nm/Nh'")


def create_routine(title, objective, schedule):
    if not str(title).strip() or not str(objective).strip():
        raise ValueError("title/objective obrigatórios")
    rid = _exec(
        "INSERT INTO routines(title,objective,schedule,next_run,created_at) VALUES(?,?,?,?,?)",
        (str(title).strip(), str(objective).strip(), str(schedule).strip(),
         next_run(schedule), time.time()))
    return get_routine(rid)


def get_routine(routine_id):
    rows = _rows("SELECT * FROM routines WHERE id=?", (int(routine_id),))
    return rows[0] if rows else None


def list_routines():
    return _rows("SELECT * FROM routines ORDER BY next_run")


def due_routines(now=None):
    return _rows("SELECT * FROM routines WHERE enabled=1 AND next_run<=? ORDER BY next_run",
                 (time.time() if now is None else now,))


def complete_routine(routine_id, now=None):
    routine = get_routine(routine_id)
    if not routine:
        return None
    _exec("UPDATE routines SET next_run=? WHERE id=?",
          (next_run(routine["schedule"], now), int(routine_id)))
    return get_routine(routine_id)


def set_routine_enabled(routine_id, enabled):
    _exec("UPDATE routines SET enabled=? WHERE id=?", (1 if enabled else 0, int(routine_id)))
    return get_routine(routine_id)


def delete_routine(routine_id):
    _exec("DELETE FROM routines WHERE id=?", (int(routine_id),))
    return True


# ------------------------------------------------------- aprovações e undo
def request_approval(title, payload: dict):
    aid = _exec("INSERT INTO approvals(title,payload,created_at) VALUES(?,?,?)",
                (str(title), json.dumps(payload or {}, ensure_ascii=False), time.time()))
    return _rows("SELECT * FROM approvals WHERE id=?", (aid,))[0]


def list_approvals(status=None):
    if status:
        return _rows("SELECT * FROM approvals WHERE status=? ORDER BY id DESC", (status,))
    return _rows("SELECT * FROM approvals ORDER BY id DESC")


def decide_approval(approval_id, approved: bool):
    _exec("UPDATE approvals SET status=?,decided_at=? WHERE id=? AND status='pendente'",
          ("aprovado" if approved else "rejeitado", time.time(), int(approval_id)))
    rows = _rows("SELECT * FROM approvals WHERE id=?", (int(approval_id),))
    return rows[0] if rows else None


def register_undo(kind, payload: dict):
    uid = _exec("INSERT INTO undo_stack(kind,payload,created_at) VALUES(?,?,?)",
                (str(kind), json.dumps(payload or {}, ensure_ascii=False), time.time()))
    return uid


def list_undo():
    return _rows("SELECT * FROM undo_stack WHERE undone_at IS NULL ORDER BY id DESC")


def undo_last(workspace: str | Path):
    """Desfaz a última operação reversível registrada (arquivo)."""
    rows = list_undo()
    if not rows:
        return {"status": "erro", "result": "nada para desfazer"}
    item = rows[0]
    payload = json.loads(item["payload"])
    if item["kind"] != "file_write":
        return {"status": "erro", "result": f"undo não suportado: {item['kind']}"}
    root = Path(workspace).resolve()
    target = (root / str(payload.get("caminho") or "")).resolve()
    if root not in target.parents and target != root:
        return {"status": "erro", "result": "caminho fora do workspace"}
    previous = payload.get("conteudo_anterior")
    if previous is None:
        target.unlink(missing_ok=True)
        result = f"arquivo removido (não existia antes): {payload.get('caminho')}"
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(str(previous), encoding="utf-8")
        result = f"conteúdo restaurado: {payload.get('caminho')}"
    _exec("UPDATE undo_stack SET undone_at=? WHERE id=?", (time.time(), item["id"]))
    return {"status": "ok", "result": result, "undo_id": item["id"]}


# ------------------------------------------------------------- conhecimento
def knowledge_search(query, workspace, limit=10):
    """Busca local nos documentos do workspace, com fonte e trecho.

    Cobre texto/código e também PDF/DOCX/PPTX/XLSX/CSV (via
    tasks.file_reader); a fonte inclui a página/slide/planilha quando
    o formato tem essa noção. Arquivos grandes/ilegíveis são pulados.
    """
    from tasks import file_reader

    words = [_norm(w) for w in str(query).split() if len(w) > 2]
    if not words:
        return []
    root = Path(workspace)
    if not root.is_dir():
        return []
    results = []
    for path in sorted(root.rglob("*")):
        if len(results) >= int(limit):
            break
        if not path.is_file() or path.suffix.lower() not in file_reader.SUPPORTED_EXTS:
            continue
        if any(part in {".git", "__pycache__", "node_modules", "venv", ".venv"}
               for part in path.parts):
            continue
        try:
            if path.stat().st_size > file_reader.MAX_BYTES:
                continue
            leitura = file_reader.read_file(path, limit_chars=200_000)
        except Exception:
            continue
        for segmento in leitura.get("segmentos") or []:
            normalized = _norm(segmento.get("texto", ""))
            if all(w in normalized for w in words):
                idx = normalized.find(words[0])
                snippet = (segmento["texto"][max(0, idx - 120): idx + 240]
                           .replace("\n", " ").strip())
                results.append({
                    "fonte": str(path.relative_to(root)),
                    "segmento": segmento.get("fonte"),
                    "trecho": snippet,
                })
                break
    return results


# ------------------------------------------------------------ notificações
def notify(title, body=""):
    nid = _exec("INSERT INTO notifications(title,body,created_at) VALUES(?,?,?)",
                (str(title), str(body), time.time()))
    return _rows("SELECT * FROM notifications WHERE id=?", (nid,))[0]


def list_notifications(unread_only=False, limit=50):
    sql = "SELECT * FROM notifications"
    if unread_only:
        sql += " WHERE read=0"
    return _rows(sql + " ORDER BY id DESC LIMIT ?", (int(limit),))


def mark_notifications_read():
    _exec("UPDATE notifications SET read=1 WHERE read=0")
    return True


def daily_summary(pending_tasks=0):
    due = due_routines()
    unread = list_notifications(unread_only=True)
    approvals = list_approvals("pendente")
    lines = [
        f"Resumo do dia: {len(unread)} notificação(ões) não lida(s), "
        f"{len(due)} rotina(s) vencida(s), {len(approvals)} aprovação(ões) pendente(s), "
        f"{int(pending_tasks)} tarefa(s) retomável(is)."
    ]
    lines += [f"- Rotina: {r['title']}" for r in due[:5]]
    lines += [f"- Aprovação: {a['title']}" for a in approvals[:5]]
    lines += [f"- {n['title']}: {n['body']}"[:160] for n in unread[:5]]
    return "\n".join(lines)


# ------------------------------------------------------------------- backup
def export_backup(settings: dict | None = None, memories: list | None = None):
    safe_settings = {k: v for k, v in (settings or {}).items()
                     if not _SECRET_KEY.search(str(k))}
    return {
        "version": 1, "exported_at": time.time(), "settings": safe_settings,
        "memories": memories or [], "routines": list_routines(),
        "notifications": list_notifications(limit=200),
        "plugins": _rows("SELECT * FROM plugins"),
    }


def import_backup(data: dict):
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError("backup inválido")
    imported = {"routines": 0, "notifications": 0, "plugins": 0}
    for routine in data.get("routines") or []:
        try:
            create_routine(routine["title"], routine["objective"], routine["schedule"])
            imported["routines"] += 1
        except (KeyError, ValueError):
            continue
    for note in data.get("notifications") or []:
        notify(note.get("title") or "Notificação", note.get("body") or "")
        imported["notifications"] += 1
    for plugin in data.get("plugins") or []:
        try:
            register_plugin(json.loads(plugin["manifest"]))
            imported["plugins"] += 1
        except (KeyError, ValueError, json.JSONDecodeError):
            continue
    return imported


# ------------------------------------------------------------------ plugins
def register_plugin(manifest: dict):
    if not isinstance(manifest, dict):
        raise ValueError("manifest deve ser objeto")
    name = str(manifest.get("name") or "").strip()
    scopes = set(manifest.get("scopes") or [])
    if not name or not scopes or not scopes.issubset(SCOPES):
        raise ValueError("plugin precisa de name e scopes válidos (read/write/execute/pc)")
    if not manifest.get("entrypoint"):
        raise ValueError("plugin precisa de entrypoint")
    _exec("INSERT INTO plugins(name,manifest,enabled) VALUES(?,?,0) "
          "ON CONFLICT(name) DO UPDATE SET manifest=excluded.manifest",
          (name, json.dumps(manifest, ensure_ascii=False)))
    return {"name": name, "scopes": sorted(scopes), "enabled": False}


def set_plugin_enabled(name, enabled, granted_scopes):
    rows = _rows("SELECT * FROM plugins WHERE name=?", (str(name),))
    if not rows:
        return None
    manifest = json.loads(rows[0]["manifest"])
    if enabled and not set(manifest.get("scopes") or []).issubset(set(granted_scopes or [])):
        raise PermissionError("escopos concedidos insuficientes para o plugin")
    _exec("UPDATE plugins SET enabled=? WHERE name=?", (1 if enabled else 0, str(name)))
    return {"name": str(name), "enabled": bool(enabled)}


def list_plugins():
    return [{"name": r["name"], "enabled": bool(r["enabled"]),
             "manifest": json.loads(r["manifest"])} for r in _rows("SELECT * FROM plugins")]


# ------------------------------------------------------- reunião / clipboard
_ACTION_HINTS = re.compile(
    r"\b(preciso|precisamos|vou|vamos|acao|ação|tarefa|responsavel|responsável|"
    r"prazo|entregar|enviar|ligar|marcar|revisar|fazer)\b", re.I)


def meeting_notes(transcript: str):
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", str(transcript)) if s.strip()]
    actions = [s for s in sentences if _ACTION_HINTS.search(_norm(s))]
    summary = " ".join(sentences[:3])
    return {"resumo": summary, "acoes": actions, "frases": len(sentences)}


def clipboard_transform(text: str, action: str, llm=None):
    """resumir/corrigir offline; traduzir/virar tarefa com modelo se houver."""
    value = str(text or "").strip()
    if not value:
        raise ValueError("texto vazio")
    action = _norm(action)
    if action in {"resumir", "resumo"}:
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", value) if s.strip()]
        return {"resultado": " ".join(sentences[:3])}
    if action in {"corrigir", "correcao"}:
        fixed = re.sub(r"\s+", " ", value)
        fixed = re.sub(r"\s+([,.!?;:])", r"\1", fixed)
        fixed = fixed[:1].upper() + fixed[1:]
        if fixed[-1] not in ".!?":
            fixed += "."
        return {"resultado": fixed}
    if action in {"virar tarefa", "tarefa"}:
        return {"resultado": value, "objetivo": value, "criar_tarefa": True}
    if action in {"traduzir", "traducao"}:
        if llm is None:
            return {"status": "erro",
                    "result": "tradução precisa do modelo local (Ollama) ligado"}
        return {"resultado": llm(f"Traduza para português do Brasil, só a tradução:\n{value}")}
    raise ValueError(f"ação desconhecida: {action}")


# ------------------------------------------------------------ multi-modelo
def record_model_result(model, latency_seconds, quality=0.0, ok=True):
    _exec(
        "INSERT INTO model_stats(model,calls,total_latency,quality,failures) VALUES(?,1,?,?,?) "
        "ON CONFLICT(model) DO UPDATE SET calls=calls+1, "
        "total_latency=total_latency+excluded.total_latency, "
        "quality=(quality*calls+excluded.quality)/(calls+1), "
        "failures=failures+excluded.failures",
        (str(model), float(latency_seconds), float(quality), 0 if ok else 1))
    return model_status()


def model_status():
    rows = _rows("SELECT * FROM model_stats")
    for row in rows:
        row["latencia_media"] = round(row["total_latency"] / row["calls"], 3) if row["calls"] else None
    configured = [m.strip() for m in os.environ.get(
        "MYRA_MODELS", "qwen2.5:3b-instruct-q5_K_M").split(",") if m.strip()]
    return {"configurados": configured, "stats": rows,
            "recomendado": choose_model(configured)}


def choose_model(candidates=None, min_quality=0.0):
    candidates = candidates or [m.strip() for m in os.environ.get(
        "MYRA_MODELS", "qwen2.5:3b-instruct-q5_K_M").split(",") if m.strip()]
    if not candidates:
        return None
    stats = {r["model"]: r for r in _rows("SELECT * FROM model_stats")}
    def score(model):
        row = stats.get(model)
        if not row or not row["calls"]:
            return (1, 0.0)  # sem dados: depois dos medidos, ordem original
        if row["quality"] < min_quality:
            return (2, 0.0)
        return (0, row["total_latency"] / row["calls"] + row["failures"])
    return min(candidates, key=score)
