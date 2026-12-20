# -*- coding: utf-8 -*-
"""Monitoramento proativo com limites claros.

Monitores (preço/site/lembrete) com intervalo mínimo imposto, teto
diário de notificações e pausa global (não perturbar). A verificação
é injetável; sem verificador, nada é fingido. Persistência SQLite
(env ``MYRA_PROACTIVE_DB``).
"""
from __future__ import annotations

import json
import os
import sqlite3
import time
from pathlib import Path

KINDS = ("preco", "site", "lembrete")
MIN_INTERVAL_SECONDS = 60
DAILY_NOTIFICATION_CAP = 20


def _path() -> Path:
    configured = os.environ.get("MYRA_PROACTIVE_DB", "").strip()
    if configured:
        return Path(configured).expanduser()
    base = os.environ.get("LOCALAPPDATA", "").strip()
    root = Path(base) / "Myra" if base else Path.home() / ".local" / "share" / "myra"
    return root / "proactive.sqlite3"


def _connect():
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("""CREATE TABLE IF NOT EXISTS monitors(
        id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,
        target TEXT NOT NULL, interval_seconds INTEGER NOT NULL,
        enabled INTEGER NOT NULL DEFAULT 1, last_checked REAL,
        last_value TEXT, created_at REAL NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS proactive_state(
        key TEXT PRIMARY KEY, value TEXT NOT NULL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS proactive_notifications(
        id INTEGER PRIMARY KEY AUTOINCREMENT, monitor_id INTEGER NOT NULL,
        message TEXT NOT NULL, created_at REAL NOT NULL)""")
    return conn


def _state_get(conn, key, default=None):
    row = conn.execute("SELECT value FROM proactive_state WHERE key=?",
                       (key,)).fetchone()
    return json.loads(row["value"]) if row else default


def _state_set(conn, key, value):
    conn.execute("INSERT INTO proactive_state(key,value) VALUES(?,?) "
                 "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 (key, json.dumps(value)))


def set_paused(paused: bool) -> dict:
    conn = _connect()
    try:
        _state_set(conn, "paused", bool(paused))
        conn.commit()
        return status()
    finally:
        conn.close()


def status() -> dict:
    conn = _connect()
    try:
        count = conn.execute("SELECT COUNT(*) c FROM monitors").fetchone()["c"]
        today = time.strftime("%Y-%m-%d")
        sent = _state_get(conn, "notifications_today", {})
        return {"paused": bool(_state_get(conn, "paused", False)),
                "monitors": count,
                "notifications_today": sent.get(today, 0) if isinstance(sent, dict) else 0,
                "daily_cap": DAILY_NOTIFICATION_CAP,
                "min_interval_seconds": MIN_INTERVAL_SECONDS}
    finally:
        conn.close()


def add_monitor(kind: str, target: str, interval_seconds: int = 3600) -> dict:
    kind = str(kind).strip().lower()
    if kind not in KINDS:
        raise ValueError(f"tipo inválido: {kind} (válidos: {', '.join(KINDS)})")
    if not str(target).strip():
        raise ValueError("alvo obrigatório")
    interval = max(MIN_INTERVAL_SECONDS, int(interval_seconds))
    conn = _connect()
    try:
        cur = conn.execute(
            "INSERT INTO monitors(kind,target,interval_seconds,created_at) "
            "VALUES(?,?,?,?)", (kind, str(target).strip(), interval, time.time()))
        conn.commit()
        return _get(conn, cur.lastrowid)
    finally:
        conn.close()


def _get(conn, monitor_id):
    row = conn.execute("SELECT * FROM monitors WHERE id=?",
                       (int(monitor_id),)).fetchone()
    return dict(row) if row else None


def list_monitors() -> list[dict]:
    conn = _connect()
    try:
        return [dict(r) for r in conn.execute(
            "SELECT * FROM monitors ORDER BY id")]
    finally:
        conn.close()


def remove_monitor(monitor_id: int) -> bool:
    conn = _connect()
    try:
        cur = conn.execute("DELETE FROM monitors WHERE id=?", (int(monitor_id),))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def check_due(checker=None, now: float | None = None) -> dict:
    """Verifica monitores vencidos; notifica só em mudança e dentro do teto."""
    now = time.time() if now is None else float(now)
    conn = _connect()
    try:
        if _state_get(conn, "paused", False):
            return {"status": "pausado", "checked": 0, "notifications": []}
        due = [dict(r) for r in conn.execute(
            "SELECT * FROM monitors WHERE enabled=1 AND "
            "(last_checked IS NULL OR last_checked + interval_seconds <= ?)",
            (now,))]
        if due and checker is None:
            return {"status": "sem_verificador", "checked": 0,
                    "due": len(due), "notifications": [],
                    "note": "Nenhum verificador registado; nada foi fingido."}
        today = time.strftime("%Y-%m-%d", time.localtime(now))
        sent_map = _state_get(conn, "notifications_today", {})
        if not isinstance(sent_map, dict):
            sent_map = {}
        sent = int(sent_map.get(today, 0))
        notifications = []
        for monitor in due:
            value = checker(dict(monitor))
            value_text = "" if value is None else str(value)
            changed = (monitor["last_value"] is not None
                       and value_text != monitor["last_value"])
            conn.execute("UPDATE monitors SET last_checked=?, last_value=? "
                         "WHERE id=?", (now, value_text, monitor["id"]))
            if changed and sent < DAILY_NOTIFICATION_CAP:
                message = (f"Monitor {monitor['kind']} '{monitor['target']}': "
                           f"{monitor['last_value']} → {value_text}")
                conn.execute(
                    "INSERT INTO proactive_notifications(monitor_id,message,created_at) "
                    "VALUES(?,?,?)", (monitor["id"], message, now))
                notifications.append(message)
                sent += 1
        sent_map = {today: sent}
        _state_set(conn, "notifications_today", sent_map)
        conn.commit()
        return {"status": "ok", "checked": len(due),
                "notifications": notifications,
                "notifications_today": sent, "daily_cap": DAILY_NOTIFICATION_CAP}
    finally:
        conn.close()
