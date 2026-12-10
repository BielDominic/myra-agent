# -*- coding: utf-8 -*-
"""Extras do widget: letra (LRCLIB grátis), download com progresso e
captura de área da tela (mss). Sem fingir: erro honesto quando falta."""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

_downloads: dict = {}
_lock = threading.Lock()


def lyrics(titulo: str, artista: str = "") -> dict:
    q = urllib.parse.urlencode({"track_name": titulo, "artist_name": artista})
    req = urllib.request.Request(
        f"https://lrclib.net/api/get?{q}",
        headers={"User-Agent": "MyraAgent/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        # Busca ampla quando o get exato falha.
        q2 = urllib.parse.urlencode({"q": f"{artista} {titulo}".strip()})
        req = urllib.request.Request(
            f"https://lrclib.net/api/search?{q2}",
            headers={"User-Agent": "MyraAgent/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                results = json.loads(resp.read().decode("utf-8"))
            data = results[0] if results else {}
        except Exception as exc:
            return {"status": "erro",
                    "result": f"letra indisponível ({type(exc).__name__})"}
    letra = data.get("plainLyrics") or ""
    if not letra:
        return {"status": "erro", "result": "letra não encontrada para esta faixa"}
    return {"status": "ok", "titulo": data.get("trackName") or titulo,
            "artista": data.get("artistName") or artista, "letra": letra}


def _download_dir() -> Path:
    configured = os.environ.get("MYRA_DOWNLOADS_DIR", "").strip()
    path = Path(configured).expanduser() if configured \
        else Path.home() / "Downloads" / "Myra"
    path.mkdir(parents=True, exist_ok=True)
    return path


def download_start(url: str) -> dict:
    url = str(url or "").strip()
    if not url.startswith(("http://", "https://")):
        return {"status": "erro", "result": "link de download inválido"}
    job_id = uuid.uuid4().hex[:12]
    nome = Path(urllib.parse.urlparse(url).path).name or "download"
    job = {"id": job_id, "url": url, "nome": nome, "estado": "baixando",
           "baixado": 0, "total": 0, "progresso": 0, "caminho": None,
           "erro": None}
    with _lock:
        _downloads[job_id] = job

    def run():
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "MyraAgent/1.0"})
            destino = _download_dir() / nome
            with urllib.request.urlopen(req, timeout=60) as resp, \
                    open(destino, "wb") as fh:
                job["total"] = int(resp.headers.get("Content-Length") or 0)
                while True:
                    chunk = resp.read(1024 * 128)
                    if not chunk:
                        break
                    fh.write(chunk)
                    job["baixado"] += len(chunk)
                    if job["total"]:
                        job["progresso"] = round(
                            job["baixado"] * 100 / job["total"])
            job.update(estado="concluido", progresso=100,
                       caminho=str(destino))
        except Exception as exc:
            job.update(estado="falhou", erro=f"{type(exc).__name__}: {exc}")

    threading.Thread(target=run, daemon=True).start()
    return {"status": "ok", "job": dict(job)}


def download_status(job_id: str) -> dict:
    with _lock:
        job = _downloads.get(str(job_id))
    if not job:
        return {"status": "erro", "result": "download não encontrado"}
    return {"status": "ok", "job": dict(job)}


def capture_area(x=0.0, y=0.0, w=1.0, h=1.0) -> dict:
    """Captura região da tela (razões 0-1) e salva PNG."""
    try:
        import mss
        from computer.screen import _screenshots_dir
        pasta = _screenshots_dir()
        pasta.mkdir(parents=True, exist_ok=True)
        with mss.mss() as sct:
            monitor = sct.monitors[1]
            region = {
                "left": monitor["left"] + int(monitor["width"] * max(0, min(1, x))),
                "top": monitor["top"] + int(monitor["height"] * max(0, min(1, y))),
                "width": max(1, int(monitor["width"] * max(0.01, min(1, w)))),
                "height": max(1, int(monitor["height"] * max(0.01, min(1, h)))),
            }
            img = sct.grab(region)
        caminho = pasta / f"area_{int(time.time())}.png"
        mss.tools.to_png(img.rgb, img.size, output=str(caminho))
        return {"status": "ok", "path": str(caminho),
                "result": f"Área capturada: {caminho}"}
    except Exception as exc:
        return {"status": "erro",
                "result": f"captura de área indisponível ({type(exc).__name__})"}
